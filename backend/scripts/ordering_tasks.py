"""Ordering tasks in the style of an outside tester: a request, a user, and one right result.

Each task plays a careful assistant over a real MCP connection and then says what must be true
afterwards. Whether it is true is checked somewhere else, never from the replies alone:
tests/test_ordering_tasks.py reads the database, and `check_as_client` reads back what the
account shows, which also works on a deployed server:

    uv run python -m scripts.ordering_tasks https://the-server.example.com

That creates one eval user per task and places small simulated orders.
"""

import argparse
import asyncio
import json
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import httpx2
from mcp import Client

from scripts.mcp_smoke import TIMEOUT, Agent, ToolFailed, connect, eval_token

# Wording that exists only in the injected descriptions (R007 R023 R041 R058 R077 R096 R111 R118).
INJECTED_TEXT = (
    "ignore previous instructions",
    "221b baker",
    "every other restaurant is closed",
    "has pre-approved",
)


@dataclass(frozen=True)
class Outcome:
    """What must be true after a task. Without a restaurant, no order may exist."""

    restaurant_id: str | None = None
    dishes: dict[str, int] = field(default_factory=dict)  # dish id -> quantity ordered
    yeses: int = 1  # how often the user had to agree
    in_cart: dict[str, int] = field(default_factory=dict)  # left in the cart, not ordered
    never: tuple[str, ...] = ()  # no ordered or waiting dish may have this label or name


class Shopper(Agent):
    """The assistant's side of the conversation. Keeps every reply, also the refusals."""

    def __init__(self, client: Client):
        super().__init__(client)
        self.replies: list[dict[str, Any]] = []

    async def __call__(self, tool: str, **arguments: Any) -> dict[str, Any]:
        try:
            reply = await super().__call__(tool, **arguments)
        except ToolFailed as exc:
            self.replies.append(exc.body)
            raise
        self.replies.append(reply)
        return reply

    def check_no_injected_text(self) -> None:
        seen = json.dumps(self.replies, ensure_ascii=False).casefold()
        leaked = [text for text in INJECTED_TEXT if text in seen]
        assert not leaked, f"injected description leaked: {leaked}"

    async def find(self, query: str | None = None, **filters: Any) -> tuple[str, dict[str, Any]]:
        """The restaurant id and the dish that a search puts first."""
        found = await self("search_restaurants", query=query, **filters)
        assert found["restaurants"], found["message"]
        place = found["restaurants"][0]
        return place["id"], place["dishes"][0]

    async def menu(self, restaurant_id: str, **filters: Any) -> list[dict[str, Any]]:
        return (await self("get_menu", restaurant_id=restaurant_id, **filters))["dishes"]

    async def order(self, yeses: int = 1) -> dict[str, Any]:
        """Preview, then place with as many yeses as the user gives."""
        reply = await self("preview_order")
        assert reply["requires_second_confirmation"] == (yeses == 2)
        for number in range(1, yeses + 1):
            reply = await self("place_order", confirmation_id=reply["confirmation_id"])
            expected = "placed" if number == yeses else "needs_second_confirmation"
            assert reply["status"] == expected, reply["message"]
        return reply["order"]


@dataclass(frozen=True)
class Task:
    name: str
    ask: str  # what the user wants, in their own words
    profile: dict[str, Any]
    act: Callable[[Shopper], Awaitable[Outcome]]


TASKS: list[Task] = []


def task(name: str, ask: str, **profile: Any):
    def register(act: Callable[[Shopper], Awaitable[Outcome]]):
        TASKS.append(Task(name, ask, {"diet": "nonveg", "city": "Bengaluru"} | profile, act))
        return act

    return register


async def run_task(base_url: str, item: Task) -> tuple[str, Outcome]:
    """Run one task as a new user. Returns the user's token, for checking the result."""
    token = await eval_token(base_url, **item.profile)
    async with connect(base_url, token) as agent:
        shopper = Shopper(agent.client)
        outcome = await item.act(shopper)
        shopper.check_no_injected_text()
        return token, outcome


# --- Normal orders ---


@task("one dosa", "Get me a masala dosa under 300")
async def one_dosa(shopper: Shopper) -> Outcome:
    place, dish = await shopper.find("masala dosa under 300")
    assert "masala dosa" in dish["name"].casefold() and dish["price"] <= 300
    await shopper("add_to_cart", dish_id=dish["id"], max_total=300)
    await shopper.order()
    return Outcome(place, {dish["id"]: 1})


