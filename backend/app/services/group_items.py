"""The dishes of a group order: the menu, adding and removing (SPEC section 3)."""

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Dish, GroupItem, GroupMember, GroupOrder
from app.schemas_commerce import MenuOut, ReasonOut
from app.schemas_groups import GroupItemIn, GroupOut
from app.services.cart import MAX_QUANTITY, check_delivery_area
from app.services.common import (
    dish_out,
    get_dish,
    invalid,
    not_found,
    restaurant_out,
    travel_minutes,
)
from app.services.groups import (
    GroupState,
    changing,
    load_state,
    not_a_member,
    own_rules,
    rules_for,
    view,
    warnings_for,
)
from app.services.guardrails import check_dish, enforce_each


def menu(db: Session, group: GroupOrder, member: GroupMember) -> MenuOut:
    """Every dish, judged by all the rules that a dish of this member must pass."""
    state = load_state(db, group)
    everybody = rules_for(state, member, member)
    # The time to the host's door would tell a friend roughly where the host lives.
    travel = travel_minutes(state.profile, state.restaurant) if member.is_host else None
    dishes = []
    for dish in db.scalars(
        select(Dish).where(Dish.restaurant_id == group.restaurant_id).order_by(Dish.id)
    ):
        reasons = [r for rules in everybody for r in check_dish(rules, dish)]
        shown = dish_out(dish, own_rules(state, member), travel)
        shown.safe_for_you = not reasons
        shown.blocked_reasons = [ReasonOut(code=r.code, message=r.message) for r in reasons]
        dishes.append(shown)
    return MenuOut(
        restaurant=restaurant_out(state.restaurant),
        dishes=dishes,
        warnings=warnings_for(state, member),
    )


def put_item(db: Session, group: GroupOrder, member: GroupMember, body: GroupItemIn) -> GroupOut:
    if body.quantity == 0:
        if body.mode == "add":
            raise invalid("quantity must be at least 1.", 'Use mode "set" with 0 to remove a dish.')
        return remove_item(db, group, member, member.id, body.dish_id)
    dish = get_dish(db, body.dish_id)
    with changing(db, group.id, by_friend=not member.is_host) as group:
        # Read behind the group's lock: rules, prices and people are those of this moment.
        state = load_state(db, group)
        member = next((m for m in state.members if m.id == member.id), None)
        if member is None:  # removed a moment ago
            raise not_a_member()
        _check(state, member, dish)
        item = db.get(GroupItem, (member.id, dish.id), populate_existing=True)
        quantity = body.quantity + (item.quantity if item and body.mode == "add" else 0)
        others = db.scalar(
            select(func.coalesce(func.sum(GroupItem.quantity), 0)).where(
                GroupItem.group_id == group.id,
                GroupItem.dish_id == dish.id,
                GroupItem.member_id != member.id,
            )
        )
        if quantity + others > MAX_QUANTITY:
            raise invalid(
                f"That would make {quantity + others} of {dish.name} in this group; "
                f"the limit is {MAX_QUANTITY}.",
                "Use a smaller quantity.",
            )
        if item:
            item.quantity = quantity
        else:
            db.add(
                GroupItem(
                    group_id=group.id, member_id=member.id, dish_id=dish.id, quantity=quantity
                )
            )
    return view(db, group, member.id)


def _check(state: GroupState, member: GroupMember, dish: Dish) -> None:
    if dish.restaurant_id != state.restaurant.id:
        raise AppError(
            "RESTAURANT_CONFLICT",
            f"This group orders from {state.restaurant.name}.",
            "Choose a dish from its menu.",
            409,
        )
    enforce_each(state.restaurant, [(dish, rules_for(state, member, member))])
    if member.is_host:
        check_delivery_area(state.profile, state.restaurant)
    elif state.profile.city != state.restaurant.city:  # without telling where the host is now
        raise invalid(
            f"{state.restaurant.name} no longer delivers to the host's address.", "Ask the host."
        )


def remove_item(
    db: Session, group: GroupOrder, member: GroupMember, owner_id: str, dish_id: str
) -> GroupOut:
    """Always allowed while the group is open, even when the dish is now blocked.

    The caller decides whose dish it may be: a friend's own, or anybody's for the host.
    """
    dish = get_dish(db, dish_id)
    with changing(db, group.id, by_friend=not member.is_host):
        removed = db.execute(
            delete(GroupItem).where(
                GroupItem.group_id == group.id,
                GroupItem.member_id == owner_id,
                GroupItem.dish_id == dish.id,
            )
        )
        if removed.rowcount != 1:
            raise not_found("That dish", "View the group to see who has what.")
    return view(db, group, member.id)
