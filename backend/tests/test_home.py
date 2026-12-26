"""The home page: rich for a new user, and only what the user can have."""

from datetime import timedelta

import pytest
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
from app.models import Dish, Order, Restaurant
from app.services.home import get_home
from app.services.weather import Weather


@pytest.fixture(autouse=True)
def no_weather(monkeypatch):
    monkeypatch.setattr("app.routes.personal.weather_in", lambda city: None)


def home(user):
    response = user.get("/api/home")
    assert response.status_code == 200, response.text
    return response.json()


def delivered(db, user, *dishes):
    for dish in dishes:
        user.add(dish["id"])
    order = user.order()
    db.execute(
        update(Order).where(Order.id == order["id"]).values(placed_at=utcnow() - timedelta(hours=2))
    )
    db.commit()
    return order


@pytest.mark.parametrize("city", ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Pune", "Chennai"])
def test_a_new_user_gets_a_rich_page(make, city):  # noqa: F811
    found = home(make(city=city, diet="veg", allergens=["peanut"]))
    assert found["city"] == city
    assert found["picks"] and len(found["deals"]) == len(found["restaurants"]) == 4
    assert found["usual"] == found["again"] == []
    assert found["favourite_dishes"] == found["favourite_restaurants"] == []
    for dish in [p["dish"] for p in found["picks"]] + found["deals"]:
        assert dish["safe_for_you"] and dish["veg_type"] == "veg"
        assert dish["restaurant"]["is_open"] and "peanut" not in dish["allergens"]
    assert all(r["is_open"] and r["id"] not in CLOSED for r in found["restaurants"])


def test_picks_follow_the_weather(make, db):  # noqa: F811
    user = make(city="Mumbai")
    found = get_home(db, user.user_id, Weather(temperature=24, kind="rain"))
    assert found.weather.kind == "rain"
    assert [p.because for p in found.picks].count("weather") == 1


def test_past_orders_and_the_usual(make, db):  # noqa: F811
    user, stranger = make(), make()
    often = find()
    once = find(where=lambda d: d["restaurant_id"] != often["restaurant_id"])
    for _ in range(2):
        delivered(db, user, often)
    delivered(db, user, once)
    user.add(once["id"], 5)
    user.post(f"/api/orders/{user.order()['id']}/cancel")
    found = home(user)
    assert [(o["restaurant_id"], o["times_ordered"]) for o in found["usual"]] == [
        (often["restaurant_id"], 2)
    ]
    assert [o["restaurant_id"] for o in found["again"]] == [once["restaurant_id"]]
    assert found["again"][0]["can_order_now"]
    assert home(stranger)["again"] == home(stranger)["usual"] == []


def test_an_old_order_is_checked_for_today(make, db):  # noqa: F811
    user = make()
    dish = find(where=lambda d: d["veg_type"] == "nonveg")
    delivered(db, user, dish)
    set_row(db, Dish, dish["id"], price=dish["price"] + 20)
    card = home(user)["again"][0]
    assert (card["total_then"], card["total_now"]) == (dish["price"], dish["price"] + 20)
    user.put("/api/profile", {"diet": "veg"})
    assert not home(user)["again"][0]["can_order_now"]
    user.put("/api/profile", {"diet": "nonveg"})
    set_row(db, Restaurant, dish["restaurant_id"], is_open=False)
    card = home(user)["again"][0]
    assert not card["can_order_now"]
    assert "closed" in card["problems"][0]


def test_favourites_are_on_it(make):  # noqa: F811
    user, dish = make(), find()
    user.put(f"/api/favourites/dishes/{dish['id']}", None)
    assert [d["id"] for d in home(user)["favourite_dishes"]] == [dish["id"]]


def test_needs_a_login(client):
    assert client.get("/api/home").status_code == 401