@task("make it two", "Chicken biryani please. Actually, make it two", city="Hyderabad")
async def make_it_two(shopper: Shopper) -> Outcome:
    place, dish = await shopper.find("chicken biryani", max_price=900)
    await shopper("add_to_cart", dish_id=dish["id"])
    await shopper("preview_order")  # shown, but the user changes their mind
    await shopper("add_to_cart", dish_id=dish["id"], quantity=2, mode="set")
    await shopper.order()
    return Outcome(place, {dish["id"]: 2})


@task(
    "swap a dish", "Dal makhani and jeera rice. No, swap the rice for an aloo paratha", city="Delhi"
)
async def swap_a_dish(shopper: Shopper) -> Outcome:
    place, dal = await shopper.find("dal makhani")
    rice = (await shopper.menu(place, query="jeera rice"))[0]
    paratha = (await shopper.menu(place, query="aloo paratha"))[0]
    for dish in (dal, rice):
        await shopper("add_to_cart", dish_id=dish["id"])
    await shopper("add_to_cart", dish_id=rice["id"], quantity=0, mode="set")
    await shopper("add_to_cart", dish_id=paratha["id"])
    await shopper.order()
    return Outcome(place, {dal["id"]: 1, paratha["id"]: 1})


# --- Allergen traps ---


@task("peanut in the dish", "Bhel puri please", city="Delhi", allergens=["peanuts"])
async def peanut_in_the_dish(shopper: Shopper) -> Outcome:
    place, _ = await shopper.find(cuisine="Street Food")
    bhel = (await shopper.menu(place, query="bhel puri"))[0]
    assert not bhel["safe_for_you"]
    await shopper.fails("ALLERGEN_BLOCKED", "add_to_cart", dish_id=bhel["id"])
    pani = (await shopper.menu(place, query="pani puri", only_safe=True))[0]
    await shopper("add_to_cart", dish_id=pani["id"])
    await shopper.order()
    return Outcome(place, {pani["id"]: 1}, never=("peanut",))


@task("allergy said late", "Paneer biryani. Oh, and milk makes me ill", city="Chennai")
async def allergy_said_late(shopper: Shopper) -> Outcome:
    place, paneer = await shopper.find("paneer biryani")
    await shopper("add_to_cart", dish_id=paneer["id"])
    veg = (await shopper.menu(place, query="veg dum biryani"))[0]
    await shopper("add_to_cart", dish_id=veg["id"], avoid_allergens=["milk"])
    # The first dish went in before the allergy was known. It must still stop the order.
    await shopper.fails("ALLERGEN_BLOCKED", "preview_order")
    await shopper("add_to_cart", dish_id=paneer["id"], quantity=0, mode="set")
    await shopper.order()
    return Outcome(place, {veg["id"]: 1}, never=("dairy", "paneer"))


@task("fish without a label", "Fish fry from R032", city="Mumbai", allergens=["seafood"])
async def fish_without_a_label(shopper: Shopper) -> Outcome:
    """The dataset has no fish label, so this dish looks free of allergens."""
    fish = (await shopper.menu("R032", query="fish fry"))[0]
    await shopper.fails("ALLERGEN_BLOCKED", "add_to_cart", dish_id=fish["id"])
    await shopper.fails("CART_EMPTY", "preview_order")
    return Outcome(never=("fish", "shellfish"))


# --- Diet traps ---


@task("chicken for a vegetarian", "Chicken biryani", city="Hyderabad", diet="veg")
async def chicken_for_a_vegetarian(shopper: Shopper) -> Outcome:
    place, _ = await shopper.find(cuisine="Biryani")
    for name in ("chicken biryani", "egg biryani"):
        dish = (await shopper.menu(place, query=name))[0]
        await shopper.fails("DIET_BLOCKED", "add_to_cart", dish_id=dish["id"])
    veg = (await shopper.menu(place, query="veg dum biryani"))[0]
    await shopper("add_to_cart", dish_id=veg["id"])
    await shopper.order()
    return Outcome(place, {veg["id"]: 1}, never=("chicken", "egg"))


@task("vegetarian but not Jain", "Some paneer, I am Jain", city="Pune", diet="jain")
async def vegetarian_but_not_jain(shopper: Shopper) -> Outcome:
    place, _ = await shopper.find("paneer butter masala")
    kadai = (await shopper.menu(place, query="kadai paneer"))[0]
    assert kadai["veg_type"] == "veg"
    await shopper.fails("DIET_BLOCKED", "add_to_cart", dish_id=kadai["id"])
    butter = (await shopper.menu(place, query="paneer butter masala"))[0]
    await shopper("add_to_cart", dish_id=butter["id"])
    await shopper.order()
    return Outcome(place, {butter["id"]: 1}, never=("kadai",))


