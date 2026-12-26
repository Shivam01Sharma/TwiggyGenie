"""Group orders: the host, the link and the people (SPEC section 3).

Dishes are in group_items.py, ordering is in group_checkout.py.
"""

import secrets
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import utcnow
from app.errors import AppError
from app.models import (
    Cart,
    Dish,
    GroupItem,
    GroupMember,
    GroupOrder,
    OrderItem,
    Profile,
    Restaurant,
)
from app.schemas_commerce import ReasonOut, WarningOut
from app.schemas_groups import (
    FriendJoined,
    FriendRulesIn,
    GroupCreated,
    GroupIn,
    GroupItemOut,
    GroupOut,
    GroupSummary,
    JoinIn,
    LinkIn,
    LinkOut,
    LinkStatus,
    MemberOut,
    RulesOut,
)
from app.services import group_feed
from app.services.auth import hash_token
from app.services.cart import check_delivery_area
from app.services.common import (
    get_profile,
    get_restaurant,
    invalid,
    is_id,
    not_found,
    restaurant_out,
    rule_warnings,
    unverified_warnings,
)
from app.services.guardrails import Rules, check_dish, check_open, dish_allergens, enforce_each
from app.services.orders import track_order

LIST_LIMIT = 20
MAX_FRIENDS = 20
HOST_NAME = "Host"


@dataclass(frozen=True)
class GroupState:
    """A group with everything needed to judge it, read fresh from the database."""

    group: GroupOrder
    profile: Profile  # the host's
    restaurant: Restaurant
    members: list[GroupMember]  # the host first
    lines: dict[str, list[tuple[GroupItem, Dish]]]  # by member id
    ordered: dict[str, OrderItem]  # by dish id: names and prices as they were ordered

    @property
    def host(self) -> GroupMember:
        return self.members[0]


def load_state(db: Session, group: GroupOrder, *, lock: bool = False) -> GroupState:
    """`lock` keeps the profile, restaurant and dishes unchanged until the transaction ends."""
    fresh = {"populate_existing": True}
    query = (
        select(GroupItem, Dish)
        .join(Dish, Dish.id == GroupItem.dish_id)
        .where(GroupItem.group_id == group.id)
        .order_by(GroupItem.dish_id)
        .execution_options(**fresh)
    )
    restaurant = select(Restaurant).where(Restaurant.id == group.restaurant_id)
    if lock:
        query = query.with_for_update(read=True, of=Dish)
        restaurant = restaurant.with_for_update(read=True)
    lines = defaultdict(list)
    for item, dish in db.execute(query):
        lines[item.member_id].append((item, dish))
    ordered = select(OrderItem).where(OrderItem.order_id == group.order_id)
    return GroupState(
        group=group,
        profile=get_profile(db, group.host_id, lock=lock),
        restaurant=db.scalars(restaurant.execution_options(**fresh)).one(),
        members=list(
            db.scalars(
                select(GroupMember)
                .where(GroupMember.group_id == group.id)
                .order_by(GroupMember.is_host.desc(), GroupMember.joined_at, GroupMember.id)
                .execution_options(**fresh)
            )
        ),
        lines=lines,
        ordered={i.dish_id: i for i in db.scalars(ordered)} if group.order_id else {},
    )


def view(db: Session, group: GroupOrder, viewer_id: str) -> GroupOut:
    """The group as one member may see it."""
    state = load_state(db, group)
    viewer = next((m for m in state.members if m.id == viewer_id), None)
    if viewer is None:
        raise not_a_member()
    members = members_out(state, viewer)
    return GroupOut(
        id=group.id,
        status=group.status,
        version=group.version,
        restaurant=restaurant_out(state.restaurant),
        link_status=link_status(group),
        link_expires_at=group.link_expires_at,
        members=members,
        total=sum(m.share for m in members),
        order_id=group.order_id if viewer.is_host else None,
        order_status=(
            track_order(db, group.host_id, group.order_id).status if group.order_id else None
        ),
        your_rules=(
            None if viewer.is_host else RulesOut(diet=viewer.diet, allergens=viewer.allergens)
        ),
        warnings=warnings_for(state, viewer),
    )


def own_rules(state: GroupState, member: GroupMember, who: str | None = None) -> Rules:
    if member.is_host:
        return Rules(state.profile.diet, tuple(state.profile.allergens), who)
    return Rules(member.diet, tuple(member.allergens), who)


