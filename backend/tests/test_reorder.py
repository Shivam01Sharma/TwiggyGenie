"""Order again: today's prices and rules, and never an order without a bill and a yes."""

import pytest
from test_commerce import (  # noqa: F401  (fixtures of the seeded dataset)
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


def again(user, order, **body):
    return user.post(f"/api/orders/{order['id']}/reorder", body)


def pair():
    """One dish that everybody may have, and one with meat and dairy, from one open restaurant."""
    plain = lambda d: d["veg_type"] == "veg" and "dairy" not in d["allergens"]  # noqa: E731
    meat = lambda d: d["veg_type"] == "nonveg" and "dairy" in d["allergens"]  # noqa: E731

    def also(d):
        return meat(d) and any(plain(o) for o in DISHES if o["restaurant_id"] == d["restaurant_id"])

    second = find(where=also)
    first = find(where=lambda d: plain(d) and d["restaurant_id"] == second["restaurant_id"])
    return first, second


def ordered(user, *dishes):
    for dish in dishes:
        assert user.add(dish["id"], 2).status_code == 200
    return user.order()


def test_the_cart_is_filled_and_nothing_is_ordered(make, db):  # noqa: F811
    user, dishes = make(), pair()
    order = ordered(user, *dishes)
    body = again(user, order).json()
    assert {(i["dish_id"], i["quantity"]) for i in body["cart"]["items"]} == {
        (d["id"], 2) for d in dishes
    }
    assert body["price_changes"] == body["left_out"] == []
    assert count_orders(db, user) == 1
    assert user.order()["total"] == order["total"]  # through a bill and a yes


def test_a_new_price_is_told_and_used(make, db):  # noqa: F811
    user, (first, second) = make(), pair()
    order = ordered(user, first, second)
    set_row(db, Dish, first["id"], price=first["price"] + 35)
    body = again(user, order).json()
    assert body["price_changes"] == [
        {
            "dish_id": first["id"],
            "name": first["name"],
            "price_then": first["price"],
            "price_now": first["price"] + 35,
        }
    ]
    assert body["cart"]["total"] == order["total"] + 70


@pytest.mark.parametrize(
    "change,code",
    [({"diet": "veg"}, "DIET_BLOCKED"), ({"allergens": ["dairy"]}, "ALLERGEN_BLOCKED")],
)
def test_a_dish_that_is_unsafe_now_is_left_out(make, change, code):  # noqa: F811
    user, (first, second) = make(), pair()
    order = ordered(user, first, second)
    user.put("/api/profile", change)
    body = again(user, order).json()
    assert [i["dish_id"] for i in body["cart"]["items"]] == [first["id"]]
    assert [(d["dish_id"], d["reasons"][0]["code"]) for d in body["left_out"]] == [
        (second["id"], code)
    ]


def test_an_allergy_told_for_this_cart_counts_too(make):  # noqa: F811
    user, (first, second) = make(), pair()
    order = ordered(user, first, second)
    user.add(first["id"], avoid_allergens=["dairy"])
    body = again(user, order, replace_cart=True).json()
    assert [d["dish_id"] for d in body["left_out"]] == [second["id"]]


def test_nothing_safe_or_closed_leaves_the_cart_alone(make, db):  # noqa: F811
    user, (first, second) = make(), pair()
    order = ordered(user, second)
    user.add(first["id"])
    user.put("/api/profile", {"diet": "veg", "allergens": ["dairy"]})
    assert_error(again(user, order, replace_cart=True), "ALLERGEN_BLOCKED")
    user.put("/api/profile", {"diet": "nonveg", "allergens": []})
    set_row(db, Restaurant, second["restaurant_id"], is_open=False)
    assert_error(again(user, order, replace_cart=True), "RESTAURANT_CLOSED")
    assert [i["dish_id"] for i in user.cart()["items"]] == [first["id"]]
    user.put("/api/profile", {"city": "Pune"})
    set_row(db, Restaurant, second["restaurant_id"], is_open=True)
    assert_error(again(user, order, replace_cart=True), "INVALID_INPUT")


def test_a_full_cart_is_only_replaced_after_a_yes(make):  # noqa: F811
    user, (_, second) = make(), pair()
    order = ordered(user, second)
    other = find(where=lambda d: d["restaurant_id"] != second["restaurant_id"])
    user.add(other["id"], 3)
    assert_error(again(user, order), "CART_NOT_EMPTY")
    assert [(i["dish_id"], i["quantity"]) for i in user.cart()["items"]] == [(other["id"], 3)]
    cart = again(user, order, replace_cart=True).json()["cart"]
    assert [i["dish_id"] for i in cart["items"]] == [second["id"]]
    assert cart["restaurant"]["id"] == second["restaurant_id"]


def test_an_old_bill_is_worth_nothing_after_it(make):  # noqa: F811
    user, dishes = make(), pair()
    order = ordered(user, *dishes)
    user.add(dishes[0]["id"])
    bill = user.confirm()
    again(user, order, replace_cart=True)
    assert_error(user.place(bill), "CART_CHANGED")


def test_somebody_elses_order_does_not_exist(make):  # noqa: F811
    one, other = make(), make()
    order = ordered(one, find())
    assert_error(again(other, order), "NOT_FOUND")
    assert other.cart()["items"] == []
    assert one.post(f"/api/orders/{order['id']}/reorder", {"address": "x"}).status_code == 422
