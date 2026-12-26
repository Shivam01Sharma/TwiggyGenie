"""The bell. Every entry is worked out from an order or a favourite, so none can be made up.

An order has one entry, which moves on with its status and is then unread again. Only what the
user has read is stored.
"""

from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import utcnow
from app.models import Favourite, NotificationRead, Restaurant
from app.schemas_commerce import OrderOut
from app.schemas_personal import NotificationOut, NotificationsOut, OpenPlace
from app.services.common import get_profile
from app.services.orders import list_orders

KEEP = timedelta(days=7)
MAX_ORDERS = 20
_ORDER_TEXT = {
    "PLACED": ("Order placed", "Waiting for {name} to accept."),
    "ACCEPTED": ("Order accepted", "{name} has your order."),
    "PREPARING": ("Cooking now", "{name} is cooking your food."),
    "OUT_FOR_DELIVERY": ("On its way", "Your food has left {name}."),
    "DELIVERED": ("Delivered", "Your order from {name} has arrived. Want it again some time?"),
    "CANCELLED": ("Order cancelled", "Nothing is coming from {name}."),
}


def _of_order(order: OrderOut, read: set[str]) -> NotificationOut:
    title, text = _ORDER_TEXT[order.status]
    key = f"order:{order.id}:{order.status}"
    return NotificationOut(
        id=key,
        kind="order",
        title=title,
        text=text.format(name=order.restaurant_name),
        at=order.timeline[-1].at,
        read=key in read,
        status=order.status,
        order_id=order.id,
        restaurant_id=order.restaurant_id,
        can_reorder=order.status == "DELIVERED",
    )


def _favourite_places(db: Session, user_id: str) -> list[tuple[Favourite, Restaurant]]:
    """The favourite restaurants in the user's city, after noting which of them have opened."""
    rows = db.execute(
        select(Favourite, Restaurant)
        .join(Restaurant, Restaurant.id == Favourite.restaurant_id)
        .where(Favourite.user_id == user_id, Restaurant.city == get_profile(db, user_id).city)
        .order_by(Favourite.created_at.desc(), Favourite.id),
        execution_options={"populate_existing": True},
    ).all()
    changed = [(f, r.is_open) for f, r in rows if f.seen_open != r.is_open]
    for favourite, is_open in changed:
        values = {"seen_open": is_open} | ({"reopened_at": utcnow()} if is_open else {})
        db.execute(  # conditional, so that two tabs note one opening once
            update(Favourite)
            .where(Favourite.id == favourite.id, Favourite.seen_open.is_(not is_open))
            .values(**values)
            .execution_options(synchronize_session=False)
        )
    if changed:
        db.commit()
        for favourite, _ in changed:
            db.refresh(favourite)
    return [(f, r) for f, r in rows]


def _of_place(favourite: Favourite, place: Restaurant, read: set[str]) -> NotificationOut:
    key = f"reopened:{place.id}:{favourite.reopened_at:%Y%m%dT%H%M%S}"
    return NotificationOut(
        id=key,
        kind="reopened",
        title=f"{place.name} is open again",
        text="One of your favourites takes orders now.",
        at=favourite.reopened_at,
        read=key in read,
        status=None,
        order_id=None,
        restaurant_id=place.id,
        can_reorder=False,
    )


def list_notifications(db: Session, user_id: str) -> NotificationsOut:
    """Newest first, from the last seven days."""
    since = utcnow() - KEEP
    read = set(
        db.scalars(
            select(NotificationRead.notification_id).where(NotificationRead.user_id == user_id)
        )
    )
    places = _favourite_places(db, user_id)
    found = [
        _of_order(order, read)
        for order in list_orders(db, user_id, limit=MAX_ORDERS)
        if order.placed_at >= since
    ]
    found += [
        _of_place(favourite, place, read)
        for favourite, place in places
        if place.is_open and favourite.reopened_at and favourite.reopened_at >= since
    ]
    found.sort(key=lambda n: n.at, reverse=True)
    return NotificationsOut(
        unread=sum(not n.read for n in found),
        notifications=found,
        open_now=[OpenPlace(id=p.id, name=p.name) for _, p in places if p.is_open],
    )


def mark_read(db: Session, user_id: str, ids: list[str] | None = None) -> NotificationsOut:
    """Ids that are not in this user's own list are ignored: the order may have moved on."""
    wanted = None if ids is None else set(ids)
    for _ in range(2):  # again if a second tab saved the same ones first
        new = [
            n.id
            for n in list_notifications(db, user_id).notifications
            if not n.read and (wanted is None or n.id in wanted)
        ]
        db.add_all(NotificationRead(user_id=user_id, notification_id=key) for key in new)
        try:
            db.commit()
            break
        except IntegrityError:
            db.rollback()
    return list_notifications(db, user_id)
