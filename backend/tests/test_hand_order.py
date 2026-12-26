"""Ordering by hand over REST, next to Genie, who uses the same cart through /mcp."""

import httpx2
import pytest

from app.db import get_sessionmaker
from scripts.mcp_smoke import connect, eval_token
from scripts.seed import seed

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module", autouse=True)
def dataset():
    with get_sessionmaker()() as session:
        seed(session)


class Hand:
    """What the web pages send."""

    def __init__(self, base, token):
        headers = {"Authorization": f"Bearer {token}"}
        self.http = httpx2.AsyncClient(base_url=base, headers=headers, timeout=30)

    async def get(self, path, **params):
        response = await self.http.get(f"/api/{path}", params=params)
        assert response.status_code == 200, response.text
        return response.json()

    async def post(self, path, body=None, status=200):
        response = await self.http.post(f"/api/{path}", json=body)
        assert response.status_code == status, response.text
        return response.json()

    async def dish(self, **filters):
        """The first dish of the list, which is one that can be ordered."""
        found = (await self.get("explore/dishes", open_now=True, **filters))["dishes"]
        assert found[0]["safe_for_you"]
        return found[0]


@pytest.fixture
async def both(live_server):
    """One user, by hand and through Genie's tools."""
    token = await eval_token(live_server)
    hand = Hand(live_server, token)
    async with hand.http, connect(live_server, token) as genie:
        yield hand, genie


async def test_a_complete_order_by_hand(both):
    hand, _ = both
    dish = await hand.dish(sort="price")
    menu = await hand.get(f"restaurants/{dish['restaurant']['id']}/menu")
    assert dish["id"] in {d["id"] for d in menu["dishes"]}
    await hand.post("cart/items", {"dish_id": dish["id"], "quantity": 1})
    cart = await hand.post("cart/items", {"dish_id": dish["id"], "quantity": 2, "mode": "set"})
    assert cart["total"] == 2 * dish["price"]
    bill = await hand.post("orders/preview")
    assert bill["total"] == cart["total"] and not bill["requires_second_confirmation"]
    assert await hand.get("orders") == [], "a bill is not an order"
    placed = await hand.post("orders", {"confirmation_id": bill["confirmation_id"]})
    assert placed["status"] == "placed"
    order = await hand.get(f"orders/{placed['order']['id']}")
    assert order["status"] == "PLACED" and order["total"] == bill["total"]
    assert (await hand.get("cart"))["items"] == []
    again = await hand.post("orders", {"confirmation_id": bill["confirmation_id"]}, status=409)
    assert again["code"] == "CONFIRMATION_INVALID" and again["order_id"] == order["id"]
    assert len(await hand.get("orders")) == 1


async def test_above_2000_needs_a_second_yes(both):
    hand, _ = both
    dish = await hand.dish(sort="price")
    quantity = 2000 // dish["price"] + 1
    await hand.post("cart/items", {"dish_id": dish["id"], "quantity": quantity})
    bill = await hand.post("orders/preview")
    assert bill["requires_second_confirmation"]
    asked = await hand.post("orders", {"confirmation_id": bill["confirmation_id"]})
    assert asked["status"] == "needs_second_confirmation" and asked["order"] is None
    assert await hand.get("orders") == []
    placed = await hand.post("orders", {"confirmation_id": asked["confirmation_id"]})
    assert placed["status"] == "placed"


async def test_above_the_usual_budget_needs_a_second_yes(both):
    hand, _ = both
    dish = await hand.dish(sort="price")
    response = await hand.http.put("/api/profile", json={"default_budget": dish["price"] - 1})
    assert response.status_code == 200
    await hand.post("cart/items", {"dish_id": dish["id"]})
    bill = await hand.post("orders/preview")
    asked = await hand.post("orders", {"confirmation_id": bill["confirmation_id"]})
    assert asked["status"] == "needs_second_confirmation"
    assert "budget" in asked["second_confirmation_reason"]


async def test_the_cart_is_shared_with_genie(both):
    hand, genie = both
    dish = await hand.dish()
    await hand.post("cart/items", {"dish_id": dish["id"]})
    assert [i["dish_id"] for i in (await genie("view_cart"))["items"]] == [dish["id"]]
    await genie("add_to_cart", dish_id=dish["id"])
    assert (await hand.get("cart"))["items"][0]["quantity"] == 2


async def test_a_change_by_genie_makes_the_bill_old(both):
    hand, genie = both
    dish = await hand.dish()
    await hand.post("cart/items", {"dish_id": dish["id"]})
    bill = await hand.post("orders/preview")
    await genie("add_to_cart", dish_id=dish["id"])
    refused = await hand.post("orders", {"confirmation_id": bill["confirmation_id"]}, status=409)
    assert refused["code"] == "CART_CHANGED"
    assert await hand.get("orders") == []


async def test_two_bills_of_one_cart_make_one_order(both):
    hand, genie = both
    await hand.post("cart/items", {"dish_id": (await hand.dish())["id"]})
    by_hand = await hand.post("orders/preview")
    by_genie = await genie("preview_order")
    placed = await genie("place_order", confirmation_id=by_genie["confirmation_id"])
    assert placed["status"] == "placed"
    await hand.post("orders", {"confirmation_id": by_hand["confirmation_id"]}, status=409)
    assert len(await hand.get("orders")) == 1


async def test_a_dish_of_another_restaurant_asks_first(both):
    hand, _ = both
    first = await hand.dish()
    found = (await hand.get("explore/dishes", open_now=True, limit=60))["dishes"]
    other = next(d for d in found if d["restaurant"]["id"] != first["restaurant"]["id"])
    await hand.post("cart/items", {"dish_id": first["id"]})
    asked = await hand.post("cart/items", {"dish_id": other["id"]}, status=409)
    assert asked["code"] == "RESTAURANT_CONFLICT"
    assert (await hand.get("cart"))["items"][0]["dish_id"] == first["id"]
    cart = await hand.post("cart/items", {"dish_id": other["id"], "replace_cart": True})
    assert [i["dish_id"] for i in cart["items"]] == [other["id"]]


async def test_a_closed_restaurant_can_be_read_but_not_ordered_from(both):
    hand, _ = both
    found = (await hand.get("explore/restaurants"))["restaurants"]
    shut = next(r for r in found if not r["is_open"])
    menu = await hand.get(f"restaurants/{shut['id']}/menu")
    assert menu["dishes"] and not menu["restaurant"]["is_open"]
    refused = await hand.post("cart/items", {"dish_id": menu["dishes"][0]["id"]}, status=409)
    assert refused["code"] == "RESTAURANT_CLOSED"
