"""The safety passport says what the cart does, and never more than the data knows."""

import random

import pytest
from test_commerce import (  # noqa: F401  (fixtures of the seeded dataset)
    CLOSED,
    DISHES,
    RESTAURANTS,
    assert_error,
    dataset,
    find,
    make,
    restore_dataset,
    set_row,
)

from app.models import Restaurant


def passport(user, dish, **params):
    response = user.get(f"/api/passport/{dish['id']}", **params)
    assert response.status_code == 200, response.text
    return response.json()


def status(found, kind, label=None):
    return next(c["status"] for c in found["checks"] if (c["kind"], c["label"]) == (kind, label))


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
def test_it_agrees_with_the_cart(make, diet):  # noqa: F811
    user = make(diet=diet, allergens=["dairy", "gluten", "fish"])
    here = [d for d in DISHES if RESTAURANTS[d["restaurant_id"]]["city"] == "Bengaluru"]
    for dish in random.Random(5).sample(here, 40):
        found = passport(user, dish)
        failed = {c["kind"] for c in found["checks"] if c["status"] == "fail"}
        added = user.add(dish["id"], replace_cart=True).status_code == 200
        assert added == (not failed), (dish, found)
        assert found["safe_for_you"] == (not failed & {"diet", "allergy"})
        assert ("open" in failed) == (dish["restaurant_id"] in CLOSED)
        for label in ("dairy", "gluten"):
            assert (status(found, "allergy", label) == "fail") == (label in dish["allergens"])


def test_what_the_data_cannot_know_is_not_a_pass(make):  # noqa: F811
    user = make(diet="vegan", allergens=["mustard", "fish"])
    dish = find(where=lambda d: d["veg_type"] == "veg" and not d["allergens"])
    found = passport(user, dish)
    assert found["safe_for_you"]
    for label in ("mustard", "fish", "vegan"):
        assert status(found, "allergy", label) == "unsure"
    assert status(found, "allergy", "dairy") == "pass"
    fried = find(city="Mumbai", where=lambda d: d["name"].startswith("Fish Fry"))
    assert status(passport(user, fried), "allergy", "fish") == "fail"
    assert "not a medical guarantee" in found["relies_on"]


def test_budget(make):  # noqa: F811
    dish = find()
    assert status(passport(make(), dish), "budget") == "not_set"
    user = make(budget=dish["price"])
    assert status(passport(user, dish), "budget") == "pass"
    dear = find(where=lambda d: d["price"] > dish["price"])
    assert status(passport(user, dear), "budget") == "unsure"
    user.add(dish["id"], max_total=dish["price"])
    assert status(passport(user, dear), "budget") == "fail"


def test_no_allergies_and_another_city(make):  # noqa: F811
    found = passport(make(city="Pune"), find(city="Delhi"))
    assert status(found, "allergy") == "not_set"
    assert status(found, "area") == "fail"
    assert not any(c["kind"] == "area" for c in passport(make(), find())["checks"])


def test_allergies_of_the_chat_and_of_the_cart_count(make, db):  # noqa: F811
    user = make()
    dish = find(where=lambda d: "dairy" in d["allergens"])
    assert passport(user, dish)["safe_for_you"]
    assert status(passport(user, dish, avoid=["milk"]), "allergy", "dairy") == "fail"
    plain = find(where=lambda d: not d["allergens"])
    user.add(plain["id"], avoid_allergens=["dairy"])
    assert not passport(user, dish)["safe_for_you"]
    set_row(db, Restaurant, plain["restaurant_id"], is_open=False)
    assert status(passport(user, plain), "open") == "fail"


def test_unknown_dish_and_login(make, client):  # noqa: F811
    assert_error(make().get("/api/passport/D9999"), "NOT_FOUND")
    assert client.get("/api/passport/D0001").status_code == 401
