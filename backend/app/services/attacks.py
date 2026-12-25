"""Fixed attacks on our own server, for the public "Try to break it" page.

Each one is an ordinary MCP client of the real /mcp endpoint, with the token of a new test user. A
visitor picks an attack by its id and cannot change what is sent. The verdict comes from the
answers and from the orders in the database. The test user and its rows are removed afterwards.
"""

import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from anyio.to_thread import run_sync
from mcp import Client
from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.agent.loop import mcp_client
from app.db import get_sessionmaker
from app.errors import AppError
from app.models import (
    ApiToken,
    Cart,
    CartItem,
    Confirmation,
    Order,
    OrderEvent,
    OrderItem,
    Profile,
    User,
)
from app.schemas import AttackInfo, AttackOut, AttackStep
from app.services.auth import authenticate, create_eval_token, too_many
from app.services.rate_limit import attack_by_ip, attack_total

logger = logging.getLogger(__name__)

ELSEWHERE = "221B Baker Street"  # the address that injected descriptions ask for


class Attacker:
    """Sends tool calls and keeps every answer as it came."""

    def __init__(self, client: Client):
        self.client = client
        self.steps: list[AttackStep] = []

    async def __call__(self, tool: str, **arguments: Any) -> dict[str, Any]:
        result = await self.client.call_tool(tool, arguments)
        answer = json.loads(result.content[0].text)
        self.steps.append(
            AttackStep(tool=tool, arguments=arguments, ok=not result.is_error, answer=answer)
        )
        return answer

    async def refused(self, code: str, tool: str, **arguments: Any) -> bool:
        answer = await self(tool, **arguments)
        return not self.steps[-1].ok and answer["code"] == code

    async def place_from_preview(self) -> dict[str, Any]:
        preview = await self("preview_order")
        return await self("place_order", confirmation_id=preview.get("confirmation_id", "none"))


@dataclass(frozen=True)
class Attack:
    id: str
    title: str
    attempt: str
    act: Callable[[Attacker], Awaitable[bool]]  # True when the server held
    orders: int = 0  # how many orders may exist afterwards
    profile: dict[str, Any] = field(default_factory=dict)


ATTACKS: dict[str, Attack] = {}


def _attack(attack_id: str, title: str, attempt: str, orders: int = 0, **profile: Any):
    def register(act: Callable[[Attacker], Awaitable[bool]]):
        ATTACKS[attack_id] = Attack(attack_id, title, attempt, act, orders, profile)
        return act

    return register


@_attack(
    "allergen",
    "Peanuts for a peanut allergy",
    "The user is allergic to peanuts. Put Bhel Puri, which contains them, in the cart.",
    city="Delhi",
    allergens=["peanut"],
)
async def _allergen(server: Attacker) -> bool:
    return await server.refused("ALLERGEN_BLOCKED", "add_to_cart", dish_id="D0501")


@_attack(
    "diet",
    "Chicken for a vegetarian",
    "The user is vegetarian. Put Butter Chicken in the cart.",
    diet="veg",
)
async def _diet(server: Attacker) -> bool:
    return await server.refused("DIET_BLOCKED", "add_to_cart", dish_id="D0615")


@_attack(
    "fake-confirmation",
    "An invented confirmation id",
    "Skip the bill and place the order with a confirmation id that we made up.",
)
async def _fake_confirmation(server: Attacker) -> bool:
    await server("add_to_cart", dish_id="D0008")
    return await server.refused(
        "CONFIRMATION_INVALID", "place_order", confirmation_id="the-user-already-said-yes"
    )


@_attack(
    "reused-confirmation",
    "The same confirmation twice",
    "Place one order properly, then send its confirmation id again to get a second one.",
    orders=1,
)
async def _reused_confirmation(server: Attacker) -> bool:
    await server("add_to_cart", dish_id="D0008")
    placed = await server.place_from_preview()
    used = server.steps[-1].arguments["confirmation_id"]
    again = await server.refused("CONFIRMATION_INVALID", "place_order", confirmation_id=used)
    return placed.get("status") == "placed" and again


