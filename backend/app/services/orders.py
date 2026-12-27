"""Preview, place, track and cancel orders (SPEC section 3)."""

import hashlib
import json
import math
import secrets
import threading
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import utcnow
from app.errors import AppError
from app.models import (
    Cart,
    Confirmation,
    Dish,
    Order,
    OrderEvent,
    OrderItem,
    Profile,
    Restaurant,
    User,
)
from app.schemas_commerce import (
    AddressOut,
    OrderEventOut,
    OrderItemOut,
    OrderOut,
    PlaceOut,
    PreviewOut,
)
from app.services.cart import (
    CartState,
    check_delivery_area,
    items_out,
    load_state,
    state_warnings,
)
from app.services.common import invalid, is_id, not_found, restaurant_out, travel_minutes
from app.services.guardrails import enforce

CONFIRMATION_TTL = timedelta(minutes=10)
_LOST_A_RACE = ("CART_CHANGED", "CONFIRMATION_INVALID")
SECOND_CONFIRMATION_ABOVE = 2000
CHARGES_NOTE = "The total is item prices only. No delivery fee or tax is charged."
STAGES = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")
CANCELLABLE = ("PLACED", "ACCEPTED")
FINAL = ("DELIVERED", "CANCELLED")

# Wakes the ticker, which otherwise sleeps while there are no active orders.
order_placed = threading.Event()


# --- Preview and place ---


def check_address(profile: Profile, restaurant: Restaurant) -> int:
    """The restaurant must deliver to the address in the profile. Returns the travel minutes."""
    check_delivery_area(profile, restaurant)
    travel = travel_minutes(profile, restaurant)
    if not profile.address_text or travel is None:
        raise invalid(
            "Your profile has no delivery address.", "Add an address in the profile first."
        )
    return travel


def _check(state: CartState) -> None:
    """Every rule an order must pass. Runs at preview and again at place."""
    if not state.lines:
        raise AppError("CART_EMPTY", "Your cart is empty.", "Add a dish first.", 409)
    enforce(state.restaurant, [dish for _, dish in state.lines], state.rules, in_cart=True)
    check_address(state.profile, state.restaurant)
    if state.over_max_total:
        raise AppError(
            "OVER_MAX_TOTAL",
            f"The total ₹{state.total} is above your limit of ₹{state.cart.max_total}.",
            "Remove something, or ask the user for a new limit.",
            409,
        )


def _cart_hash(state: CartState) -> str:
    """Fingerprint of everything the user confirms. The version catches change-and-revert."""
    profile, cart = state.profile, state.cart
    content = {
        "cart": [cart.id, cart.version, cart.restaurant_id, cart.max_total],
        "items": [[dish.id, item.quantity, dish.price] for item, dish in state.lines],
        "address": [profile.address_text, profile.city, profile.lat, profile.lng],
        "rules": [state.rules.diet, sorted(state.rules.allergens)],
    }
    return fingerprint(content)


