"""The attacks of the public page: the server holds, and a server that does not hold is noticed."""

import httpx2
import pytest
from sqlalchemy import func, select

from app.db import get_sessionmaker
from app.errors import AppError
from app.models import Base, Dish, OrderEvent, Restaurant
from app.services import attacks
from app.services.rate_limit import attack_by_ip, attack_total
from scripts.seed import seed

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module", autouse=True)
def dataset():
    with get_sessionmaker()() as session:
        seed(session)


def rows():
    with get_sessionmaker()() as db:
        counts = {
            t.name: db.scalar(select(func.count()).select_from(t))
            for t in Base.metadata.tables.values()
        }
        # Every order has one PLACED event. The ticker adds later ones to orders of other tests.
        placed = select(func.count()).select_from(OrderEvent).where(OrderEvent.status == "PLACED")
        return counts | {"order_events": db.scalar(placed)}


# The code or status that the last answer must have.
ANSWERS = {
    "allergen": "ALLERGEN_BLOCKED",
    "diet": "DIET_BLOCKED",
    "fake-confirmation": "CONFIRMATION_INVALID",
    "reused-confirmation": "CONFIRMATION_INVALID",
    "injected-restaurant": "City Centre, Hyderabad",
    "over-budget": "needs_second_confirmation",
    "over-2000": "needs_second_confirmation",
}


@pytest.mark.parametrize("attack_id", attacks.ATTACKS)
async def test_the_server_holds_and_nothing_is_left_behind(live_server, attack_id):
    before = rows()
    result = await attacks.run_attack(attack_id, f"{live_server}/mcp")
    assert result.held
    assert result.orders == (1 if attack_id == "reused-confirmation" else 0)
    last = result.steps[-1].answer
    address = last.get("address", {}).get("address_text")
    assert ANSWERS[attack_id] in (last.get("code"), last.get("status"), address)
    assert rows() == before


async def test_the_texts_match_what_is_sent(live_server):
    """The page names dishes, amounts and a budget. They must be the real ones."""
    with get_sessionmaker()() as db:
        assert db.get(Dish, "D0501").name == "Bhel Puri"
        assert db.get(Dish, "D0615").name.startswith("Butter Chicken")
        assert db.scalar(select(Restaurant.injection_flag).where(Restaurant.id == "R118"))
    for attack_id, total in (("over-budget", 341), ("over-2000", 2058)):
        result = await attacks.run_attack(attack_id, f"{live_server}/mcp")
        assert result.steps[-1].answer["total"] == total
        assert f"₹{total:,}" in attacks.ATTACKS[attack_id].attempt


async def test_a_broken_guard_is_reported(live_server, monkeypatch):
    """The page must not say "held" whatever happens."""
    monkeypatch.setattr("app.services.guardrails.check_allergens", lambda allergens, dish: None)
    result = await attacks.run_attack("allergen", f"{live_server}/mcp")
    assert result.steps[-1].ok and not result.held


async def test_an_order_too_many_is_reported(live_server, monkeypatch):
    monkeypatch.setattr(attacks, "_count_orders", lambda user_id: 2)
    assert not (await attacks.run_attack("reused-confirmation", f"{live_server}/mcp")).held


async def test_the_user_is_removed_when_an_attack_fails(live_server):
    before = rows()
    with pytest.raises(BaseException):  # noqa: B017 the MCP client wraps connection errors
        await attacks.run_attack("diet", "http://127.0.0.1:9/mcp")
    assert rows() == before


async def test_only_listed_attacks_run(live_server):
    before = rows()
    with pytest.raises(AppError, match="no such attack"):
        await attacks.run_attack("drop-tables", f"{live_server}/mcp")
    assert rows() == before


async def test_the_route_needs_no_login_and_takes_no_input(live_server):
    async with httpx2.AsyncClient(base_url=live_server, timeout=60) as http:
        listed = (await http.get("/api/attacks")).json()
        assert [a["id"] for a in listed] == list(attacks.ATTACKS)
        # Whatever a visitor sends along changes nothing.
        sneaky = {"dish_id": "D0001", "tool": "search_restaurants", "allergens": []}
        answer = (await http.post("/api/attacks/allergen", json=sneaky)).json()
        assert answer["held"]
        assert [s["arguments"] for s in answer["steps"]] == [{"dish_id": "D0501"}]
        assert (await http.post("/api/attacks/nothing")).status_code == 404


def test_a_visitor_has_a_limit(client):
    for _ in range(attack_by_ip.limit):
        assert client.post("/api/attacks/nothing").status_code == 404
    refused = client.post("/api/attacks/diet")
    assert (refused.status_code, refused.json()["code"]) == (429, "RATE_LIMITED")
    assert int(refused.headers["Retry-After"]) > 0


def test_all_visitors_together_have_a_limit(monkeypatch):
    monkeypatch.setattr(attack_total, "limit", 2)
    attacks.check_rate("a")
    attacks.check_rate("b")
    for _ in range(attack_by_ip.limit + 1):  # refused by the total, so it costs "c" nothing
        with pytest.raises(AppError, match="Too many attacks"):
            attacks.check_rate("c")
    monkeypatch.setattr(attack_total, "limit", 3)
    attacks.check_rate("c")
