"""The host's bill and order for a group, with the rules of a normal order (SPEC section 3).

Confirmation ids, the second yes and the order itself are the same code as in orders.py.
"""

from collections import Counter

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.db import utcnow
from app.errors import AppError
from app.models import Dish, GroupMember, GroupOrder
from app.schemas_commerce import AddressOut, PlaceOut
from app.schemas_groups import GroupPreviewOut
from app.services import group_feed, orders
from app.services.common import restaurant_out
from app.services.groups import (
    GroupState,
    group_closed,
    host_group,
    load_state,
    members_out,
    own_rules,
    rules_for,
    warnings_for,
)
from app.services.guardrails import enforce_each


def _lines(state: GroupState) -> list[tuple[Dish, int]]:
    """The kitchen's view: every dish once, whoever wants it."""
    dishes, counts = {}, Counter()
    for member in state.members:
        for item, dish in state.lines[member.id]:
            dishes[dish.id] = dish
            counts[dish.id] += item.quantity
    return [(dishes[dish_id], counts[dish_id]) for dish_id in sorted(dishes)]


def _check(state: GroupState, host: GroupMember) -> int:
    """Every rule the order must pass, at the bill and again at the order. Returns the ETA."""
    if state.group.status != "open":
        raise group_closed(state.group)
    lines = _lines(state)
    if not lines:
        raise AppError("CART_EMPTY", "Nobody has added a dish yet.", "Add a dish first.", 409)
    enforce_each(
        state.restaurant,
        [
            (dish, rules_for(state, member, host))
            for member in state.members
            for _, dish in state.lines[member.id]
        ],
    )
    travel = orders.check_address(state.profile, state.restaurant)
    return max(dish.prep_minutes for dish, _ in lines) + travel


def _total(state: GroupState) -> int:
    return sum(dish.price * quantity for dish, quantity in _lines(state))


def _fingerprint(state: GroupState) -> str:
    """Of everything the host confirms. The version catches change-and-revert."""
    group, profile = state.group, state.profile
    return orders.fingerprint(
        {
            "group": [group.id, group.version],
            "items": [
                [member.id, dish.id, item.quantity, dish.price]
                for member in state.members
                for item, dish in state.lines[member.id]
            ],
            "address": [profile.address_text, profile.city, profile.lat, profile.lng],
            "rules": [
                [member.id, rules.diet, sorted(rules.allergens)]
                for member in state.members
                if state.lines[member.id]
                for rules in [own_rules(state, member)]
            ],
            "host_allergens": sorted(profile.allergens),
        }
    )


def preview(db: Session, user_id: str, group_id: str) -> GroupPreviewOut:
    group, host = host_group(db, user_id, group_id)
    state = load_state(db, group)
    eta_minutes, total = _check(state, host), _total(state)
    confirmation = orders.add_confirmation(
        db, state.profile, group.cart_id, _fingerprint(state), total, stage=1
    )
    db.commit()
    reason = orders.second_confirmation_reason(total, state.profile.default_budget)
    return GroupPreviewOut(
        confirmation_id=confirmation.id,
        expires_at=confirmation.expires_at,
        version=group.version,
        restaurant=restaurant_out(state.restaurant),
        members=[m for m in members_out(state, host) if m.items],
        total=total,
        charges_note=orders.CHARGES_NOTE,
        address=AddressOut(address_text=confirmation.address_text, city=confirmation.city),
        eta_minutes=eta_minutes,
        requires_second_confirmation=reason is not None,
        second_confirmation_reason=reason,
        warnings=warnings_for(state, host),
    )


def place(db: Session, user_id: str, group_id: str, confirmation_id: str) -> PlaceOut:
    """Order for everybody, or ask the host a second time. All of it or none of it."""
    group, host = host_group(db, user_id, group_id)
    with orders.order_transaction(db, user_id, confirmation_id):
        return _place(db, group, host, confirmation_id.strip())


def _place(db: Session, group: GroupOrder, host: GroupMember, confirmation_id: str) -> PlaceOut:
    confirmation = orders.usable_confirmation(db, group.host_id, confirmation_id)
    if confirmation.cart_id != group.cart_id:  # the normal cart's, or another group's
        raise orders.cart_changed()
    state = load_state(db, group, lock=True)
    _check(state, host)  # before the fingerprint, so an unsafe dish is reported as unsafe
    if _fingerprint(state) != confirmation.cart_hash:
        raise orders.cart_changed()

    now, total = utcnow(), _total(state)
    orders.use_up(db, confirmation, now)
    reason = orders.second_confirmation_reason(total, state.profile.default_budget)
    if reason and confirmation.stage == 1:
        second = orders.add_confirmation(
            db, state.profile, group.cart_id, confirmation.cart_hash, total, stage=2
        )
        db.commit()
        return orders.ask_again(second, reason)

    order, items = orders.add_order(db, confirmation, state.restaurant, _lines(state), now)
    # Fails if a friend changed something, or it was ordered or closed, since it was read above.
    ordered = db.execute(
        update(GroupOrder)
        .where(
            GroupOrder.id == group.id,
            GroupOrder.status == "open",
            GroupOrder.version == group.version,
        )
        .values(status="ordered", order_id=order.id)
        .execution_options(synchronize_session=False)
    )
    if ordered.rowcount != 1:
        raise orders.cart_changed()
    db.commit()
    group_feed.changed(group.id)
    return orders.placed(order, state.restaurant, items, now)