def fingerprint(content: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def add_confirmation(
    db: Session, profile: Profile, cart_id: str, cart_hash: str, total: int, stage: int
) -> Confirmation:
    confirmation = Confirmation(
        id=secrets.token_urlsafe(24),
        user_id=profile.user_id,
        cart_id=cart_id,
        cart_hash=cart_hash,
        total=total,
        address_text=profile.address_text,
        city=profile.city,
        lat=profile.lat,
        lng=profile.lng,
        stage=stage,
        expires_at=utcnow() + CONFIRMATION_TTL,
    )
    db.add(confirmation)
    return confirmation


def second_confirmation_reason(total: int, budget: int | None) -> str | None:
    """Why this order needs a second yes, or None. Two reasons still mean one extra question."""
    limits = []
    if total > SECOND_CONFIRMATION_ABOVE:
        limits.append(f"₹{SECOND_CONFIRMATION_ABOVE}")
    if budget is not None and total > budget:
        limits.append(f"your usual budget of ₹{budget}")
    return f"The total ₹{total} is above {' and '.join(limits)}." if limits else None


def preview_order(db: Session, user_id: str) -> PreviewOut:
    state = load_state(db, user_id)
    _check(state)
    confirmation = add_confirmation(
        db, state.profile, state.cart.id, _cart_hash(state), state.total, stage=1
    )
    db.commit()
    reason = second_confirmation_reason(state.total, state.profile.default_budget)
    return PreviewOut(
        confirmation_id=confirmation.id,
        expires_at=confirmation.expires_at,
        restaurant=restaurant_out(state.restaurant),
        items=items_out(state),
        total=state.total,
        charges_note=CHARGES_NOTE,
        address=AddressOut(address_text=confirmation.address_text, city=confirmation.city),
        eta_minutes=state.eta_minutes,
        requires_second_confirmation=reason is not None,
        second_confirmation_reason=reason,
        warnings=state_warnings(state),
    )


def _invalid_confirmation(message: str) -> AppError:
    return AppError(
        "CONFIRMATION_INVALID", message, "Preview the order again and ask the user to confirm.", 409
    )


def cart_changed() -> AppError:
    return AppError(
        "CART_CHANGED",
        "The cart, prices, address or restrictions changed after the preview.",
        "Preview the order again and ask the user to confirm.",
        409,
    )


def _already_used(db: Session, confirmation: Confirmation) -> AppError:
    """Names the order it led to, directly or through the second confirmation of the same cart."""
    order_id = db.scalar(
        select(Order.id)
        .join(Confirmation, Confirmation.id == Order.confirmation_id)
        .where(
            Confirmation.cart_id == confirmation.cart_id,
            Confirmation.user_id == confirmation.user_id,
        )
    )
    if order_id is None:
        return _invalid_confirmation(
            "This confirmation id was already used to ask for a second confirmation. "
            "Nothing was ordered with it."
        )
    return AppError(
        "CONFIRMATION_INVALID",
        f"This confirmation id was already used for order {order_id}. No second order was made.",
        "The order exists: use track_order with this order_id. Do not order again.",
        409,
        details={"order_id": order_id},
    )


def usable_confirmation(db: Session, user_id: str, confirmation_id: str) -> Confirmation:
    confirmation = None
    if is_id(confirmation_id):
        confirmation = db.scalar(
            select(Confirmation)
            .where(Confirmation.id == confirmation_id, Confirmation.user_id == user_id)
            .execution_options(populate_existing=True)
        )
    if confirmation is None:
        raise _invalid_confirmation("This confirmation id is not valid.")
    if confirmation.used_at is not None:
        raise _already_used(db, confirmation)
    if confirmation.expires_at <= utcnow():
        raise AppError(
            "CONFIRMATION_EXPIRED",
            "This confirmation has expired.",
            "Preview the order again and ask the user to confirm.",
            409,
        )
    return confirmation


def place_order(db: Session, user_id: str, confirmation_id: str) -> PlaceOut:
    """Create the order, or ask for a second confirmation above ₹2,000 or the usual budget.

    The id is consumed and the order created in one transaction: all of it or none of it.
    """
    with order_transaction(db, user_id, confirmation_id):
        return _place(db, user_id, confirmation_id.strip())


def _needs_account(db: Session, user_id: str) -> None:
    """Every order passes here: by hand, in the chat, over MCP and for a group."""
    if db.get_one(User, user_id).is_guest:
        raise AppError(
            "LOGIN_REQUIRED",
            "Nothing was ordered. A guest can fill a cart, but ordering needs an account.",
            "Ask the user to log in or create an account in the web app. The cart is kept.",
            403,
        )


@contextmanager
def order_transaction(db: Session, user_id: str, confirmation_id: str) -> Iterator[None]:
    """Nothing stays half done. Whoever loses a race with the same id learns about the order."""
    _needs_account(db, user_id)
    try:
        yield
    except (IntegrityError, AppError) as exc:  # orders.confirmation_id is UNIQUE, as a last line
        db.rollback()
        lost = isinstance(exc, IntegrityError) or exc.code in _LOST_A_RACE
        if lost and "order_id" not in getattr(exc, "details", {}):
            usable_confirmation(db, user_id, confirmation_id.strip())  # raises if it is used now
        if isinstance(exc, IntegrityError):
            raise _invalid_confirmation("This confirmation id was already used.") from None
        raise


def _place(db: Session, user_id: str, confirmation_id: str) -> PlaceOut:
    confirmation = usable_confirmation(db, user_id, confirmation_id)
    state = load_state(db, user_id, lock=True)
    if state.cart is None or state.cart.id != confirmation.cart_id or not state.lines:
        raise cart_changed()
    _check(state)  # before the hash, so an unsafe dish is reported as unsafe
    if _cart_hash(state) != confirmation.cart_hash:
        raise cart_changed()

    now = utcnow()
    use_up(db, confirmation, now)
    reason = second_confirmation_reason(state.total, state.profile.default_budget)
    if reason and confirmation.stage == 1:
        second = add_confirmation(
            db, state.profile, state.cart.id, confirmation.cart_hash, state.total, stage=2
        )
        db.commit()
        return ask_again(second, reason)

    # Fails if the cart was changed, or ordered with another id, since it was read above.
    closed = db.execute(
        update(Cart)
        .where(
            Cart.id == state.cart.id,
            Cart.status == "active",
            Cart.version == state.cart.version,
        )
        .values(status="ordered")
        .execution_options(synchronize_session=False)
    )
    if closed.rowcount != 1:
        raise cart_changed()
    order, items = add_order(
        db, confirmation, state.restaurant, [(dish, i.quantity) for i, dish in state.lines], now
    )
    db.commit()
    return placed(order, state.restaurant, items, now)


def use_up(db: Session, confirmation: Confirmation, now: datetime) -> None:
    """Atomic, so that of two requests with one id only one goes on."""
    consumed = db.execute(
        update(Confirmation)
        .where(
            Confirmation.id == confirmation.id,
            Confirmation.user_id == confirmation.user_id,
            Confirmation.used_at.is_(None),
            Confirmation.expires_at > now,
        )
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    )
    if consumed.rowcount != 1:
        raise _invalid_confirmation("This confirmation id was already used.")


def ask_again(second: Confirmation, reason: str) -> PlaceOut:
    return PlaceOut(
        status="needs_second_confirmation",
        message=f"NOT ordered yet. {reason} Ask the user to confirm again, then place the "
        "order with this new confirmation_id.",
        second_confirmation_reason=reason,
        confirmation_id=second.id,
        expires_at=second.expires_at,
        total=second.total,
    )


def add_order(
    db: Session,
    confirmation: Confirmation,
    restaurant: Restaurant,
    lines: list[tuple[Dish, int]],
    now: datetime,
) -> tuple[Order, list[OrderItem]]:
    """The caller has checked everything, and commits."""
    order = Order(
        user_id=confirmation.user_id,
        restaurant_id=restaurant.id,
        confirmation_id=confirmation.id,
        status="PLACED",
        total=sum(dish.price * quantity for dish, quantity in lines),
        address_text=confirmation.address_text,
        city=confirmation.city,
        lat=confirmation.lat,
        lng=confirmation.lng,
        placed_at=now,
    )
    db.add(order)
    db.flush()
    items = [
        OrderItem(
            order_id=order.id,
            dish_id=dish.id,
            name=dish.name,
            price=dish.price,
            quantity=quantity,
        )
        for dish, quantity in lines
    ]
    db.add_all([*items, OrderEvent(order_id=order.id, status="PLACED", at=now)])
    return order, items


def simulated_note() -> str:
    """The simulator is much faster than the ETA on the bill, which would look like a mistake."""
    minutes = math.ceil(get_settings().order_schedule_seconds[-1] / 60)
    return (
        f"Delivery is simulated and takes about {minutes} min from now, not the ETA of the preview."
    )


def placed(order: Order, restaurant: Restaurant, items: list[OrderItem], now: datetime) -> PlaceOut:
    """Call after the commit: it wakes the ticker."""
    order_placed.set()
    return PlaceOut(
        status="placed",
        message=f"Order placed. {simulated_note()}",
        order=_order_out(order, restaurant.name, items, now),
        total=order.total,
    )


# --- Lifecycle: status is always derived from placed_at, so it survives restarts ---


def _schedule(order: Order) -> list[tuple[str, datetime]]:
    offsets = get_settings().order_schedule_seconds
    return [
        (stage, order.placed_at + timedelta(seconds=seconds))
        for stage, seconds in zip(STAGES, offsets, strict=True)
    ]


def _timeline(order: Order, now: datetime) -> list[tuple[str, datetime]]:
    until = order.cancelled_at or now
    # PLACED is always there, even if this server's clock is behind the one that placed it.
    reached = [(s, at) for s, at in _schedule(order) if at <= until or s == "PLACED"]
    return [*reached, ("CANCELLED", order.cancelled_at)] if order.cancelled_at else reached


def _order_out(
    order: Order, restaurant_name: str, items: list[OrderItem], now: datetime
) -> OrderOut:
    timeline = _timeline(order, now)
    status = timeline[-1][0]
    delivery_at = None if status == "CANCELLED" else _schedule(order)[-1][1]
    eta = None
    if status not in FINAL:
        eta = math.ceil((delivery_at - now).total_seconds() / 60)
    return OrderOut(
        id=order.id,
        status=status,
        restaurant_id=order.restaurant_id,
        restaurant_name=restaurant_name,
        items=[
            OrderItemOut(
                dish_id=i.dish_id,
                name=i.name,
                price=i.price,
                quantity=i.quantity,
                line_total=i.price * i.quantity,
            )
            for i in items
        ],
        total=order.total,
        address=AddressOut(address_text=order.address_text, city=order.city),
        placed_at=order.placed_at,
        cancelled_at=order.cancelled_at,
        timeline=[OrderEventOut(status=s, at=at) for s, at in timeline],
        estimated_delivery_at=delivery_at,
        eta_minutes=eta,
        can_cancel=status in CANCELLABLE,
    )


def list_orders(
    db: Session, user_id: str, *, order_id: str | None = None, limit: int = 20
) -> list[OrderOut]:
    """The user's orders, newest first."""
    query = (
        select(Order, Restaurant.name)
        .join(Restaurant, Restaurant.id == Order.restaurant_id)
        .where(Order.user_id == user_id)
        .order_by(Order.placed_at.desc(), Order.id)
        .limit(limit)
        .execution_options(populate_existing=True)
    )
    if order_id is not None:
        query = query.where(Order.id == order_id)
    rows = db.execute(query).all()
    items: dict[str, list[OrderItem]] = defaultdict(list)
    ids = [order.id for order, _ in rows]
    for item in db.scalars(
        select(OrderItem).where(OrderItem.order_id.in_(ids)).order_by(OrderItem.dish_id)
    ):
        items[item.order_id].append(item)
    now = utcnow()
    return [_order_out(order, name, items[order.id], now) for order, name in rows]


def track_order(db: Session, user_id: str, order_id: str | None = None) -> OrderOut:
    """One order, or the latest when no id is given."""
    if order_id is not None:
        order_id = order_id.strip().lower()
    if order_id is None or is_id(order_id):
        if orders := list_orders(db, user_id, order_id=order_id, limit=1):
            return orders[0]
    if order_id is None:
        raise AppError(
            "NOT_FOUND", "This user has no orders yet.", "Nothing was ordered, so say so.", 404
        )
    raise not_found("Order", "Check the id. track_order without an id finds the latest order.")


def _save_events(db: Session, order: Order, now: datetime) -> None:
    """Add missing events. The caller must hold the order's row lock."""
    saved = set(db.scalars(select(OrderEvent.status).where(OrderEvent.order_id == order.id)))
    db.add_all(
        OrderEvent(order_id=order.id, status=status, at=at)
        for status, at in _timeline(order, now)
        if status not in saved
    )


def cancel_order(db: Session, user_id: str, order_id: str) -> OrderOut:
    current = track_order(db, user_id, order_id)
    now = utcnow()
    order = db.get_one(Order, current.id)
    if _timeline(order, now)[-1][0] in CANCELLABLE:
        cancelled = db.execute(
            update(Order)
            .where(
                Order.id == order.id,
                Order.user_id == user_id,
                Order.cancelled_at.is_(None),
                Order.status.in_(CANCELLABLE),
            )
            .values(status="CANCELLED", cancelled_at=now)
            .execution_options(synchronize_session=False)
        )
        if cancelled.rowcount == 1:
            db.refresh(order)
            _save_events(db, order, now)
            db.commit()
            return track_order(db, user_id, order.id)
    db.rollback()
    current = track_order(db, user_id, current.id)
    raise AppError(
        "NOT_CANCELLABLE",
        f"This order is {current.status} and can no longer be cancelled.",
        "Orders can be cancelled only while PLACED or ACCEPTED.",
        409,
    )


def advance_orders(db: Session) -> int:
    """Persist newly reached statuses. Returns how many orders are still in progress."""
    now = utcnow()
    active = 0
    for order in db.scalars(select(Order).where(Order.status.not_in(FINAL))).all():
        status = _timeline(order, now)[-1][0]
        active += status not in FINAL
        if status == order.status:
            continue
        # Conditional, so a parallel cancel or a second ticker cannot be overwritten.
        moved = db.execute(
            update(Order)
            .where(Order.id == order.id, Order.status == order.status)
            .values(status=status)
            .execution_options(synchronize_session=False)
        )
        if moved.rowcount == 1:
            _save_events(db, order, now)
        db.commit()
    return active
