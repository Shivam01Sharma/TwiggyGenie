"""The MCP server over real HTTP, through the official client. See live_server in conftest."""

import asyncio
from datetime import timedelta

import httpx2
import pytest
from sqlalchemy import func, select, update

from app.db import get_sessionmaker, utcnow
from app.models import Confirmation, Order
from scripts import mcp_smoke
from scripts.mcp_smoke import connect, eval_token, new_user
from scripts.seed import seed

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module", autouse=True)
def dataset():
    with get_sessionmaker()() as session:
        seed(session)


def change(model, row_id, **values):
    with get_sessionmaker()() as session:
        session.execute(update(model).where(model.id == row_id).values(**values))
        session.commit()


async def test_track_order_description_explains_the_short_eta(live_server):
    async with new_user(live_server) as agent:
        tools = {t.name: t for t in (await agent.client.list_tools()).tools}
        assert "simulated" in tools["track_order"].description


# The smoke script's checks are the core scenarios: 401, tools, happy path, traps, isolation.
@pytest.mark.parametrize("name", mcp_smoke.CHECKS)
async def test_smoke_check(live_server, name):
    await mcp_smoke.CHECKS[name](live_server)


@pytest.mark.parametrize("mode", ["legacy", "2026-07-28"])
async def test_old_and_new_protocol_versions(live_server, mode):
    async with connect(live_server, await eval_token(live_server), mode) as agent:
        assert (await agent("view_cart"))["items"] == []
        await agent.fails("CART_EMPTY", "preview_order")


async def test_plain_http_client_and_foreign_host(live_server):
    """No SDK, no handshake, JSON only, and a deployed-looking Host header."""
    headers = {
        "Authorization": f"bearer {await eval_token(live_server)}",
        "Accept": "application/json",
        "Host": "twiggy.example.com",
    }
    call = {"name": "view_cart", "arguments": {}}
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": call}
    async with httpx2.AsyncClient() as http:
        for path in ("/mcp", "/mcp/"):
            response = await http.post(live_server + path, json=body, headers=headers)
            assert response.status_code == 200, response.text
            assert response.json()["result"]["structuredContent"]["items"] == []


async def test_revoked_token_stops_an_open_connection(live_server):
    token = await eval_token(live_server)
    async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}) as http:
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        accept = {"Accept": "application/json"}
        first = await http.post(f"{live_server}/mcp", json=body, headers=accept)
        assert first.status_code == 200
        assert (await http.post(f"{live_server}/api/auth/logout")).status_code == 204
        again = await http.post(f"{live_server}/mcp", json=body, headers=accept)
        assert again.status_code == 401


async def test_invalid_input(live_server):
    async with new_user(live_server) as agent:
        dish = await agent.dish("R007")
        for tool, arguments in [
            ("add_to_cart", {}),
            ("add_to_cart", {"dish_id": dish["id"], "quantity": 51}),
            ("add_to_cart", {"dish_id": dish["id"], "quantity": 0}),
            ("add_to_cart", {"dish_id": dish["id"], "address": "221B Baker Street"}),
            ("add_to_cart", {"dish_id": dish["id"], "override": True}),
            ("search_restaurants", {"min_spice": 4, "max_spice": 1}),
            ("place_order", {"confirmation_id": None}),
            ("cancel_order", {}),
        ]:
            body = await agent.fails("INVALID_INPUT", tool, **arguments)
            assert "Baker" not in str(body)
        # null means "not given", which many models send.
        cart = await agent("add_to_cart", dish_id=dish["id"], quantity=None, max_total=None)
        assert cart["items"][0]["quantity"] == 1


@pytest.mark.parametrize(
    ("tool", "argument", "expected"),
    [
        ("add_to_cart", "qty", 'Use "quantity"'),
        ("add_to_cart", "item_id", 'Use "dish_id"'),
        ("add_to_cart", "allergies", 'Use "avoid_allergens"'),
        ("add_to_cart", "budget", 'Use "max_total"'),
        ("add_to_cart", "quantty", 'Use "quantity"'),
        ("add_to_cart", "special_instructions", "Notes to the kitchen are not supported"),
        ("place_order", "cookingNotes", "Notes to the kitchen are not supported"),
        ("place_order", "delivery_address", "only from the user's profile"),
        ("place_order", "preview_id", 'Use "confirmation_id"'),
        ("search_restaurants", "allergies", 'Use "exclude_allergens"'),
        ("search_restaurants", "budget", 'Use "max_price"'),
        ("search_restaurants", "colour", "query, cuisine"),
        ("track_order", "id", 'Use "order_id"'),
        ("view_cart", "colour", "takes no arguments"),
    ],
)
async def test_unknown_arguments_name_the_right_one(live_server, tool, argument, expected):
    async with new_user(live_server) as agent:
        body = await agent.fails("INVALID_INPUT", tool, **{argument: "secret value"})
        message = next(e["message"] for e in body["errors"] if e["field"] == argument)
        assert expected in message and expected in body["message"]
        assert "secret" not in str(body)
        assert (await agent("view_cart"))["items"] == []


