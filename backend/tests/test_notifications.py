"""The bell: only real events, and only the user's own."""

from datetime import timedelta

from sqlalchemy import update
from test_commerce import (  # noqa: F401  (fixtures of the seeded dataset)
    CLOSED,
    RESTAURANTS,
    dataset,
    find,
    make,
    restore_dataset,
    set_row,
)

from app.db import utcnow
from app.models import Order, Restaurant


def bell(user):
    response = user.get("/api/notifications")
    assert response.status_code == 200, response.text
    return response.json()


def read(user, ids=None):
    response = user.post("/api/notifications/read", {"ids": ids})
    assert response.status_code == 200, response.text
    return response.json()


def ordered(user):
    user.add(find()["id"])
    return user.order()


def age(db, order_id, **ago):
    db.execute(
        update(Order).where(Order.id == order_id).values(placed_at=utcnow() - timedelta(**ago))
    )
    db.commit()


def test_a_new_user_has_nothing(make):  # noqa: F811
    assert bell(make()) == {"unread": 0, "notifications": [], "open_now": []}


def test_an_order_moves_on_and_is_unread_again(make, db):  # noqa: F811
    user = make()
    order = ordered(user)
    first = bell(user)
    assert first["unread"] == 1
    assert first["notifications"][0]["status"] == "PLACED"
    assert not first["notifications"][0]["can_reorder"]
    assert read(user, [first["notifications"][0]["id"]])["unread"] == 0

    age(db, order["id"], hours=1)
    now = bell(user)
    assert now["unread"] == 1 and len(now["notifications"]) == 1
    entry = now["notifications"][0]
    assert (entry["status"], entry["can_reorder"]) == ("DELIVERED", True)
    assert entry["order_id"] == order["id"]
    # The id of the older status is no longer in the list, so it changes nothing.
    assert read(user, [first["notifications"][0]["id"]])["unread"] == 1
    assert read(user)["unread"] == 0
    assert read(user)["notifications"][0]["read"]


def test_a_cancelled_order_is_told_and_an_old_one_is_not(make, db):  # noqa: F811
    user = make()
    order = ordered(user)
    user.post(f"/api/orders/{order['id']}/cancel")
    assert bell(user)["notifications"][0]["status"] == "CANCELLED"
    age(db, order["id"], days=8)
    assert bell(user)["notifications"] == []


def test_users_never_see_or_read_each_others_notifications(make):  # noqa: F811
    one, other = make(), make()
    ordered(one)
    entry = bell(one)["notifications"][0]
    assert bell(other)["notifications"] == []
    assert read(other, [entry["id"]]) == {"unread": 0, "notifications": [], "open_now": []}
    read(other)
    assert bell(one)["unread"] == 1


def test_a_favourite_that_opens_is_told_once(make, db):  # noqa: F811
    user, stranger = make(), make()
    closed = next(r for r in CLOSED if RESTAURANTS[r]["city"] == "Bengaluru")
    user.put(f"/api/favourites/restaurants/{closed}", None)
    assert bell(user) == {"unread": 0, "notifications": [], "open_now": []}

    set_row(db, Restaurant, closed, is_open=True)
    for _ in range(2):
        found = bell(user)
        assert found["unread"] == len(found["notifications"]) == 1
    entry = found["notifications"][0]
    assert (entry["kind"], entry["restaurant_id"]) == ("reopened", closed)
    assert [p["id"] for p in found["open_now"]] == [closed]
    assert bell(stranger)["notifications"] == []
    assert read(user)["unread"] == 0

    set_row(db, Restaurant, closed, is_open=False)
    assert bell(user) == {"unread": 0, "notifications": [], "open_now": []}


def test_a_place_that_was_open_all_the_time_is_no_event(make):  # noqa: F811
    user, dish = make(), find()
    user.put(f"/api/favourites/restaurants/{dish['restaurant_id']}", None)
    found = bell(user)
    assert found["notifications"] == []
    assert [p["id"] for p in found["open_now"]] == [dish["restaurant_id"]]


def test_needs_a_login(client):
    assert client.get("/api/notifications").status_code == 401
    assert client.post("/api/notifications/read", json={}).status_code == 401
