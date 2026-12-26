"""What clients with a plain bearer token rely on. Written before OAuth was added.

Every test runs with the OAuth settings absent and present: signing in through the browser is an
addition, and must not change anything for a client that brings its own token.
"""

from datetime import timedelta

import httpx2
import pytest
from sqlalchemy import select, update

from app.config import get_settings
from app.db import get_sessionmaker, utcnow
from app.models import ApiToken
from app.services.auth import hash_token
from scripts.mcp_smoke import TOOLS, connect
from scripts.seed import seed

pytestmark = pytest.mark.anyio

UNAUTHORIZED = {
    "code": "UNAUTHORIZED",
    "message": "Missing, invalid, expired or revoked token.",
    "suggestion": "Log in and send Authorization: Bearer <token>.",
}
ARGUMENTS = {
    "search_restaurants": "query cuisine veg_only max_price min_rating max_eta_minutes min_spice "
    "max_spice exclude_allergens city include_closed limit",
    "get_menu": "restaurant_id query only_safe min_spice max_spice",
    "add_to_cart": "dish_id restaurant_id quantity mode replace_cart avoid_allergens max_total",
    "view_cart": "",
    "preview_order": "",
    "place_order": "confirmation_id",
    "track_order": "order_id",
    "cancel_order": "order_id",
}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module", autouse=True)
def dataset():
    with get_sessionmaker()() as session:
        seed(session)


@pytest.fixture(autouse=True, params=["oauth off", "oauth on"])
def oauth_settings(request, monkeypatch, live_server):
    on = request.param == "oauth on"
    monkeypatch.setenv("PUBLIC_URL", live_server if on else "")
    monkeypatch.setenv("WEB_URL", "http://127.0.0.1:3000" if on else "")
    get_settings.cache_clear()
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


@pytest.fixture
async def http(live_server):
    async with httpx2.AsyncClient(base_url=live_server, timeout=60) as client:
        yield client


async def rpc(http, token, method="tools/list", path="/mcp", scheme="Bearer", **params):
    headers = {"Accept": "application/json"}
    if token is not None:
        headers["Authorization"] = f"{scheme} {token}"
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    return await http.post(path, json=body, headers=headers)


async def eval_token(http, **body):
    response = await http.post("/api/eval/token", json={"diet": "nonveg", **body})
    assert response.status_code == 200, response.text
    assert set(response.json()) == {"token"}
    return response.json()["token"]


async def account(http, email):
    body = {"email": email, "password": "correct horse"}
    response = await http.post("/api/auth/signup", json=body)
    if response.status_code == 409:
        response = await http.post("/api/auth/login", json=body)
    return response.json()["token"]


async def test_eval_token_is_ready_to_use(http, live_server):
    body = {"diet": "veg", "allergens": ["peanut"], "city": "Pune", "budget": 400}
    token = await eval_token(http, **body)
    assert token.startswith("tg_") and token != await eval_token(http, **body)
    me = (await http.get("/api/me", headers={"Authorization": f"Bearer {token}"})).json()
    assert me["is_eval"] and me["profile"]["diet"] == "veg"
    assert me["profile"]["allergens"] == ["peanut"] and me["profile"]["city"] == "Pune"
    assert me["profile"]["default_budget"] == 400
    with get_sessionmaker()() as db:
        row = db.scalar(select(ApiToken).where(ApiToken.token_hash == hash_token(token)))
    assert timedelta(days=6, hours=23) < row.expires_at - utcnow() <= timedelta(days=7)
    async with connect(live_server, token) as agent:
        assert (await agent("view_cart"))["items"] == []


async def test_first_request_needs_no_handshake(http):
    token = await eval_token(http)
    for path in ("/mcp", "/mcp/"):
        for scheme in ("Bearer", "bearer"):
            response = await rpc(http, token, path=path, scheme=scheme)
            assert response.status_code == 200, response.text
            assert response.headers["content-type"].startswith("application/json")


async def test_the_eight_tools_and_their_arguments(http):
    tools = (await rpc(http, await eval_token(http))).json()["result"]["tools"]
    assert {t["name"] for t in tools} == TOOLS
    for tool in tools:
        assert set(tool["inputSchema"]["properties"]) == set(ARGUMENTS[tool["name"]].split())
        assert set(tool) == {
            "name",
            "title",
            "description",
            "inputSchema",
            "outputSchema",
            "annotations",
        }


@pytest.mark.parametrize("token", [None, "wrong", "tg_wrong", "a b"])
@pytest.mark.parametrize("path", ["/mcp", "/mcp/"])
async def test_a_bad_token_gets_the_same_401(http, token, path):
    response = await rpc(http, token, path=path)
    assert response.status_code == 401
    assert response.json() == UNAUTHORIZED
    assert response.headers["content-type"] == "application/json"
    assert response.headers["www-authenticate"].startswith("Bearer")


async def test_the_api_keeps_its_plain_401(http):
    response = await http.get("/api/me")
    assert response.status_code == 401 and response.json() == UNAUTHORIZED
    assert response.headers["www-authenticate"] == "Bearer"


async def test_an_expired_token_is_refused(http):
    token = await eval_token(http)
    with get_sessionmaker()() as db:
        old = {"expires_at": utcnow() - timedelta(seconds=1)}
        db.execute(update(ApiToken).where(ApiToken.token_hash == hash_token(token)).values(**old))
        db.commit()
    assert (await rpc(http, token)).status_code == 401


async def test_tokens_from_the_connect_page_and_sessions(http):
    session = await account(http, "contract@example.com")
    login = {"Authorization": f"Bearer {session}"}
    assert (await rpc(http, session)).status_code == 200  # Genie calls /mcp with it
    made = await http.post("/api/tokens", json={"label": "Cursor"}, headers=login)
    assert made.status_code == 201
    token = made.json()
    assert set(token) == {"token", "id", "label", "expires_at", "revoked_at"}
    assert token["token"].startswith("tg_") and token["label"] == "Cursor"
    assert (await rpc(http, token["token"])).status_code == 200
    listed = (await http.get("/api/tokens", headers=login)).json()
    mine = next(t for t in listed if t["id"] == token["id"])
    assert set(mine) == {"id", "label", "expires_at", "revoked_at"}
    gone = await http.delete(f"/api/tokens/{token['id']}", headers=login)
    assert gone.status_code == 204
    assert (await rpc(http, token["token"])).status_code == 401
    assert (await rpc(http, session)).status_code == 200
