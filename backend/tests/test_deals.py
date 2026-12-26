"""Deals, compared with a separate calculation on the raw JSON."""

from statistics import median

import pytest
from test_commerce import (  # noqa: F401  (fixtures of the seeded dataset)
    CLOSED,
    DISHES,
    RESTAURANTS,
    dataset,
    make,
    raw_eta,
    restore_dataset,
    set_row,
)

from app.models import Dish, Restaurant

RAW = {d["id"]: d for d in DISHES}
SECTIONS = ("deals", "top_rated", "fast", "best_value")


def raw_prices(city, name):
    return [
        d["price"]
        for d in DISHES
        if d["name"] == name and RESTAURANTS[d["restaurant_id"]]["city"] == city
    ]


def deals(user, **params):
    response = user.get("/api/deals", **params)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("city", ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Pune", "Chennai"])
def test_every_saving_is_the_distance_to_the_median(make, city):  # noqa: F811
    found = deals(make(city=city))
    assert found["city"] == city and found["deals"]
    for section in SECTIONS:
        for dish in found[section]:
            prices = raw_prices(city, dish["name"])
            assert dish["price"] == RAW[dish["id"]]["price"]
            assert dish["prices_compared"] == len(prices)
            assert dish["usual_price"] == int(median(prices))
            below = dish["usual_price"] - dish["price"]
            clear = len(prices) >= 3 and below >= max(10, dish["usual_price"] * 0.1)
            assert dish["saving"] == (below if clear else 0)
    for dish in found["deals"] + found["best_value"]:
        assert dish["prices_compared"] >= 3
        assert dish["saving"] >= max(10, dish["usual_price"] * 0.1)
    savings = [d["saving"] for d in found["deals"]]
    assert savings == sorted(savings, reverse=True)


def test_the_biggest_saving_of_the_city_comes_first(make):  # noqa: F811
    best = max(
        int(median(prices)) - d["price"]
        for d in DISHES
        if RESTAURANTS[d["restaurant_id"]]["city"] == "Pune"
        and d["restaurant_id"] not in CLOSED
        and len(prices := raw_prices("Pune", d["name"])) >= 3
    )
    assert deals(make(city="Pune"))["deals"][0]["saving"] == best


def test_sections_keep_what_their_names_promise(make):  # noqa: F811
    found = deals(make(), budget=150)
    assert found["budget"] == 150
    assert all(d["price"] <= 200 for d in found["top_rated"])
    assert all(d["eta_minutes"] <= 30 for d in found["fast"])
    assert all(raw_eta(RAW[d["id"]], "Bengaluru") <= 30 for d in found["fast"])
    assert all(d["price"] <= 150 and d["rating"] >= 4 for d in found["best_value"])
    for section in SECTIONS:
        names = [d["name"] for d in found[section]]
        assert names and len(names) == len(set(names))


def test_the_budget_comes_from_the_profile_unless_asked(make):  # noqa: F811
    assert deals(make(budget=220))["budget"] == 220
    assert deals(make())["budget"] == 300
    assert make().get("/api/deals", budget=0).status_code == 422


@pytest.mark.parametrize("diet,allergens", [("jain", ["dairy"]), ("veg", ["peanut", "gluten"])])
def test_only_safe_dishes_of_open_restaurants(make, diet, allergens):  # noqa: F811
    found = deals(make(diet=diet, allergens=allergens, city="Hyderabad"))
    shown = [d for section in SECTIONS for d in found[section]]
    assert shown
    for dish in shown:
        raw = RAW[dish["id"]]
        assert raw["veg_type"] == "veg" and not set(raw["allergens"]) & set(allergens)
        assert raw["jain_friendly"] or diet != "jain"
        assert raw["restaurant_id"] not in CLOSED and dish["safe_for_you"]


def test_a_closed_restaurant_leaves_the_deals_and_a_new_price_counts(make, db):  # noqa: F811
    user = make()
    first = deals(user)["deals"][0]
    set_row(db, Dish, first["id"], price=first["price"] + first["saving"])
    assert first["id"] not in {d["id"] for d in deals(user)["deals"]}
    second = deals(user)["deals"][0]
    set_row(db, Restaurant, second["restaurant"]["id"], is_open=False)
    now = deals(user)
    shown = {d["restaurant"]["id"] for section in SECTIONS for d in now[section]}
    assert second["restaurant"]["id"] not in shown


def test_a_deal_costs_its_menu_price_in_the_cart(make):  # noqa: F811
    user = make()
    dish = deals(user)["deals"][0]
    assert user.add(dish["id"], 2).json()["total"] == 2 * RAW[dish["id"]]["price"]


def test_needs_a_login(client):
    assert client.get("/api/deals").status_code == 401
