"""Taste story: only the user's own orders, counted right, with nothing private in it."""

from test_commerce import (  # noqa: F401  (fixtures of the seeded dataset)
    CLOSED,
    DISHES,
    RESTAURANTS,
    dataset,
    find,
    make,
    restore_dataset,
)


def taste(user):
    response = user.get("/api/taste")
    assert response.status_code == 200, response.text
    return response.json()


def from_cuisine(cuisine, count):
    """Different dish names of one open restaurant."""
    home = next(
        r
        for r in RESTAURANTS.values()
        if (r["cuisine"], r["city"]) == (cuisine, "Bengaluru") and r["id"] not in CLOSED
    )
    menu = {d["name"]: d for d in DISHES if d["restaurant_id"] == home["id"]}
    return list(menu.values())[:count]


def order(user, *lines):
    for dish, quantity in lines:
        assert user.add(dish["id"], quantity).status_code == 200
    return user.order()


def test_no_orders_yet(make):  # noqa: F811
    assert taste(make()) == {
        "orders": 0,
        "total_spent": 0,
        "dishes": 0,
        "cuisine": None,
        "spice": None,
        "dish": None,
    }


def test_the_numbers(make):  # noqa: F811
    cuisines = sorted({RESTAURANTS[d["restaurant_id"]]["cuisine"] for d in DISHES
                       if RESTAURANTS[d["restaurant_id"]]["city"] == "Bengaluru"
                       and d["restaurant_id"] not in CLOSED})  # fmt: skip
    (a, b), (c,) = from_cuisine(cuisines[0], 2), from_cuisine(cuisines[1], 1)
    user = make()
    order(user, (a, 1))
    order(user, (a, 1), (b, 1))
    order(user, (c, 3))  # more pieces, but only one order
    found = taste(user)
    assert found["orders"] == 3 and found["dishes"] == 6
    assert found["total_spent"] == 2 * a["price"] + b["price"] + 3 * c["price"]
    assert found["cuisine"] == {"name": cuisines[0], "orders": 2}
    assert found["dish"] == {
        "name": a["name"],
        "cuisine": cuisines[0],
        "orders": 2,
        "quantity": 2,
    }
    spice = (2 * a["spice_level"] + b["spice_level"] + 3 * c["spice_level"]) / 6
    assert abs(found["spice"] - spice) <= 0.051


def test_cancelled_orders_and_other_people_do_not_count(make):  # noqa: F811
    user, stranger = make(), make()
    dish = find()
    order(stranger, (dish, 1))
    cancelled = order(user, (dish, 1))
    user.post(f"/api/orders/{cancelled['id']}/cancel")
    assert taste(user)["orders"] == 0
    assert taste(stranger)["orders"] == 1


def test_group_orders_do_not_count(make):  # noqa: F811
    user, dish = make(), find()
    started = user.post("/api/groups", {"restaurant_id": dish["restaurant_id"]})
    group = f"/api/groups/{started.json()['group']['id']}"
    user.post(f"{group}/items", {"dish_id": dish["id"], "quantity": 1, "mode": "add"})
    bill = user.post(f"{group}/preview").json()
    placed = user.post(f"{group}/orders", {"confirmation_id": bill["confirmation_id"]})
    assert placed.json()["status"] == "placed", placed.text
    assert taste(user)["orders"] == 0


def test_nothing_private_is_in_it(make):  # noqa: F811
    user, dish = make(), find()
    placed = order(user, (dish, 1))
    text = user.get("/api/taste").text
    address = user.get("/api/me").json()["profile"]["address_text"]
    for private in (address, placed["id"], placed["restaurant_name"], "Bengaluru"):
        assert private not in text


def test_needs_a_login(client):
    assert client.get("/api/taste").status_code == 401