def rules_for(state: GroupState, member: GroupMember, viewer: GroupMember) -> list[Rules]:
    """What a dish of this member must pass: their own rules, and the host's allergies.

    The host's diet is only about the host's own dishes. Messages are worded for the viewer.
    """
    who = None if member.id == viewer.id else member.name
    rules = [own_rules(state, member, who)]
    if not member.is_host:
        host = None if viewer.is_host else state.host.name
        rules.append(Rules(None, tuple(state.profile.allergens), host))
    return rules


def members_out(state: GroupState, viewer: GroupMember) -> list[MemberOut]:
    """Everybody with their dishes and share. There are no fees to split."""
    result = []
    for m in state.members:
        items = [_item_out(state, m, viewer, item, dish) for item, dish in state.lines[m.id]]
        result.append(
            MemberOut(
                id=m.id,
                name=m.name,
                is_host=m.is_host,
                is_you=m.id == viewer.id,
                items=items,
                share=sum(i.line_total for i in items),
            )
        )
    return result


def _item_out(
    state: GroupState, member: GroupMember, viewer: GroupMember, item: GroupItem, dish: Dish
) -> GroupItemOut:
    sold = state.ordered.get(dish.id, dish)  # an order keeps its names and prices
    # Nothing is blocked any more once it is ordered.
    everybody = [] if state.ordered else rules_for(state, member, viewer)
    reasons = [r for rules in everybody for r in check_dish(rules, dish)]
    # Why somebody else's dish is blocked is about their health, so other friends are not told.
    told = viewer.is_host or viewer.id == member.id
    return GroupItemOut(
        dish_id=dish.id,
        name=sold.name,
        price=sold.price,
        quantity=item.quantity,
        line_total=sold.price * item.quantity,
        veg_type=dish.veg_type,
        spice_level=dish.spice_level,
        allergens=dish_allergens(dish),
        blocked=bool(reasons),
        blocked_reasons=[ReasonOut(code=r.code, message=r.message) for r in reasons if told],
    )


def warnings_for(state: GroupState, viewer: GroupMember) -> list[WarningOut]:
    if state.group.status != "open":
        return []
    warnings = rule_warnings(own_rules(state, viewer))
    if viewer.is_host:  # who orders must know what could not be checked for the others
        for friend in state.members[1:]:
            warnings += unverified_warnings(own_rules(state, friend, friend.name))
    if closed := check_open(state.restaurant):
        warnings.append(WarningOut(code=closed.code, message=closed.message))
    return warnings


# --- Is the group open? ---


def link_status(group: GroupOrder) -> LinkStatus:
    if group.link_revoked_at is not None:
        return "revoked"
    return "expired" if group.link_expires_at <= utcnow() else "open"


def group_closed(group: GroupOrder) -> AppError:
    done = "was already ordered" if group.status == "ordered" else "was closed by the host"
    return AppError("GROUP_CLOSED", f"This group order {done}.", "A new one needs a new link.", 409)


def _find(db: Session, *where: ColumnElement[bool]) -> GroupOrder | None:
    query = select(GroupOrder).where(*where)
    return db.scalar(query.execution_options(populate_existing=True))


def check_link(group: GroupOrder) -> None:
    """Friends need an open group and an open link."""
    if group.status != "open":
        raise group_closed(group)
    status = link_status(group)
    if status == "revoked":
        raise AppError(
            "LINK_REVOKED", "The host has closed this link.", "Ask the host for a new one.", 410
        )
    if status == "expired":
        raise AppError("LINK_EXPIRED", "This link has expired.", "Ask the host for a new one.", 410)


@contextmanager
def changing(
    db: Session, group_id: str, *, by_friend: bool = False, new_bill: bool = True
) -> Iterator[GroupOrder]:
    """Every change to a group goes through here: one at a time, and never after it was ordered.

    The update takes the row lock, and the link is judged behind it, so a friend cannot slip in
    while the host revokes. `new_bill` makes a bill that is already shown useless.
    """
    changed = db.execute(
        update(GroupOrder)
        .where(GroupOrder.id == group_id, GroupOrder.status == "open")
        .values(version=GroupOrder.version + int(new_bill))
        .execution_options(synchronize_session=False)
    )
    if changed.rowcount != 1:
        db.rollback()
        raise group_closed(_find(db, GroupOrder.id == group_id))
    try:
        group = _find(db, GroupOrder.id == group_id)
        if by_friend:
            check_link(group)
        yield group
    except AppError:
        db.rollback()
        raise
    db.commit()
    group_feed.changed(group_id)


