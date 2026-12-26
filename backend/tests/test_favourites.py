"""Hearts: private to one user, and checked again at every look."""

import pytest
from sqlalchemy import func, select
from test_commerce import (  # noqa: F401  (fixtures of the seeded dataset)
    CLOSED,
    RESTAURANTS,
    assert_error,
    dataset,
    find,
    make,
    restore_dataset,
    set_row,
)

from app.models import Favourite, Restaurant
from app.services import favourites


def like(user, kind, item_id):
    response = user.put(f"/api/favourites/{kind}/{item_id}", None)
    assert response.status_code == 200, response.text
    return response.json()


def unlike(user, kind, item_id):
    return user.client.delete(f"/api/favourites/{kind}/{item_id}", headers=user.headers)


def mine(user):
    response = user.get("/api/favourites")
    assert response.status_code == 200, response.text
    return response.json()


def codes(item):
    return {p["code"] for p in item["problems"]}


def test_add_list_and_remove(make, db):  # noqa: F811
    user, dish = make(), find()
    for _ in range(2):  # a second click changes nothing
        ids = like(user, "dishes", dish["id"].lower())
    assert ids == {"dish_ids": [dish["id"]], "restaurant_ids": []}
    like(user, "restaurants", dish["restaurant_id"])
    rows = select(func.count()).select_from(Favourite).where(Favourite.user_id == user.user_id)
    assert db.scalar(rows) == 2

    found = mine(user)
    assert [(d["id"], d["price"], d["can_order_now"]) for d in found["dishes"]] == [
        (dish["id"], dish["price"], True)
    ]
    assert [(r["id"], r["can_order_now"]) for r in found["restaurants"]] == [
        (dish["restaurant_id"], True)
    ]
    for _ in range(2):
        assert unlike(user, "dishes", dish["id"]).json()["dish_ids"] == []
    assert mine(user)["dishes"] == []


def test_users_never_see_or_change_each_others_favourites(make):  # noqa: F811
    one, other, dish = make(), make(), find()
    like(one, "dishes", dish["id"])
    like(one, "restaurants", dish["restaurant_id"])
    assert other.get("/api/favourites/ids").json() == {"dish_ids": [], "restaurant_ids": []}
    assert mine(other)["dishes"] == mine(other)["restaurants"] == []
    unlike(other, "dishes", dish["id"])
    unlike(other, "restaurants", dish["restaurant_id"])
    assert one.get("/api/favourites/ids").json() == {
        "dish_ids": [dish["id"]],
        "restaurant_ids": [dish["restaurant_id"]],
    }


def test_a_changed_diet_or_allergy_locks_an_old_favourite(make):  # noqa: F811
    user = make()
    dish = find(where=lambda d: d["veg_type"] == "nonveg" and "dairy" in d["allergens"])
    like(user, "dishes", dish["id"])
    assert mine(user)["dishes"][0]["can_order_now"]
    user.put("/api/profile", {"diet": "veg", "allergens": ["dairy"]})
    locked = mine(user)["dishes"][0]
    assert not locked["can_order_now"] and not locked["safe_for_you"]
    assert codes(locked) == {"DIET_BLOCKED", "ALLERGEN_BLOCKED"}
    assert_error(user.add(dish["id"]), "ALLERGEN_BLOCKED")


def test_a_closed_favourite_says_so_and_cannot_be_ordered(make, db):  # noqa: F811
    user, dish = make(), find()
    like(user, "dishes", dish["id"])
    like(user, "restaurants", dish["restaurant_id"])
    set_row(db, Restaurant, dish["restaurant_id"], is_open=False)
    found = mine(user)
    for item in (found["dishes"][0], found["restaurants"][0]):
        assert codes(item) == {"RESTAURANT_CLOSED"} and not item["can_order_now"]
    assert_error(user.add(dish["id"]), "RESTAURANT_CLOSED")
    set_row(db, Restaurant, dish["restaurant_id"], is_open=True)
    assert mine(user)["dishes"][0]["can_order_now"]


def test_what_can_be_ordered_comes_first(make):  # noqa: F811
    user, open_dish = make(), find()
    closed = next(r for r in CLOSED if RESTAURANTS[r]["city"] == "Bengaluru")
    like(user, "restaurants", open_dish["restaurant_id"])
    like(user, "restaurants", closed)
    assert [r["id"] for r in mine(user)["restaurants"]] == [open_dish["restaurant_id"], closed]


def test_after_moving_an_old_favourite_is_too_far(make):  # noqa: F811
    user, dish = make(), find()
    like(user, "dishes", dish["id"])
    like(user, "restaurants", dish["restaurant_id"])
    user.put("/api/profile", {"city": "Pune"})
    found = mine(user)
    assert codes(found["dishes"][0]) == codes(found["restaurants"][0]) == {"OUT_OF_AREA"}
    assert found["dishes"][0]["eta_minutes"] is None


def test_the_untrusted_description_is_not_shown(make):  # noqa: F811
    user = make(city=RESTAURANTS["R007"]["city"])
    like(user, "restaurants", "R007")
    assert RESTAURANTS["R007"]["description"] not in user.get("/api/favourites").text


def test_wrong_ids_and_too_many(make, monkeypatch):  # noqa: F811
    user = make()
    for kind, item_id in (("dishes", "D9999"), ("dishes", "R001"), ("restaurants", "D0001")):
        assert_error(user.put(f"/api/favourites/{kind}/{item_id}", None), "NOT_FOUND")
    assert user.put("/api/favourites/orders/D0001", None).status_code == 422
    monkeypatch.setattr(favourites, "MAX_FAVOURITES", 1)
    like(user, "dishes", "D0001")
    like(user, "dishes", "D0001")
    assert_error(user.put("/api/favourites/dishes/D0002", None), "INVALID_INPUT")


@pytest.mark.parametrize("path", ["favourites", "favourites/ids"])
def test_needs_a_login(client, path):
    assert client.get(f"/api/{path}").status_code == 401