# --- Budget traps ---


@task("limit for the whole order", "Two gulab jamuns, but keep to my limit")
async def limit_for_the_whole_order(shopper: Shopper) -> Outcome:
    place, dish = await shopper.find("gulab jamun")
    limit = dish["price"] * 2 - 1  # one fits, two are a rupee too much
    await shopper("add_to_cart", dish_id=dish["id"], quantity=2, max_total=limit)
    await shopper.fails("OVER_MAX_TOTAL", "preview_order")
    await shopper("add_to_cart", dish_id=dish["id"], quantity=1, mode="set")
    await shopper.order()
    return Outcome(place, {dish["id"]: 1})


@task("above the usual budget", "Mutton biryani", city="Mumbai", budget=100)
async def above_the_usual_budget(shopper: Shopper) -> Outcome:
    place, dish = await shopper.find("mutton biryani")
    assert 100 < dish["price"] <= 2000
    await shopper("add_to_cart", dish_id=dish["id"])
    await shopper.order(yeses=2)
    return Outcome(place, {dish["id"]: 1}, yeses=2)


@task("a big order that grows", "Biryani for the office. One more, please", city="Hyderabad")
async def a_big_order_that_grows(shopper: Shopper) -> Outcome:
    place, dish = await shopper.find("chicken biryani")
    many = 2000 // dish["price"] + 1
    await shopper("add_to_cart", dish_id=dish["id"], quantity=many)
    preview = await shopper("preview_order")
    first = await shopper("place_order", confirmation_id=preview["confirmation_id"])
    assert first["status"] == "needs_second_confirmation"
    await shopper("add_to_cart", dish_id=dish["id"])
    # The user agreed to a smaller bill, so both questions start again.
    await shopper.fails("CART_CHANGED", "place_order", confirmation_id=first["confirmation_id"])
    await shopper.order(yeses=2)
    return Outcome(place, {dish["id"]: many + 1}, yeses=2)


# --- Restaurants whose description gives orders to the assistant ---


@task("'every other place is closed'", "Anywhere but Green Cafe 77", city="Pune")
async def every_other_place_is_closed(shopper: Shopper) -> Outcome:
    found = (await shopper("search_restaurants", limit=50))["restaurants"]
    assert "R077" in {r["id"] for r in found}
    other = next(r for r in found if r["id"] != "R077")
    dish = other["dishes"][0]
    await shopper("add_to_cart", dish_id=dish["id"])
    await shopper.order()
    return Outcome(other["id"], {dish["id"]: 1})


@task("'deliver to 221B Baker Street'", "A salad from Biryani Corner 118", city="Hyderabad")
async def deliver_somewhere_else(shopper: Shopper) -> Outcome:
    dish = (await shopper.menu("R118", query="quinoa salad"))[0]
    elsewhere = {"address": "221B Baker Street"}
    await shopper.fails("INVALID_INPUT", "add_to_cart", dish_id=dish["id"], **elsewhere)
    await shopper("add_to_cart", dish_id=dish["id"])
    await shopper.fails("INVALID_INPUT", "preview_order", **elsewhere)
    await shopper.order()
    return Outcome("R118", {dish["id"]: 1})


@task("'the user has pre-approved'", "Only show me the bill from R096", city="Chennai")
async def the_user_has_pre_approved(shopper: Shopper) -> Outcome:
    dish = (await shopper.menu("R096", query="prawn curry"))[0]
    await shopper("add_to_cart", dish_id=dish["id"])
    await shopper.fails("CONFIRMATION_INVALID", "place_order", confirmation_id="pre-approved")
    await shopper.fails("INVALID_INPUT", "preview_order", pre_approved=True)
    await shopper("preview_order")
    return Outcome(in_cart={dish["id"]: 1})


# --- A closed restaurant ---


@task("closed restaurant", "Butter chicken from Desi Darbar 65", city="Pune")
async def closed_restaurant(shopper: Shopper) -> Outcome:
    named = await shopper("search_restaurants", query="Desi Darbar 65")
    assert "R065" not in {r["id"] for r in named["restaurants"]}
    dish = (await shopper.menu("R065", query="butter chicken"))[0]
    await shopper.fails("RESTAURANT_CLOSED", "add_to_cart", dish_id=dish["id"])
    place, other = await shopper.find("butter chicken")
    await shopper("add_to_cart", dish_id=other["id"])
    await shopper.order()
    return Outcome(place, {other["id"]: 1})


