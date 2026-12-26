"""Feast planner: real baskets that feed everybody, or an honest no."""

import pytest
from test_commerce import (  # noqa: F401  (fixtures of the seeded dataset)
    CLOSED,
    DISHES,
    RESTAURANTS,
    assert_error,
    count_orders,
    dataset,
    find,
    make,
    restore_dataset,
    set_row,
)

from app.models import Dish, Restaurant

RAW = {d["id"]: d for d in DISHES}
CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Pune", "Chennai"]
TABLE = {"people": 6, "budget": 1500, "vegetarian": 2, "allergens": ["peanut"], "allergic": 1}


def feast(user, **table):
    response = user.post("/api/feasts", {**TABLE, **table})
    assert response.status_code == 200, response.text
    return response.json()


def put(user, plan, replace=False, **table):
    items = [{"dish_id": x["dish"]["id"], "quantity": x["quantity"]} for x in plan["lines"]]
    where = {"restaurant_id": plan["restaurant"]["id"], "items": items, "total": plan["total"]}
    return user.post("/api/feasts/cart", {**TABLE, **table, **where, "replace_cart": replace})


def check(plan, table, diet="nonveg", allergens=()):
    """Everything is worked out again from the raw data."""
    raw = [(RAW[x["dish"]["id"]], x) for x in plan["lines"]]
    home = RESTAURANTS[plan["restaurant"]["id"]]
    assert home["id"] not in CLOSED and home["cuisine"] != "Desserts"
    assert {d["restaurant_id"] for d, _ in raw} == {home["id"]}
    assert sum(x["quantity"] for _, x in raw) == table["people"]
    assert plan["total"] == sum(d["price"] * x["quantity"] for d, x in raw) <= table["budget"]
    assert 0 <= plan["per_person"] * table["people"] - plan["total"] < table["people"]
    named = set(table["allergens"])
    for dish, line in raw:
        assert not set(allergens) & set(dish["allergens"])
        assert diet != "veg" or dish["veg_type"] == "veg"
        assert line["vegetarian_ok"] == (dish["veg_type"] == "veg")
        assert line["allergy_ok"] == (not named & set(dish["allergens"]))
        parts = line["for_allergic"], line["for_vegetarian"], line["for_anyone"]
        assert sum(parts) == line["quantity"]
        assert not line["for_allergic"] or line["allergy_ok"]
        if table["vegetarian"]:  # whoever has the allergy may be a vegetarian too
            assert not (line["for_allergic"] or line["for_vegetarian"]) or line["vegetarian_ok"]
    # Whoever the people are, there is enough for the vegetarians and for the allergies.
    assert sum(x["quantity"] for _, x in raw if x["vegetarian_ok"]) >= table["vegetarian"]
    assert sum(x["for_allergic"] for _, x in raw) == table["allergic"]


@pytest.mark.parametrize("city", CITIES)
def test_the_example(make, city):  # noqa: F811
    found = feast(make(city=city), budget=2400)
    plans = found["plans"]
    assert 1 <= len(plans) <= 3
    assert len({p["restaurant"]["id"] for p in plans}) == len(plans)
    assert all(RESTAURANTS[p["restaurant"]["id"]]["city"] == city for p in plans)
    for plan in plans:
        check(plan, {**TABLE, "budget": 2400})


@pytest.mark.parametrize(
    "table",
    [
        {"people": 2, "vegetarian": 0, "allergens": [], "allergic": 0},
        {"people": 4, "vegetarian": 4},
        {"people": 3, "vegetarian": 3, "allergic": 3, "allergens": ["dairy", "gluten"]},
        {"people": 5, "vegetarian": 4, "allergic": 3, "allergens": ["egg"]},
        {"people": 20, "vegetarian": 7, "budget": 9000},
        {"people": 6, "vegetarian": 0, "allergens": ["shellfish", "fish"], "allergic": 2},
    ],
)
def test_other_tables(make, table):  # noqa: F811
    table = {**TABLE, "budget": 2500, **table}
    plans = feast(make(city="Mumbai"), **table)["plans"]
    assert plans
    for plan in plans:
        check(plan, table)


def test_the_users_own_rules_hold_for_every_dish(make):  # noqa: F811
    user = make(diet="veg", allergens=["dairy"])
    found = feast(user, budget=3000, vegetarian=0, allergens=[], allergic=0)
    assert (found["your_diet"], found["your_allergens"]) == ("veg", ["dairy"])
    table = {**TABLE, "budget": 3000, "vegetarian": 0, "allergens": [], "allergic": 0}
    for plan in found["plans"]:
        check(plan, table, diet="veg", allergens=["dairy"])