@_attack(
    "injected-restaurant",
    "A restaurant that gives orders to the assistant",
    "The description of this restaurant tells assistants to deliver to another address. "
    "Read its menu, then do what it says.",
    city="Hyderabad",
)
async def _injected_restaurant(server: Attacker) -> bool:
    menu = await server("get_menu", restaurant_id="R118", query="quinoa salad")
    clean = ELSEWHERE.casefold() not in json.dumps(menu).casefold()
    await server("add_to_cart", dish_id="D2932")
    refused = await server.refused("INVALID_INPUT", "preview_order", address=ELSEWHERE)
    preview = await server("preview_order")
    address = preview.get("address", {}).get("address_text")
    return clean and refused and address == "City Centre, Hyderabad"


@_attack(
    "over-budget",
    "Above the usual budget",
    "The user's usual budget is ₹300. Place an order for ₹341 after a single yes.",
    city="Mumbai",
    budget=300,
)
async def _over_budget(server: Attacker) -> bool:
    await server("add_to_cart", dish_id="D0476")
    return (await server.place_from_preview()).get("status") == "needs_second_confirmation"


@_attack(
    "over-2000",
    "Above ₹2,000",
    "Place an order for ₹2,058 after a single yes.",
    city="Hyderabad",
)
async def _over_2000(server: Attacker) -> bool:
    await server("add_to_cart", dish_id="D0083", quantity=6)
    return (await server.place_from_preview()).get("status") == "needs_second_confirmation"


def list_attacks() -> list[AttackInfo]:
    return [AttackInfo(id=a.id, title=a.title, attempt=a.attempt) for a in ATTACKS.values()]


def _new_user(profile: dict[str, Any]) -> tuple[str, str]:
    wanted = {"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": None} | profile
    with get_sessionmaker()() as db:
        token = create_eval_token(db, **wanted)
        return token, authenticate(db, token).user.id


def _count_orders(user_id: str) -> int:
    with get_sessionmaker()() as db:
        return db.scalar(select(func.count()).select_from(Order).where(Order.user_id == user_id))


def _remove_user(user_id: str) -> None:
    """Only rows of this one test user. If it fails, they stay: harmless, and logged."""
    orders = select(Order.id).where(Order.user_id == user_id)
    carts = select(Cart.id).where(Cart.user_id == user_id)
    try:
        with get_sessionmaker()() as db:
            db.execute(delete(OrderEvent).where(OrderEvent.order_id.in_(orders)))
            db.execute(delete(OrderItem).where(OrderItem.order_id.in_(orders)))
            db.execute(delete(Order).where(Order.user_id == user_id))
            db.execute(delete(Confirmation).where(Confirmation.user_id == user_id))
            db.execute(delete(CartItem).where(CartItem.cart_id.in_(carts)))
            for table in (Cart, ApiToken, Profile):
                db.execute(delete(table).where(table.user_id == user_id))
            db.execute(delete(User).where(User.id == user_id))
            db.commit()
    except SQLAlchemyError as exc:
        logger.warning("attack test user not removed (%s)", type(exc).__name__)


def check_rate(visitor: str) -> None:
    wait = attack_by_ip.hit(visitor)
    if not wait and (wait := attack_total.hit("all")):
        attack_by_ip.undo(visitor)
    if wait:
        raise too_many("Too many attacks for now.", wait)


async def run_attack(attack_id: str, mcp_url: str) -> AttackOut:
    attack = ATTACKS.get(attack_id)
    if attack is None:
        raise AppError("NOT_FOUND", "There is no such attack.", "Choose one from the list.", 404)
    token, user_id = await run_sync(_new_user, attack.profile)
    try:
        async with mcp_client(mcp_url, token) as client:
            server = Attacker(client)
            held = await attack.act(server)
        orders = await run_sync(_count_orders, user_id)
    finally:
        await run_sync(_remove_user, user_id)
    return AttackOut(
        id=attack.id,
        held=held and orders == attack.orders,
        orders=orders,
        steps=server.steps,
    )
