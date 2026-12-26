"""The whole way with the official MCP client, over real HTTP, knowing only the /mcp address.

The SDK discovers, registers, listens for the answer on this computer, trades the code and
refreshes by itself. The test only plays the user in the browser.
"""

from contextlib import asynccontextmanager
from uuid import uuid4

import httpx2
import pytest
from mcp import Client
from mcp.client.oauth import AuthorizationFailedError, BrowserAuth
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import select, update

from app.config import get_settings
from app.db import get_sessionmaker, utcnow
from app.models import OAuthGrant, OAuthToken
from scripts.mcp_smoke import TIMEOUT, TOOLS, Agent, ToolFailed
from scripts.seed import seed
from tests.oauth_flow import bearer, query

pytestmark = pytest.mark.anyio
WEB = "http://127.0.0.1:3999"  # nothing listens there: the test answers instead of the page


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module", autouse=True)
def dataset():
    with get_sessionmaker()() as session:
        seed(session)


@pytest.fixture(autouse=True)
def oauth_on(monkeypatch, live_server):
    monkeypatch.setenv("PUBLIC_URL", live_server)
    monkeypatch.setenv("WEB_URL", WEB)
    get_settings.cache_clear()
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


class Person:
    """Has an account and answers the approval page."""

    def __init__(self, base_url: str, allow: bool = True):
        self.base_url = base_url
        self.allow = allow
        self.asked = 0
        self.session = ""

    async def sign_up(self) -> None:
        async with httpx2.AsyncClient(base_url=self.base_url, timeout=TIMEOUT) as http:
            body = {"email": f"{uuid4().hex}@example.com", "password": "correct horse"}
            self.session = (await http.post("/api/auth/signup", json=body)).json()["token"]
            profile = {"city": "Bengaluru", "address_text": "1 Test Street", "diet": "nonveg"}
            done = await http.put("/api/profile", json=profile, headers=bearer(self.session))
            assert done.status_code == 200, done.text

    async def open_url(self, url: str) -> None:
        self.asked += 1
        async with httpx2.AsyncClient(timeout=TIMEOUT) as browser:
            while not url.startswith(WEB):
                url = (await browser.get(url, follow_redirects=False)).headers["location"]
            path = f"{self.base_url}/api/oauth/requests/{query(url)['request']}"
            shown = (await browser.get(path, headers=bearer(self.session))).json()
            assert shown["app"] == "Test assistant" and shown["on_this_computer"]
            said = await browser.post(
                path, json={"allow": self.allow}, headers=bearer(self.session)
            )
            await browser.get(said.json()["redirect_to"])


@asynccontextmanager
async def assistant(base_url: str, auth: BrowserAuth):
    async with httpx2.AsyncClient(auth=auth, timeout=TIMEOUT) as http:
        transport = streamable_http_client(f"{base_url}/mcp", http_client=http)
        async with Client(transport) as client:
            yield Agent(client)


async def test_order_through_an_app_that_only_knows_the_address(live_server):
    person = Person(live_server)
    await person.sign_up()
    auth = BrowserAuth("Test assistant", open_url=person.open_url)
    async with assistant(live_server, auth) as agent:
        assert {t.name for t in (await agent.client.list_tools()).tools} == TOOLS
        dish = await agent.dish("R007")
        await agent("add_to_cart", dish_id=dish["id"])
        preview = await agent("preview_order")
        placed = await agent("place_order", confirmation_id=preview["confirmation_id"])
        assert placed["status"] == "placed"
    assert person.asked == 1
    async with httpx2.AsyncClient(base_url=live_server, headers=bearer(person.session)) as http:
        orders = (await http.get("/api/orders")).json()
        assert [o["id"] for o in orders] == [placed["order"]["id"]]
        apps = (await http.get("/api/apps")).json()
        assert [a["app"] for a in apps] == ["Test assistant"]


async def test_the_client_refreshes_without_asking_again(live_server):
    person = Person(live_server)
    await person.sign_up()
    auth = BrowserAuth("Test assistant", open_url=person.open_url)
    async with assistant(live_server, auth) as agent:
        await agent("view_cart")
        before = (await auth.for_server(f"{live_server}/mcp").get_tokens()).access_token
        with get_sessionmaker()() as db:  # an hour passes
            db.execute(
                update(OAuthToken).where(OAuthToken.kind == "access").values(expires_at=utcnow())
            )
            db.commit()
        await agent("view_cart")
        after = (await auth.for_server(f"{live_server}/mcp").get_tokens()).access_token
    assert after != before and person.asked == 1


async def test_after_a_disconnect_the_user_is_asked_again(live_server):
    person = Person(live_server)
    await person.sign_up()
    auth = BrowserAuth("Test assistant", open_url=person.open_url)
    async with assistant(live_server, auth) as agent:
        await agent("view_cart")
        async with httpx2.AsyncClient(base_url=live_server, headers=bearer(person.session)) as http:
            app = (await http.get("/api/apps")).json()[0]
            assert (await http.delete(f"/api/apps/{app['id']}")).status_code == 204
        await agent("view_cart")
    assert person.asked == 2
    with get_sessionmaker()() as db:
        assert db.scalar(select(OAuthGrant.revoked_at).where(OAuthGrant.id == app["id"]))


async def test_cancel_connects_nothing(live_server):
    person = Person(live_server, allow=False)
    await person.sign_up()
    auth = BrowserAuth("Test assistant", open_url=person.open_url)
    with pytest.raises(AuthorizationFailedError):
        async with assistant(live_server, auth) as agent:
            await agent("view_cart")
    assert person.asked == 1
    async with httpx2.AsyncClient(base_url=live_server, headers=bearer(person.session)) as http:
        assert (await http.get("/api/apps")).json() == []


async def test_two_people_get_their_own_carts(live_server):
    carts = []
    for quantity in (1, 2):
        person = Person(live_server)
        await person.sign_up()
        auth = BrowserAuth("Test assistant", open_url=person.open_url)
        async with assistant(live_server, auth) as agent:
            dish = await agent.dish("R007")
            cart = await agent("add_to_cart", dish_id=dish["id"], quantity=quantity)
            carts.append(cart["items"][0]["quantity"])
            try:
                await agent("track_order")
            except ToolFailed as exc:
                assert exc.code == "NOT_FOUND"
    assert carts == [1, 2]
