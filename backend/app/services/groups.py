"""Group orders: the host, the link and the people (SPEC section 3).

Dishes are in group_items.py, ordering is in group_checkout.py.
"""

import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import utcnow
from app.errors import AppError
from app.models import Cart, GroupMember, GroupOrder, Profile, Restaurant
from app.schemas_groups import (
    GroupCreated,
    GroupIn,
    GroupOut,
    GroupSummary,
    LinkIn,
    LinkStatus,
    MemberOut,
)
from app.services.auth import hash_token
from app.services.cart import check_delivery_area
from app.services.common import get_profile, get_restaurant, is_id, not_found, restaurant_out
from app.services.guardrails import enforce_each

LIST_LIMIT = 20
HOST_NAME = "Host"


@dataclass(frozen=True)
class GroupState:
    """A group with everything needed to judge it, read fresh from the database."""

    group: GroupOrder
    profile: Profile  # the host's
    restaurant: Restaurant
    members: list[GroupMember]  # the host first

    @property
    def host(self) -> GroupMember:
        return self.members[0]


def load_state(db: Session, group: GroupOrder) -> GroupState:
    fresh = {"populate_existing": True}
    return GroupState(
        group=group,
        profile=get_profile(db, group.host_id),
        restaurant=db.get_one(Restaurant, group.restaurant_id, **fresh),
        members=list(
            db.scalars(
                select(GroupMember)
                .where(GroupMember.group_id == group.id)
                .order_by(GroupMember.is_host.desc(), GroupMember.joined_at, GroupMember.id)
                .execution_options(**fresh)
            )
        ),
    )


def view(db: Session, group: GroupOrder, viewer_id: str) -> GroupOut:
    """The group as one member may see it."""
    state = load_state(db, group)
    return GroupOut(
        id=group.id,
        status=group.status,
        restaurant=restaurant_out(state.restaurant),
        link_status=link_status(group),
        link_expires_at=group.link_expires_at,
        members=[
            MemberOut(id=m.id, name=m.name, is_host=m.is_host, is_you=m.id == viewer_id)
            for m in state.members
        ],
        warnings=[],
    )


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


@contextmanager
def changing(db: Session, group_id: str) -> Iterator[GroupOrder]:
    """Every change to a group goes through here: one at a time, and never after it was ordered.

    Raising the version takes the row lock and makes a bill that is already shown useless.
    """
    changed = db.execute(
        update(GroupOrder)
        .where(GroupOrder.id == group_id, GroupOrder.status == "open")
        .values(version=GroupOrder.version + 1)
        .execution_options(synchronize_session=False)
    )
    if changed.rowcount != 1:
        db.rollback()
        raise group_closed(_find(db, GroupOrder.id == group_id))
    try:
        yield _find(db, GroupOrder.id == group_id)
    except AppError:
        db.rollback()
        raise
    db.commit()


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
