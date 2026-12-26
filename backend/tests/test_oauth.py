"""OAuth for /mcp: discovery, registration, approval, tokens."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select, update

from app.config import Settings, get_settings
from app.db import utcnow
from app.main import app
from app.models import OAuthClient, OAuthRequest, OAuthToken
from tests.oauth_flow import (
    API,
    CALLBACK,
    MCP,
    WEB,
    answer,
    authorize,
    bearer,
    connect,
    exchange,
    mcp_status,
    new_app,
    query,
    register,
    user,
)


@pytest.fixture(autouse=True)
def oauth_on(monkeypatch):
    monkeypatch.setenv("PUBLIC_URL", API)
    monkeypatch.setenv("WEB_URL", WEB)
    get_settings.cache_clear()
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


def test_a_401_leads_to_the_sign_in(client):
    """The way of a client that knows nothing but the address."""
    answer = client.post("/mcp", json={})
    assert answer.status_code == 401
    where = f'resource_metadata="{API}/.well-known/oauth-protected-resource/mcp"'
    assert answer.headers["www-authenticate"] == f'Bearer {where}, scope="orders"'
    bad = client.post("/mcp", json={}, headers={"Authorization": "Bearer nonsense"})
    assert bad.headers["www-authenticate"].startswith('Bearer error="invalid_token", resource_')

    for path in (
        "/.well-known/oauth-protected-resource/mcp",
        "/.well-known/oauth-protected-resource",
    ):
        resource = client.get(path).json()
        assert resource["resource"] == MCP and resource["authorization_servers"] == [API]
        assert resource["scopes_supported"] == ["orders"]
    server = client.get("/.well-known/oauth-authorization-server").json()
    assert server["issuer"] == API  # exactly, without a slash
    assert server["authorization_endpoint"] == f"{API}/authorize"
    assert server["token_endpoint"] == f"{API}/token"
    assert server["code_challenge_methods_supported"] == ["S256"]
    assert server["token_endpoint_auth_methods_supported"] == ["none"]
    assert server["authorization_response_iss_parameter_supported"] is True


def test_browser_clients_may_read_the_metadata(client):
    headers = {"Origin": "https://inspector.example.com"}
    answer = client.get("/.well-known/oauth-authorization-server", headers=headers)
    assert answer.headers["access-control-allow-origin"] == "*"


def test_the_address_never_comes_from_the_request(client):
    headers = {"Host": "evil.example.com", "X-Forwarded-Host": "evil.example.com"}
    for path in (
        "/.well-known/oauth-protected-resource/mcp",
        "/.well-known/oauth-authorization-server",
    ):
        assert "evil" not in client.get(path, headers=headers).text
    assert "evil" not in client.post("/mcp", json={}, headers=headers).headers["www-authenticate"]


@pytest.mark.parametrize("missing", ["PUBLIC_URL", "WEB_URL"])
def test_everything_is_off_without_both_addresses(client, monkeypatch, missing):
    monkeypatch.setenv(missing, "")
    get_settings.cache_clear()
    assert client.post("/mcp", json={}).headers["www-authenticate"] == "Bearer"
    for path in (
        "/.well-known/oauth-protected-resource/mcp",
        "/.well-known/oauth-protected-resource",
        "/.well-known/oauth-authorization-server",
    ):
        assert client.get(path).status_code == 404


@pytest.mark.parametrize(
    "url", ["http://api.example.com", f"{API}/path", "api.example.com", f"{API}?a"]
)
def test_wrong_addresses_stop_the_start(monkeypatch, url):
    monkeypatch.setenv("PUBLIC_URL", url)
    with pytest.raises(ValidationError):
        Settings()


def test_an_app_registers_itself(client, db):
    answer = register(client, token_endpoint_auth_method="client_secret_post", scope="openid")
    assert answer.status_code == 201, answer.text
    made = answer.json()
    assert made["client_name"] == "Claude" and made["redirect_uris"] == [CALLBACK]
    # Whatever it asked for: no secret, and our scopes.
    assert made["token_endpoint_auth_method"] == "none" and not made.get("client_secret")
    assert made["scope"] == "orders offline_access"
    row = db.get(OAuthClient, made["client_id"])
    assert (row.name, row.redirect_uris) == ("Claude", [CALLBACK])


@pytest.mark.parametrize(
    "uri",
    [
        "http://claude.ai/callback",
        "javascript:alert(1)",
        "data:text/html,hi",
        "cursor://anysphere.cursor-mcp/oauth/callback",
        "https://user:pass@example.com/callback",
        "https://example.com/callback#part",
        "http://localhost.example.com/callback",
        "http://127.0.0.1.example.com/callback",
        "https://example.com/" + "a" * 500,
    ],
)
def test_unsafe_addresses_are_never_registered(client, uri):
    answer = register(client, uri)
    assert answer.status_code == 400 and answer.json()["error"] == "invalid_redirect_uri"
    # Next to a good one it is left out, and the answer shows it.
    assert register(client, uri, CALLBACK).json()["redirect_uris"] == [CALLBACK]


def test_local_apps_may_use_http(client):
    uris = ["http://localhost:8787/callback", "http://127.0.0.1:3118/callback", "http://[::1]:9/cb"]
    assert register(client, *uris).json()["redirect_uris"] == uris


@pytest.mark.parametrize(
    ("name", "shown"),
    [
        (None, "An app without a name"),
        (" \u202e\u200b\n ", "An app without a name"),
        ("Cla\u202eude\n\nis  safe", "Cla ude is safe"),
        ("x" * 200, "x" * 80),
    ],
)
def test_names_are_cleaned(client, name, shown):
    assert register(client, client_name=name).json()["client_name"] == shown


def test_registrations_are_limited(client):
    codes = [register(client).status_code for _ in range(61)]
    assert codes == [201] * 60 + [429]
    assert int(register(client).headers["retry-after"]) > 0


def test_unused_apps_are_forgotten(client, db):
    ids = [register(client).json()["client_id"] for _ in range(2)]
    old = {"created_at": utcnow() - timedelta(days=8)}
    db.execute(update(OAuthClient).where(OAuthClient.id == ids[0]).values(**old))
    db.commit()
    register(client)
    assert db.get(OAuthClient, ids[0]) is None and db.get(OAuthClient, ids[1])


@pytest.fixture(scope="module")
def running():
    """The app with /mcp started."""
    with TestClient(app) as client:
        yield client


def test_from_the_address_to_a_tool_list(running, db):
    session, app_id = user(running), new_app(running)
    page = authorize(running, app_id)
    assert page.startswith(f"{WEB}/authorize?request=")
    path = f"/api/oauth/requests/{query(page)['request']}"
    assert running.get(path).status_code == 401  # only for a logged-in user
    shown = running.get(path, headers=bearer(session)).json()
    assert shown == {"app": "Claude", "returns_to": "claude.ai", "on_this_computer": False}

    said = running.post(path, json={"allow": True}, headers=bearer(session)).json()
    assert said["redirect_to"].startswith(f"{CALLBACK}?")
    back = query(said["redirect_to"])
    assert back["state"] == "a state/+&=" and back["iss"] == API

    made = exchange(running, app_id, back["code"])
    assert made.status_code == 200 and made.headers["cache-control"] == "no-store"
    tokens = made.json()
    assert tokens["token_type"] == "Bearer" and tokens["expires_in"] == 3600
    assert mcp_status(running, tokens["access_token"]) == 200
    # Nothing that opens the account is readable in the database.
    stored = (
        db.scalars(select(OAuthToken.token_hash)).all()
        + db.scalars(select(OAuthRequest.code_hash)).all()
    )
    assert not {tokens["access_token"], back["code"]} & set(stored)


def test_cancel_tells_the_app_and_gives_nothing(client):
    back = query(answer(client, user(client), new_app(client), allow=False))
    assert back["error"] == "access_denied" and "code" not in back
    assert back["state"] == "a state/+&=" and back["iss"] == API


def test_a_question_is_answered_once(client):
    session = user(client)
    path = f"/api/oauth/requests/{query(authorize(client, new_app(client)))['request']}"
    assert client.post(path, json={"allow": True}, headers=bearer(session)).status_code == 200
    for allow in (True, False):
        again = client.post(path, json={"allow": allow}, headers=bearer(session))
        assert again.status_code == 404
    assert client.get(path, headers=bearer(session)).status_code == 404


def test_a_question_does_not_wait_forever(client, db):
    session = user(client)
    request = query(authorize(client, new_app(client)))["request"]
    past = {"expires_at": utcnow() - timedelta(seconds=1)}
    db.execute(update(OAuthRequest).where(OAuthRequest.id == request).values(**past))
    db.commit()
    said = client.post(
        f"/api/oauth/requests/{request}", json={"allow": True}, headers=bearer(session)
    )
    assert said.status_code == 404


def test_older_clients_may_leave_out_what_is_optional(client):
    session, app_id = user(client), new_app(client)
    back = answer(client, session, app_id, redirect_uri=None, scope=None, state=None, resource=None)
    assert back.startswith(CALLBACK) and "state" not in query(back)
    made = exchange(client, app_id, query(back)["code"], redirect_uri=None, resource=None)
    assert made.status_code == 200, made.text


def test_a_local_app_may_change_its_port_only(client):
    app_id = new_app(client, "http://localhost/callback")
    session = user(client)
    here = "http://localhost:51234/callback"
    code = query(answer(client, session, app_id, redirect_uri=here))["code"]
    assert exchange(client, app_id, code, redirect_uri=here).status_code == 200
    for other in ("http://127.0.0.1:51234/callback", "http://localhost:51234/other"):
        assert authorize(client, app_id, redirect_uri=other) == f"{WEB}/authorize?problem=app"


def test_connecting_again_replaces_the_old_connection(running):
    session = user(running)
    app_id, first = connect(running, session)
    _, second = connect(running, session, app_id)
    assert mcp_status(running, first["access_token"]) == 401
    assert mcp_status(running, second["access_token"]) == 200