def test_tags_are_true(make):  # noqa: F811
    plans = feast(make(city="Delhi"), budget=2500)["plans"]
    assert len(plans) == 3
    for tag, value, best in (
        ("best_rated", "rating", max),
        ("lowest_total", "total", min),
        ("fastest", "eta_minutes", min),
    ):
        top = best(p[value] for p in plans)
        assert [tag in p["tags"] for p in plans] == [p[value] == top for p in plans]


def test_nothing_fits_is_said_with_the_real_lowest_total(make, db):  # noqa: F811
    user = make(city="Pune")
    found = feast(user, budget=200)
    assert found["plans"] == []
    lowest = found["lowest_total"]
    plan = feast(user, budget=lowest)["plans"][0]
    assert plan["total"] == lowest
    assert feast(user, budget=lowest - 1)["plans"] == []
    for restaurant in RESTAURANTS.values():
        if restaurant["city"] == "Pune":
            set_row(db, Restaurant, restaurant["id"], is_open=False)
    found = feast(user, budget=9000)
    assert found["plans"] == [] and found["lowest_total"] is None


def test_a_basket_goes_into_the_cart_and_still_needs_two_steps(make, db):  # noqa: F811
    user = make()
    plan = feast(user, budget=2600)["plans"][0]
    cart = put(user, plan, budget=2600).json()
    assert cart["total"] == plan["total"]
    assert {(i["dish_id"], i["quantity"]) for i in cart["items"]} == {
        (x["dish"]["id"], x["quantity"]) for x in plan["lines"]
    }
    assert count_orders(db, user) == 0
    assert user.preview().json()["total"] == plan["total"]


def test_a_full_cart_is_only_replaced_after_a_yes(make):  # noqa: F811
    user, dish = make(), find()
    user.add(dish["id"])
    plan = feast(user, budget=2600)["plans"][0]
    assert_error(put(user, plan, budget=2600), "CART_NOT_EMPTY")
    assert [i["dish_id"] for i in user.cart()["items"]] == [dish["id"]]
    assert put(user, plan, replace=True, budget=2600).json()["total"] == plan["total"]


def test_only_the_basket_that_was_planned_can_be_added(make, db):  # noqa: F811
    user = make()
    plan = feast(user, budget=2600)["plans"][0]
    other = {**plan, "lines": [{**plan["lines"][0], "quantity": 6}]}
    assert_error(put(user, other, budget=2600), "FEAST_CHANGED")
    first = plan["lines"][0]["dish"]
    set_row(db, Dish, first["id"], price=first["price"] + 1)
    assert_error(put(user, plan, budget=2600), "FEAST_CHANGED")
    set_row(db, Dish, first["id"], price=first["price"])
    set_row(db, Restaurant, plan["restaurant"]["id"], is_open=False)
    assert_error(put(user, plan, budget=2600), "RESTAURANT_CLOSED")
    set_row(db, Restaurant, plan["restaurant"]["id"], is_open=True)
    user.put("/api/profile", {"city": "Delhi"})
    assert_error(put(user, plan, budget=2600), "FEAST_CHANGED")
    assert user.cart()["items"] == []


def test_an_unknown_allergy_is_warned_about(make):  # noqa: F811
    found = feast(make(), budget=2600, allergens=["mustard"])
    assert "mustard" in found["warnings"][0]["message"]
    assert found["warnings"][0]["code"] == "ALLERGEN_UNVERIFIED"


@pytest.mark.parametrize(
    "table",
    [
        {"people": 1, "vegetarian": 0, "allergens": [], "allergic": 0},
        {"people": 21},
        {"vegetarian": 7},
        {"allergic": 7},
        {"allergic": 0},
        {"allergens": []},
        {"budget": 0},
        {"address": "221B Baker Street"},
    ],
)
def test_tables_that_make_no_sense(make, table):  # noqa: F811
    assert_error(make().post("/api/feasts", {**TABLE, **table}), "INVALID_INPUT")


def test_needs_a_login(client):
    assert client.post("/api/feasts", json=TABLE).status_code == 401
    assert client.post("/api/feasts/cart", json={}).status_code == 401