# --- The host ---


def host_group(db: Session, user_id: str, group_id: str) -> tuple[GroupOrder, GroupMember]:
    """The host's own group and place in it. Anybody else's group does not exist."""
    group = None
    if is_id(group_id):
        group = _find(db, GroupOrder.id == group_id, GroupOrder.host_id == user_id)
    if group is None:
        raise not_found("Group order", "List your group orders to see valid ids.")
    host = select(GroupMember).where(GroupMember.group_id == group.id, GroupMember.is_host)
    return group, db.scalars(host).one()


def _new_link(minutes: int) -> tuple[str, str, datetime]:
    """256 random bits, so a fast hash is enough to store it, as for tokens."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw), utcnow() + timedelta(minutes=minutes)


def create_group(db: Session, user_id: str, body: GroupIn) -> GroupCreated:
    restaurant = get_restaurant(db, body.restaurant_id)
    profile = get_profile(db, user_id)
    check_delivery_area(profile, restaurant)
    enforce_each(restaurant, [])  # closed?
    raw, hashed, expires_at = _new_link(body.expires_in_minutes)
    cart = Cart(user_id=user_id, restaurant_id=restaurant.id, avoid_allergens=[], status="ordered")
    db.add(cart)
    db.flush()
    group = GroupOrder(
        host_id=user_id,
        restaurant_id=restaurant.id,
        cart_id=cart.id,
        token_hash=hashed,
        link_expires_at=expires_at,
    )
    db.add(group)
    try:
        db.flush()
    except IntegrityError:  # the unique index: one open group per host
        db.rollback()
        raise AppError(
            "GROUP_ALREADY_OPEN",
            "You already have an open group order.",
            "Order it or close it before you start another one.",
            409,
        ) from None
    name = body.name or (profile.name or HOST_NAME)[:40]
    host = GroupMember(group_id=group.id, name=name, is_host=True, allergens=[])
    db.add(host)
    db.commit()
    return GroupCreated(group=view(db, group, host.id), link_token=raw)


def list_groups(db: Session, user_id: str) -> list[GroupSummary]:
    rows = db.execute(
        select(GroupOrder, Restaurant.name)
        .join(Restaurant, Restaurant.id == GroupOrder.restaurant_id)
        .where(GroupOrder.host_id == user_id)
        .order_by(GroupOrder.created_at.desc(), GroupOrder.id)
        .limit(LIST_LIMIT)
        .execution_options(populate_existing=True)
    )
    return [
        GroupSummary(
            id=group.id,
            status=group.status,
            restaurant_name=name,
            link_status=link_status(group),
            created_at=group.created_at,
        )
        for group, name in rows
    ]


def view_as_host(db: Session, user_id: str, group_id: str) -> GroupOut:
    group, host = host_group(db, user_id, group_id)
    return view(db, group, host.id)


def _set_link(db: Session, group: GroupOrder, **values: object) -> None:
    """Does not raise the version: the dishes stay the same, so a shown bill stays valid."""
    changed = db.execute(
        update(GroupOrder)
        .where(GroupOrder.id == group.id, GroupOrder.status == "open")
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if changed.rowcount != 1:
        db.rollback()
        raise group_closed(_find(db, GroupOrder.id == group.id))
    db.commit()
    group_feed.changed(group.id)


def new_link(db: Session, user_id: str, group_id: str, body: LinkIn) -> GroupCreated:
    """The old link stops working, because only one hash is kept."""
    group, _ = host_group(db, user_id, group_id)
    raw, hashed, expires_at = _new_link(body.expires_in_minutes)
    _set_link(db, group, token_hash=hashed, link_expires_at=expires_at, link_revoked_at=None)
    return GroupCreated(group=view_as_host(db, user_id, group_id), link_token=raw)


def revoke_link(db: Session, user_id: str, group_id: str) -> GroupOut:
    group, _ = host_group(db, user_id, group_id)
    _set_link(db, group, link_revoked_at=utcnow())
    return view_as_host(db, user_id, group_id)


def close_group(db: Session, user_id: str, group_id: str) -> GroupOut:
    group, _ = host_group(db, user_id, group_id)
    with changing(db, group.id) as group:
        group.status = "closed"
    return view_as_host(db, user_id, group_id)


def remove_member(db: Session, user_id: str, group_id: str, member_id: str) -> GroupOut:
    """The friend's session ends with it."""
    group, host = host_group(db, user_id, group_id)
    if member_id == host.id:
        raise invalid("The host cannot leave the group.", "Close the group order instead.")
    with changing(db, group.id):
        db.execute(
            delete(GroupItem).where(
                GroupItem.group_id == group.id, GroupItem.member_id == member_id
            )
        )
        where = (GroupMember.group_id == group.id, GroupMember.id == member_id)
        if not is_id(member_id) or db.execute(delete(GroupMember).where(*where)).rowcount != 1:
            raise not_found("That person", "View the group to see who is in it.")
    return view_as_host(db, user_id, group_id)


