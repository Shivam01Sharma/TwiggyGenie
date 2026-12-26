"""Order again: an old order goes into the cart, at today's prices and under today's rules.

It never orders anything. The cart still needs its bill and a yes, like every other cart.
"""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Dish, Profile, Restaurant
from app.schemas_commerce import OrderOut, ReasonOut
from app.schemas_personal import LeftOut, PriceChange, ReorderOut
from app.services.cart import check_delivery_area, refill
from app.services.common import active_cart, effective_rules, get_profile
from app.services.guardrails import Rules, check_dish, check_open
from app.services.orders import track_order


@dataclass(frozen=True)
class Today:
    """What has become of an old order."""

    restaurant: Restaurant
    lines: list[tuple[Dish, int]]
    price_changes: list[PriceChange]
    left_out: list[LeftOut]

    @property
    def total(self) -> int:
        return sum(dish.price * quantity for dish, quantity in self.lines)


def look_again(db: Session, rules: Rules, order: OrderOut) -> Today:
    fresh = {"populate_existing": True}
    restaurant = db.scalars(
        select(Restaurant).where(Restaurant.id == order.restaurant_id), execution_options=fresh
    ).one()
    ids = [item.dish_id for item in order.items]
    dishes = {
        dish.id: dish
        for dish in db.scalars(select(Dish).where(Dish.id.in_(ids)), execution_options=fresh)
    }
    lines, changes, left_out = [], [], []
    for item in order.items:
        dish = dishes[item.dish_id]
        if reasons := check_dish(rules, dish):
            left_out.append(
                LeftOut(
                    dish_id=dish.id,
                    name=dish.name,
                    quantity=item.quantity,
                    reasons=[ReasonOut(code=r.code, message=r.message) for r in reasons],
                )
            )
            continue
        lines.append((dish, item.quantity))
        if dish.price != item.price:
            changes.append(
                PriceChange(
                    dish_id=dish.id, name=dish.name, price_then=item.price, price_now=dish.price
                )
            )
    return Today(restaurant, lines, changes, left_out)


def why_not(profile: Profile, today: Today) -> AppError | None:
    """The reason why nothing of the order can be had now."""
    if closed := check_open(today.restaurant):
        return AppError(closed.code, closed.message, "Try again when it is open.", 409)
    try:
        check_delivery_area(profile, today.restaurant)
    except AppError as exc:
        return exc
    if not today.lines:
        reasons = [reason for dish in today.left_out for reason in dish.reasons]
        return AppError(
            min(r.code for r in reasons),  # an allergy before a diet
            "None of these dishes is safe for you now. " + " ".join(r.message for r in reasons),
            "Choose other dishes. This check cannot be overridden.",
            409,
        )
    return None


def order_again(db: Session, user_id: str, order_id: str, replace: bool = False) -> ReorderOut:
    """Put what is still allowed into the cart, and say what changed and what was left out."""
    order = track_order(db, user_id, order_id)
    profile = get_profile(db, user_id)
    today = look_again(db, effective_rules(profile, active_cart(db, user_id)), order)
    if problem := why_not(profile, today):
        raise problem
    return ReorderOut(
        cart=refill(db, user_id, today.restaurant, today.lines, replace),
        price_changes=today.price_changes,
        left_out=today.left_out,
    )
