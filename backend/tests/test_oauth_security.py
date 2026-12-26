"""Attacks on the OAuth connection. Each starts from a flow that works and changes one thing."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.config import get_settings
from app.db import utcnow
from app.main import app
from app.models import OAuthGrant, OAuthRequest, OAuthToken
from app.services.auth import hash_token
from tests.oauth_flow import (
    API,
    CALLBACK,
    VERIFIER,
    WEB,
    answer,
    authorize,
    bearer,
    challenge_of,
    connect,
    exchange,
    mcp_status,
    new_app,
    query,
    refresh,
    user,
)

REFUSED = f"{WEB}/authorize?problem=app"


@pytest.fixture(autouse=True)
def oauth_on(monkeypatch):
    monkeypatch.setenv("PUBLIC_URL", API)
    monkeypatch.setenv("WEB_URL", WEB)
    get_settings.cache_clear()
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


@pytest.fixture(scope="module")
def running():
    with TestClient(app) as client:
        yield client


def new_code(client, app_id, session=None, **changes):
    return query(answer(client, session or user(client), app_id, **changes))["code"]


def refused(response, error="invalid_grant"):
    assert response.status_code == 400, response.text
    assert response.json()["error"] == error and "access_token" not in response.json()


def expire(db, model, *which):
    db.execute(update(model).where(*which).values(expires_at=utcnow() - timedelta(seconds=1)))
    db.commit()


# --- Codes


def test_a_reused_code_ends_the_connection(running):
    app_id = new_app(running)
    code = new_code(running, app_id)
    tokens = exchange(running, app_id, code).json()
    assert mcp_status(running, tokens["access_token"]) == 200
    refused(exchange(running, app_id, code))
    assert mcp_status(running, tokens["access_token"]) == 401
    refused(refresh(running, app_id, tokens["refresh_token"]))


def test_a_stolen_code_is_useless(client):
    app_id, thief = new_app(client), new_app(client)
    code = new_code(client, app_id)
    refused(exchange(client, thief, code))  # another app
    refused(exchange(client, app_id, code, code_verifier="x" * 43))  # without the secret
    refused(exchange(client, app_id, code, code_verifier=None), "invalid_request")
    refused(exchange(client, app_id, code, code_verifier=challenge_of(VERIFIER)))
    # The failed attempts did not take it from its owner.
    assert exchange(client, app_id, code).status_code == 200


def test_an_expired_code(client, db):
    app_id = new_app(client)
    code = new_code(client, app_id)
    expire(db, OAuthRequest, OAuthRequest.code_hash == hash_token(code))
    refused(exchange(client, app_id, code))


def test_a_code_lives_for_two_minutes_at_most(client, db):
    code = new_code(client, new_app(client))
    row = db.query(OAuthRequest).filter_by(code_hash=hash_token(code)).one()
    assert row.expires_at <= utcnow() + timedelta(minutes=2)


def test_one_code_in_a_race_gives_one_connection_at_most(running, db):
    app_id = new_app(running)
    code = new_code(running, app_id)
    with ThreadPoolExecutor(6) as pool:
        answers = list(pool.map(lambda _: exchange(running, app_id, code), range(6)))
    assert [a.status_code for a in answers].count(200) <= 1
    assert db.query(OAuthGrant).filter_by(client_id=app_id).count() <= 1


# --- Redirect addresses and the request itself


@pytest.mark.parametrize(
    "address",
    [
        "https://evil.example.com/api/mcp/auth_callback",
        CALLBACK + "/",
        CALLBACK + "?x=1",
        CALLBACK + "/../evil",
        CALLBACK.replace("https", "http"),
        CALLBACK.replace("claude.ai", "claude.ai.evil.example.com"),
        CALLBACK.replace("claude.ai", "claude.ai:8443"),
        CALLBACK.replace("claude.ai", "claude.ai@evil.example.com"),
        "javascript:alert(1)",
    ],
)
def test_a_wrong_redirect_address_never_gets_the_browser(client, address):
    assert authorize(client, new_app(client), redirect_uri=address) == REFUSED


def test_the_code_needs_the_same_redirect_address(client):
    other = "https://claude.ai/other"
    app_id = new_app(client, CALLBACK, other)
    code = new_code(client, app_id)
    refused(exchange(client, app_id, code, redirect_uri=other), "invalid_request")
    refused(exchange(client, app_id, code, redirect_uri=None), "invalid_request")


@pytest.mark.parametrize(
    "change",
    [
        {"code_challenge": None},
        {"code_challenge": "short"},
        {"code_challenge_method": "plain"},
        {"response_type": "token"},
        {"client_id": "unknown"},
        {"scope": "admin"},
        {"resource": "https://other.example.com/mcp"},
        {"state": "s" * 5000},
    ],
)
def test_a_bad_request_stays_on_our_own_page(client, change):
    assert authorize(client, new_app(client), **change) == REFUSED


def test_a_token_for_another_server_is_not_given(client):
    app_id = new_app(client)
    wrong = exchange(client, app_id, new_code(client, app_id), resource="https://other.example.com")
    refused(wrong, "invalid_target")


# --- Tokens


def test_expired_tokens(running, db):
    app_id, tokens = connect(running, user(running))
    for kind in ("access_token", "refresh_token"):
        expire(db, OAuthToken, OAuthToken.token_hash == hash_token(tokens[kind]))
    assert mcp_status(running, tokens["access_token"]) == 401
    refused(refresh(running, app_id, tokens["refresh_token"]))


def test_a_reused_refresh_token_ends_the_connection(running):
    app_id, first = connect(running, user(running))
    second = refresh(running, app_id, first["refresh_token"]).json()
    refused(refresh(running, app_id, first["refresh_token"]))
    assert mcp_status(running, second["access_token"]) == 401
    refused(refresh(running, app_id, second["refresh_token"]))


def test_another_app_cannot_use_or_revoke_a_token(running):
    app_id, tokens = connect(running, user(running))
    thief = new_app(running)
    refused(refresh(running, thief, tokens["refresh_token"]))
    for token in tokens["access_token"], tokens["refresh_token"]:
        running.post("/revoke", data={"client_id": thief, "token": token})
    assert mcp_status(running, tokens["access_token"]) == 200
    assert refresh(running, app_id, tokens["refresh_token"]).status_code == 200


def test_each_token_opens_only_its_own_door(running):
    session = user(running)
    app_id = new_app(running)
    code = new_code(running, app_id, session)
    tokens = exchange(running, app_id, code).json()
    for wrong in (tokens["refresh_token"], code, tokens["access_token"] + "x"):
        assert mcp_status(running, wrong) == 401
    refused(refresh(running, app_id, tokens["access_token"]))
    # An app orders through /mcp. It never gets at the account, its tokens or its other apps.
    app_login = bearer(tokens["access_token"])
    for method, path in [
        ("GET", "/api/me"),
        ("PUT", "/api/profile"),
        ("GET", "/api/tokens"),
        ("POST", "/api/tokens"),
        ("GET", "/api/apps"),
        ("GET", "/api/orders"),
        ("POST", "/api/chat"),
        ("POST", "/api/auth/logout"),
    ]:
        body = {"label": "x", "message": "x"} if method != "GET" else None
        got = running.request(method, path, json=body, headers=app_login)
        assert got.status_code == 401, (method, path, got.status_code)


def test_users_cannot_touch_each_others_connections(running):
    owner, other = user(running), user(running)
    _, tokens = connect(running, owner)
    grant = running.get("/api/apps", headers=bearer(owner)).json()[0]["id"]
    assert running.get("/api/apps", headers=bearer(other)).json() == []
    assert running.delete(f"/api/apps/{grant}", headers=bearer(other)).status_code == 404
    assert mcp_status(running, tokens["access_token"]) == 200


def test_a_token_of_another_server_on_the_same_database(running, monkeypatch):
    _, tokens = connect(running, user(running))
    monkeypatch.setenv("PUBLIC_URL", "https://second.example.com")
    get_settings.cache_clear()
    assert mcp_status(running, tokens["access_token"]) == 401


def test_switching_oauth_off_stops_its_tokens(running, monkeypatch):
    session = user(running)
    _, tokens = connect(running, session)
    monkeypatch.setenv("WEB_URL", "")
    get_settings.cache_clear()
    assert mcp_status(running, tokens["access_token"]) == 401
    assert mcp_status(running, session) == 200


def test_the_answer_needs_a_login_and_a_clear_yes(client):
    path = f"/api/oauth/requests/{query(authorize(client, new_app(client)))['request']}"
    session = bearer(user(client))
    assert client.post(path, json={"allow": True}).status_code == 401
    assert client.post(path, json={}, headers=session).status_code == 422
    assert (
        client.post(path, json={"allow": True, "user_id": "x"}, headers=session).status_code == 422
    )