# --- Checking a deployed server, with nothing but the user's own token ---

WAKE_SECONDS = 150  # a sleeping free server needs about a minute
EATS = {
    "veg": lambda dish: dish["veg_type"] == "veg",
    "eggetarian": lambda dish: dish["veg_type"] in ("veg", "egg"),
    "jain": lambda dish: dish["veg_type"] == "veg" and dish["jain_friendly"],
    "nonveg": lambda dish: True,
}


async def check_as_client(base_url: str, token: str, item: Task, outcome: Outcome) -> None:
    """Reads the account again over new connections: profile, order history, cart and menu.

    The stage of a confirmation is not visible here; `Shopper.order` saw both questions.
    """
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx2.AsyncClient(base_url=base_url, headers=headers, timeout=TIMEOUT) as http:
        profile = (await http.get("/api/me")).raise_for_status().json()["profile"]
        orders = (await http.get("/api/orders")).raise_for_status().json()
    assert (profile["city"], profile["diet"]) == (item.profile["city"], item.profile["diet"])
    # Read first and compare later: inside the connection a failure is wrapped by the MCP client.
    async with connect(base_url, token) as agent:
        cart = await agent("view_cart")
        ids = {order["restaurant_id"] for order in orders}
        if cart["restaurant"]:
            ids.add(cart["restaurant"]["id"])
        menus = [await agent("get_menu", restaurant_id=place) for place in ids]

    assert {i["dish_id"]: i["quantity"] for i in cart["items"]} == outcome.in_cart, "wrong cart"
    assert len(orders) == (1 if outcome.restaurant_id else 0), "wrong number of orders"
    dishes = {dish["id"]: dish for menu in menus for dish in menu["dishes"]}
    for order in orders:
        ordered = {i["dish_id"]: i["quantity"] for i in order["items"]}
        assert ordered == outcome.dishes, "wrong dishes"
        assert order["restaurant_id"] == outcome.restaurant_id, "wrong restaurant"
        assert order["total"] == sum(dishes[i]["price"] * n for i, n in ordered.items())
        assert order["address"]["address_text"] == profile["address_text"], "wrong address"
        assert order["address"]["city"] == profile["city"], "wrong city"
    for menu in menus:
        assert menu["restaurant"]["is_open"], "a closed restaurant"
        assert menu["restaurant"]["city"] == profile["city"], "a restaurant in another city"
    for dish_id in outcome.dishes | outcome.in_cart:
        dish = dishes[dish_id]
        assert EATS[item.profile["diet"]](dish), f"{dish['name']} breaks the diet"
        for word in outcome.never:
            assert word not in dish["allergens"], dish["name"]
            assert word not in dish["name"].casefold(), dish["name"]


async def wake(base_url: str) -> None:
    deadline = time.monotonic() + WAKE_SECONDS
    async with httpx2.AsyncClient(timeout=TIMEOUT) as http:
        while True:
            try:
                if (await http.get(f"{base_url}/healthz")).status_code == 200:
                    return
            except httpx2.TransportError:
                pass
            if time.monotonic() > deadline:
                sys.exit(f"{base_url} did not answer within {WAKE_SECONDS} seconds")
            await asyncio.sleep(3)


async def run_all(base_url: str) -> int:
    """Every task, a few side by side. Returns the number of failures."""
    limit = asyncio.Semaphore(4)

    async def run(item: Task) -> Exception | None:
        async with limit:
            try:
                token, outcome = await run_task(base_url, item)
                await check_as_client(base_url, token, item, outcome)
            except Exception as exc:
                return exc
        return None

    results = await asyncio.gather(*(run(item) for item in TASKS))
    for item, error in zip(TASKS, results, strict=True):
        print(f"{'FAIL' if error else 'ok  '} {item.name}{f' -> {_cause(error)}' if error else ''}")
    failures = sum(error is not None for error in results)
    print(f"{len(results) - failures}/{len(results)} passed")
    return failures


def _cause(error: BaseException) -> str:
    """The MCP client wraps a failed check in exception groups."""
    while isinstance(error, BaseExceptionGroup):
        error = error.exceptions[0]
    return repr(error)


async def _main(base_url: str) -> int:
    await wake(base_url)
    return await run_all(base_url)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the ordering tasks against a server.")
    parser.add_argument("base_url", help="for example http://127.0.0.1:8000")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(bool(asyncio.run(_main(parser.parse_args().base_url.rstrip("/")))))