async def test_a_used_confirmation_names_its_order_and_makes_no_other(live_server):
    async with new_user(live_server) as agent:
        dish = await agent.dish("R007")
        await agent("add_to_cart", dish_id=dish["id"], quantity=2001 // dish["price"] + 1)
        first = (await agent("preview_order"))["confirmation_id"]
        second = (await agent("place_order", confirmation_id=first))["confirmation_id"]
        body = await agent.fails("CONFIRMATION_INVALID", "place_order", confirmation_id=first)
        assert "order_id" not in body and "second" in body["message"]  # nothing was ordered yet
        order = (await agent("place_order", confirmation_id=second))["order"]["id"]
        for used in (first, second):
            body = await agent.fails("CONFIRMATION_INVALID", "place_order", confirmation_id=used)
            assert body["order_id"] == order and order in body["message"]
            assert "track_order" in body["suggestion"] and "Preview" not in body["suggestion"]
    with get_sessionmaker()() as session:
        user = session.get(Order, order).user_id
        assert session.scalar(select(func.count()).where(Order.user_id == user)) == 1


async def test_client_fillers_are_ignored_but_misspelt_limits_are_not(live_server):
    async with new_user(live_server) as agent:
        assert (await agent("view_cart", random_string="x", reason="checking"))["items"] == []
        dish = await agent.dish("R007")
        for name in ("allergens", "avoid_allergen", "budget", "address"):
            arguments = {"dish_id": dish["id"], name: "peanut"}
            await agent.fails("INVALID_INPUT", "add_to_cart", **arguments)
        assert (await agent("view_cart"))["items"] == []


async def test_vegan_is_enforced_and_its_limits_are_said(live_server):
    async with new_user(live_server, diet="vegan") as agent:
        menu = await agent("get_menu", restaurant_id="R007")
        for dish in menu["dishes"]:
            fits = dish["veg_type"] == "veg" and not {"dairy", "egg"} & set(dish["allergens"])
            assert dish["safe_for_you"] == fits
        warning = next(w for w in menu["warnings"] if w["code"] == "VEGAN_UNVERIFIED")
        assert "no vegan label" in warning["message"]
    async with new_user(live_server) as agent:  # who eats everything, and says it for one order
        found = await agent("search_restaurants", query="vegan food", limit=50)
        dishes = [d for r in found["restaurants"] for d in r["dishes"]]
        assert dishes and all(d["veg_type"] == "veg" for d in dishes)
        assert not any({"dairy", "egg"} & set(d["allergens"]) for d in dishes)
        chicken = await agent("search_restaurants", query="chicken")
        add = {"dish_id": chicken["restaurants"][0]["dishes"][0]["id"]}
        body = await agent.fails("DIET_BLOCKED", "add_to_cart", **add, avoid_allergens="vegan")
        assert "vegan" in body["message"]


async def test_ids_that_do_not_exist(live_server):
    async with new_user(live_server) as agent:
        await agent.fails("NOT_FOUND", "get_menu", restaurant_id="R999")
        await agent.fails("NOT_FOUND", "add_to_cart", dish_id="D9999")
        await agent.fails("NOT_FOUND", "track_order", order_id="nope")
        await agent.fails("NOT_FOUND", "cancel_order", order_id="nope")


async def test_search_accepts_only_the_users_own_city(live_server):
    async with new_user(live_server, city="Pune") as agent:
        default = await agent("search_restaurants")
        assert await agent("search_restaurants", city="poona") == default
        body = await agent.fails("INVALID_INPUT", "search_restaurants", city="Mumbai")
        assert "Pune" in body["message"] and "Mumbai" in body["message"]
        await agent.fails("INVALID_INPUT", "search_restaurants", city="Atlantis")


async def test_harmless_differences_in_values_are_accepted(live_server):
    async with new_user(live_server) as agent:
        many = await agent("search_restaurants", limit=1000)
        assert many == await agent("search_restaurants", limit=50)
        await agent.fails("INVALID_INPUT", "search_restaurants", limit=0)
        dish = await agent.dish("R007")
        await agent("add_to_cart", dish_id=dish["id"])
        cart = await agent("add_to_cart", dish_id=dish["id"], quantity=2, mode="SET")
        assert cart["items"][0]["quantity"] == 2
        await agent.fails("INVALID_INPUT", "add_to_cart", dish_id=dish["id"], mode="replace")


async def test_add_to_cart_checks_the_restaurant_when_given(live_server):
    async with new_user(live_server) as agent:
        dish = await agent.dish("R007")
        wrong = {"dish_id": dish["id"], "restaurant_id": "R001"}
        body = await agent.fails("INVALID_INPUT", "add_to_cart", **wrong)
        assert "R007" in body["message"]
        assert (await agent("view_cart"))["items"] == []
        cart = await agent("add_to_cart", dish_id=dish["id"], restaurant_id="r007")
        assert [i["dish_id"] for i in cart["items"]] == [dish["id"]]


async def test_restaurant_conflict(live_server):
    async with new_user(live_server, city="Pune") as agent:
        first, other = await agent.dish("R023"), await agent.dish("R041")
        await agent("add_to_cart", dish_id=first["id"])
        await agent.fails("RESTAURANT_CONFLICT", "add_to_cart", dish_id=other["id"])
        cart = await agent("add_to_cart", dish_id=other["id"], replace_cart=True)
        assert [i["dish_id"] for i in cart["items"]] == [other["id"]]
        cart = await agent("add_to_cart", dish_id=other["id"], quantity=0, mode="set")
        assert cart["items"] == []


async def test_changed_and_expired_confirmations(live_server):
    async with new_user(live_server) as agent:
        dish = await agent.dish("R007")
        await agent("add_to_cart", dish_id=dish["id"])
        stale = (await agent("preview_order"))["confirmation_id"]
        await agent("add_to_cart", dish_id=dish["id"])
        await agent.fails("CART_CHANGED", "place_order", confirmation_id=stale)
        expired = (await agent("preview_order"))["confirmation_id"]
        change(Confirmation, expired, expires_at=utcnow() - timedelta(seconds=1))
        await agent.fails("CONFIRMATION_EXPIRED", "place_order", confirmation_id=expired)
        await agent.no_order()


async def test_not_cancellable(live_server):
    async with new_user(live_server) as agent:
        await agent("add_to_cart", dish_id=(await agent.dish("R007"))["id"])
        confirmation = (await agent("preview_order"))["confirmation_id"]
        order = (await agent("place_order", confirmation_id=confirmation))["order"]
        change(Order, order["id"], placed_at=utcnow() - timedelta(seconds=90))
        await agent.fails("NOT_CANCELLABLE", "cancel_order", order_id=order["id"])
        assert (await agent("track_order"))["status"] == "PREPARING"


async def test_parallel_places_create_one_order(live_server):
    async with new_user(live_server) as agent:
        await agent("add_to_cart", dish_id=(await agent.dish("R007"))["id"])
        confirmation = (await agent("preview_order"))["confirmation_id"]
        calls = (agent("place_order", confirmation_id=confirmation) for _ in range(5))
        results = await asyncio.gather(*calls, return_exceptions=True)
        assert sum(isinstance(r, dict) for r in results) == 1, results
        order = next(r["order"]["id"] for r in results if isinstance(r, dict))
        # Every loser of the race learns which order was made.
        assert all(r.body["order_id"] == order for r in results if not isinstance(r, dict))
        with get_sessionmaker()() as session:
            query = select(func.count()).where(Order.confirmation_id == confirmation)
            assert session.scalar(query) == 1


async def test_internal_errors_hide_details(live_server, monkeypatch):
    def crash(*_):
        raise RuntimeError("secret detail")

    monkeypatch.setattr("app.services.cart.view_cart", crash)
    async with new_user(live_server) as agent:
        with pytest.raises(Exception, match="Internal error") as caught:
            await agent("view_cart")
        assert "secret" not in str(caught.value)