# --- Friends ---


def not_a_member() -> AppError:
    return AppError(
        "UNAUTHORIZED",
        "You are not part of this group order.",
        "Open the host's link and join.",
        401,
    )


def _by_link(db: Session, raw: str | None) -> GroupOrder:
    group = _find(db, GroupOrder.token_hash == hash_token(raw)) if raw else None
    if group is None:
        raise AppError(
            "LINK_INVALID",
            "This link does not work. It may be incomplete, or replaced by a newer one.",
            "Ask the host for the link again.",
            404,
        )
    check_link(group)
    return group


def open_link(db: Session, raw: str | None) -> LinkOut:
    state = load_state(db, _by_link(db, raw))
    return LinkOut(
        restaurant=restaurant_out(state.restaurant),
        host_name=state.host.name,
        expires_at=state.group.link_expires_at,
    )


def join(db: Session, raw: str | None, body: JoinIn) -> FriendJoined:
    found = _by_link(db, raw)
    token = "tgf_" + secrets.token_urlsafe(32)
    with changing(db, found.id, by_friend=True, new_bill=False) as group:
        if group.token_hash != hash_token(raw):  # replaced a moment ago
            _by_link(db, raw)
        members = load_state(db, group).members
        if len(members) > MAX_FRIENDS:
            raise AppError(
                "GROUP_FULL",
                f"This group already has {MAX_FRIENDS} friends.",
                "Ask the host to remove somebody.",
                409,
            )
        if body.name.casefold() in {m.name.casefold() for m in members}:
            raise invalid(
                f"Somebody called {body.name} is already in this group.",
                "Add a letter, so that everybody can tell you apart.",
            )
        friend = GroupMember(
            group_id=group.id,
            name=body.name,
            diet=body.diet,
            allergens=body.allergens,
            token_hash=hash_token(token),
        )
        db.add(friend)
    return FriendJoined(group=view(db, group, friend.id), token=token)


def friend_group(
    db: Session, raw: str | None, *, looking: bool = False
) -> tuple[GroupOrder, GroupMember]:
    """The friend behind a session token, while the link is open."""
    row = None
    if raw:
        row = db.execute(
            select(GroupOrder, GroupMember)
            .join(GroupMember, GroupMember.group_id == GroupOrder.id)
            .where(GroupMember.token_hash == hash_token(raw))
            .execution_options(populate_existing=True)
        ).first()
    if row is None:
        raise not_a_member()
    group, member = row
    # After ordering, friends can still look up their share, unless the host revoked the link.
    if not (looking and group.status == "ordered" and group.link_revoked_at is None):
        check_link(group)
    return group, member


def view_as_friend(db: Session, raw: str | None) -> GroupOut:
    group, member = friend_group(db, raw, looking=True)
    return view(db, group, member.id)


def change_rules(db: Session, raw: str | None, body: FriendRulesIn) -> GroupOut:
    """For the allergy that somebody forgot. Dishes already added are checked again by it."""
    group, member = friend_group(db, raw)
    with changing(db, group.id, by_friend=True) as group:
        values = {"diet": body.diet, "allergens": body.allergens}
        mine = update(GroupMember).where(GroupMember.id == member.id).values(**values)
        if db.execute(mine).rowcount != 1:
            raise not_a_member()
    return view(db, group, member.id)
