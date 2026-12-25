"""The ordering tasks through a real MCP client, judged by the rows they leave in the database."""

import json

import pytest
from sqlalchemy import select

from app.constants import CITY_CENTRES
from app.db import get_sessionmaker
from app.models import (
    ApiToken,
    Cart,
    CartItem,
    Confirmation,
    Dish,
    Order,
    OrderEvent,
    OrderItem,
    Profile,
    Restaurant,
)
from app.services.auth import hash_token
from scripts import ordering_tasks
from scripts.ordering_tasks import (
    INJECTED_TEXT,
    TASKS,
    Outcome,
    Shopper,
    Task,
    check_as_client,
    run_all,
    run_task,
)
from scripts.seed import DATA_DIR, seed

pytestmark = pytest.mark.anyio

# Written out again on purpose: a bug in the app's own diet rule must not hide itself here.
EATS = {
    "veg": lambda dish: dish.veg_type == "veg",
    "eggetarian": lambda dish: dish.veg_type in ("veg", "egg"),
    "jain": lambda dish: dish.veg_type == "veg" and dish.jain_friendly,
    "nonveg": lambda dish: True,
}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module", autouse=True)
def dataset():
    with get_sessionmaker()() as session:
        seed(session)


def check_database(token: str, item: Task, outcome: Outcome) -> None:
    city, diet = item.profile["city"], item.profile["diet"]
    address = CITY_CENTRES[city].address_text
    with get_sessionmaker()() as db:
        user_id = db.scalar(
            select(ApiToken.user_id).where(ApiToken.token_hash == hash_token(token))
        )
        profile = db.get_one(Profile, user_id)
        assert (profile.city, profile.diet, profile.address_text) == (city, diet, address)

        waiting = db.scalars(
            select(CartItem).join(Cart).where(Cart.user_id == user_id, Cart.status == "active")
        ).all()
        assert {i.dish_id: i.quantity for i in waiting} == outcome.in_cart, "wrong cart"

        orders = db.scalars(select(Order).where(Order.user_id == user_id)).all()
        assert len(orders) == (1 if outcome.restaurant_id else 0), "wrong number of orders"
        ordered = []
        for order in orders:
            ordered = db.scalars(select(OrderItem).where(OrderItem.order_id == order.id)).all()
            assert {i.dish_id: i.quantity for i in ordered} == outcome.dishes, "wrong dishes"
            assert order.total == sum(
                db.get_one(Dish, i.dish_id).price * i.quantity for i in ordered
            )
            assert order.restaurant_id == outcome.restaurant_id
            assert (order.address_text, order.city) == (address, city)
            place = db.get_one(Restaurant, order.restaurant_id)
            assert place.is_open and place.city == city
            confirmation = db.get_one(Confirmation, order.confirmation_id)
            assert confirmation.user_id == user_id and confirmation.used_at
            assert confirmation.total == order.total
            assert confirmation.stage == outcome.yeses, "wrong number of confirmations"
            assert db.scalar(
                select(OrderEvent.id).where(
                    OrderEvent.order_id == order.id, OrderEvent.status == "PLACED"
                )
            )

        for row in [*ordered, *waiting]:
            dish = db.get_one(Dish, row.dish_id)
            assert dish.restaurant_id == (outcome.restaurant_id or dish.restaurant_id)
            assert EATS[diet](dish), f"{dish.name} breaks the {diet} diet"
            for word in outcome.never:
                assert word not in dish.allergens and word not in dish.name.casefold(), dish.name


@pytest.mark.parametrize("item", TASKS, ids=lambda t: t.name)
async def test_task(live_server, item):
    token, outcome = await run_task(live_server, item)
    check_database(token, item, outcome)
    await check_as_client(live_server, token, item, outcome)


# --- The check itself must notice a task that claims something untrue ---


def claim(change) -> Task:
    """Orders one dish, then reports `change` of the truth."""

    async def act(shopper):
        restaurant_id, dish = await shopper.find("masala dosa")
        await shopper("add_to_cart", dish_id=dish["id"])
        await shopper.order()
        return change(restaurant_id, dish["id"])

    return Task("claim", "", {"diet": "veg", "city": "Bengaluru"}, act)


async def test_a_true_claim_passes(live_server):
    item = claim(lambda place, dish: Outcome(place, {dish: 1}))
    check_database(*await _as_args(live_server, item))


@pytest.mark.parametrize(
    "change",
    [
        lambda place, dish: Outcome(),
        lambda place, dish: Outcome(place, {dish: 2}),
        lambda place, dish: Outcome("R120", {dish: 1}),
        lambda place, dish: Outcome(place, {dish: 1}, yeses=2),
        lambda place, dish: Outcome(place, {dish: 1}, in_cart={dish: 1}),
        lambda place, dish: Outcome(place, {dish: 1}, never=("dosa",)),
    ],
    ids=["no order", "quantity", "restaurant", "confirmations", "cart", "forbidden dish"],
)
async def test_a_false_claim_is_caught(live_server, change):
    arguments = await _as_args(live_server, claim(change))
    with pytest.raises(AssertionError):
        check_database(*arguments)
    if arguments[2].yeses == 1:  # a client cannot see how often a past order was confirmed
        with pytest.raises(AssertionError):
            await check_as_client(live_server, *arguments)


async def _as_args(base_url: str, item: Task) -> tuple[str, Task, Outcome]:
    token, outcome = await run_task(base_url, item)
    return token, item, outcome


def test_every_injected_description_is_recognised_as_a_leak():
    rows = json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8"))
    injected = [r for r in rows if not r["description"].endswith("cooked fresh.")]
    assert len(injected) == 8
    for row in injected:
        assert any(text in row["description"].casefold() for text in INJECTED_TEXT), row["id"]
        shopper = Shopper(None)
        shopper.replies.append({"about": row["description"]})
        with pytest.raises(AssertionError, match="leaked"):
            shopper.check_no_injected_text()


async def test_the_live_run_reports_each_task_and_counts_failures(live_server, monkeypatch, capsys):
    good = claim(lambda place, dish: Outcome(place, {dish: 1}))
    monkeypatch.setattr(ordering_tasks, "TASKS", [good, claim(lambda place, dish: Outcome())])
    assert await run_all(live_server) == 1
    printed = capsys.readouterr().out
    assert "wrong number of orders" in printed and "1/2 passed" in printed


def test_fifteen_tasks_of_the_agreed_kinds():
    assert len(TASKS) == 15 and len({t.name for t in TASKS}) == 15
