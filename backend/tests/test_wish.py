"""Rub the lamp: one safe dish inside the budget, with reasons that are true."""

from datetime import datetime

import pytest
from test_commerce import (  # noqa: F401  (fixtures of the seeded dataset)
    CLOSED,
    DISHES,
    RESTAURANTS,
    assert_error,
    dataset,
    make,
    restore_dataset,
    set_row,
)

from app.models import Restaurant
from app.services.suggestions import INDIA, dishes_for, meal_at, plain_name
from app.services.weather import Weather
from app.services.wish import make_wish

RAW = {d["id"]: d for d in DISHES}
NOON = datetime(2026, 12, 26, 12, tzinfo=INDIA)


@pytest.fixture(autouse=True)
def no_weather(monkeypatch):
    monkeypatch.setattr("app.routes.personal.weather_in", lambda city: None)


def wish(user, **params):
    response = user.get("/api/wish", **params)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("city", ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Pune", "Chennai"])
@pytest.mark.parametrize("diet", ["veg", "jain", "nonveg"])
def test_every_wish_is_safe_open_and_inside_the_budget(make, city, diet):  # noqa: F811
    user = make(city=city, diet=diet, allergens=["peanut", "dairy"])
    seen, names = [], []
    while True:
        found = wish(user, budget=350, seen=seen)
        dish = found["dish"]
        raw = RAW[dish["id"]]
        assert raw["price"] == dish["price"] <= 350
        assert diet == "nonveg" or raw["veg_type"] == "veg"
        assert diet != "jain" or raw["jain_friendly"]
        assert not {"peanut", "dairy"} & set(raw["allergens"])
        assert raw["restaurant_id"] not in CLOSED
        assert RESTAURANTS[raw["restaurant_id"]]["city"] == city
        if found["started_over"]:
            break
        names.append(plain_name(dish["name"]))
        seen.append(dish["id"])
    assert len(names) == len(set(names)) >= 1
    assert plain_name(dish["name"]) == names[0]  # from the best one again


def test_reasons_are_facts(make, db):  # noqa: F811
    user = make(city="Mumbai", budget=400)
    rain = Weather(temperature=24, kind="rain")
    seen = []
    for _ in range(12):
        found = make_wish(db, user.user_id, None, seen, rain, NOON)
        dish, because = found.dish, " | ".join(found.because)
        seen.append(dish.id)
        name = plain_name(dish.name)
        assert because.startswith(f"₹{dish.price}, inside your ₹400")
        assert f"Rated {dish.rating} of 5" in because
        assert ("rain" in because) == (name in dishes_for(rain))
        assert ("lunch" in because) == (name in meal_at(NOON)[1])
        assert ("usual price" in because) == (dish.saving > 0)


def test_the_budget_is_the_one_asked_for_then_the_usual_one(make):  # noqa: F811
    user = make(budget=250)
    assert wish(user)["budget"] == 250
    assert wish(user, budget=500)["budget"] == 500
    assert wish(make())["budget"] == 300
    assert_error(user.get("/api/wish", budget=0), "INVALID_INPUT")


def test_nothing_fits(make, db):  # noqa: F811
    user = make(city="Pune", diet="veg")
    found = wish(user, budget=20)
    assert found["dish"] is None and found["because"] == []
    assert wish(user, budget=found["cheapest"])["dish"]["price"] == found["cheapest"]
    assert wish(user, budget=found["cheapest"] - 1)["dish"] is None
    for restaurant in RESTAURANTS.values():
        if restaurant["city"] == "Pune":
            set_row(db, Restaurant, restaurant["id"], is_open=False)
    found = wish(user, budget=1000)
    assert found["dish"] is None and found["cheapest"] is None


def test_an_allergy_told_for_the_cart_counts(make):  # noqa: F811
    user = make()
    first = wish(user, budget=500)["dish"]
    user.add(first["id"], avoid_allergens=["gluten", "dairy", "soy"])
    for _ in range(3):
        assert not {"gluten", "dairy", "soy"} & set(wish(user, budget=500)["dish"]["allergens"])


def test_a_wish_changes_nothing(make):  # noqa: F811
    user = make()
    wish(user)
    assert user.cart()["items"] == []


def test_needs_a_login(client):
    assert client.get("/api/wish").status_code == 401
