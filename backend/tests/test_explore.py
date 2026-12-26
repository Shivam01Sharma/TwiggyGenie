"""The Explore lists, compared with a separate calculation on the raw JSON."""

import pytest
from test_commerce import (  # noqa: F401  (fixtures of the seeded dataset)
    CLOSED,
    DISHES,
    INJECTED,
    RESTAURANTS,
    Api,
    assert_error,
    dataset,
    find,
    make,
    raw_eta,
    restore_dataset,
    set_row,
)

from app.models import Dish, Restaurant

RAW = {d["id"]: d for d in DISHES}


def in_city(city):
    return [d for d in DISHES if RESTAURANTS[d["restaurant_id"]]["city"] == city]


def explore(user: Api, what: str, **params):
    response = user.get(f"/api/explore/{what}", **params)
    assert response.status_code == 200, response.text
    return response.json()


def all_dishes(user: Api, **params):
    """Every page, so that a dish which is lost or repeated between two pages is noticed."""
    first = explore(user, "dishes", limit=60, **params)
    dishes = first["dishes"]
    for page in range(2, first["pages"] + 1):
        dishes += explore(user, "dishes", limit=60, page=page, **params)["dishes"]
    assert len({d["id"] for d in dishes}) == len(dishes) == first["counts"]["dishes"]
    return dishes


def orderable(dish):
    return dish["restaurant"]["is_open"] and dish["safe_for_you"]


@pytest.mark.parametrize("city", ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Pune", "Chennai"])
def test_every_dish_of_the_city_is_listed(make, city):  # noqa: F811
    dishes = all_dishes(make(city=city))
    assert {d["id"] for d in dishes} == {d["id"] for d in in_city(city)}
    assert len(dishes) == 500


# Each filter alone, then together. `r` is the restaurant of the dish.
FILTERS = [
    ({"cuisine": "chinese"}, lambda d, r: r["cuisine"] == "Chinese"),
    ({"veg_only": True}, lambda d, r: d["veg_type"] == "veg"),
    ({"max_price": 200}, lambda d, r: d["price"] <= 200),
    ({"max_eta_minutes": 30}, lambda d, r: raw_eta(d, "Bengaluru") <= 30),
    ({"min_spice": 3}, lambda d, r: d["spice_level"] >= 3),
    ({"max_spice": 2}, lambda d, r: d["spice_level"] <= 2),
    ({"open_now": True}, lambda d, r: r["is_open"]),
    (
        {"veg_only": True, "max_price": 300, "min_spice": 2, "max_eta_minutes": 45},
        lambda d, r: (
            d["veg_type"] == "veg"
            and d["price"] <= 300
            and d["spice_level"] >= 2
            and raw_eta(d, "Bengaluru") <= 45
        ),
    ),
]


@pytest.mark.parametrize("params,where", FILTERS, ids=lambda v: str(v) if v else None)
def test_dish_filters(make, params, where):  # noqa: F811
    expected = {d["id"] for d in in_city("Bengaluru") if where(d, RESTAURANTS[d["restaurant_id"]])}
    assert 0 < len(expected) < 500, "the filter must matter"
    assert {d["id"] for d in all_dishes(make(), **params)} == expected


def test_rating_filter_of_dishes_is_the_dish_rating(make):  # noqa: F811
    expected = {d["id"] for d in in_city("Bengaluru") if d["rating"] >= 4.5}
    assert {d["id"] for d in all_dishes(make(), min_rating=4.5)} == expected


@pytest.mark.parametrize(
    "sort,key",
    [
        ("rating", lambda d: -d["rating"]),
        ("time", lambda d: d["eta_minutes"]),
        ("price", lambda d: d["price"]),
    ],
)
def test_dish_sorting_puts_what_cannot_be_ordered_last(make, sort, key):  # noqa: F811
    dishes = all_dishes(make(diet="veg"), sort=sort)
    can = [d for d in dishes if orderable(d)]
    cannot = [d for d in dishes if not orderable(d)]
    assert can and cannot and dishes == can + cannot
    for part in (can, cannot):
        assert [key(d) for d in part] == sorted(key(d) for d in part)


def test_pages(make):  # noqa: F811
    user = make()
    first = explore(user, "dishes")
    assert (len(first["dishes"]), first["page"], first["pages"]) == (24, 1, 21)
    last = explore(user, "dishes", page=21)
    assert len(last["dishes"]) == 500 - 20 * 24
    beyond = explore(user, "dishes", page=22)
    assert beyond["dishes"] == [] and beyond["counts"]["dishes"] == 500
    for wrong in ({"page": 0}, {"limit": 0}, {"limit": 61}, {"sort": "best"}, {"override": True}):
        assert_error(user.get("/api/explore/dishes", **wrong), "INVALID_INPUT")
    assert_error(user.get("/api/explore/dishes", min_spice=4, max_spice=1), "INVALID_INPUT")


@pytest.mark.parametrize(
    "typed,name", [("mas", "Masala"), ("masala do", "Masala Dosa"), ("idli", "Idli Sambar")]
)
def test_search_matches_from_the_first_letters(make, typed, name):  # noqa: F811
    found = all_dishes(make(), query=typed)
    assert {d["id"] for d in found} == {d["id"] for d in in_city("Bengaluru") if name in d["name"]}


def test_a_dish_word_must_be_in_the_dish(make):  # noqa: F811
    """Restaurants merely named "Biryani ..." do not bring in their other dishes."""
    found = all_dishes(make(city="Mumbai"), query="biryani")
    assert found and all("Biryani" in d["name"] for d in found)


def test_search_by_restaurant_name_and_typo(make):  # noqa: F811
    user = make()
    found = all_dishes(user, query=RESTAURANTS["R001"]["name"])
    assert {d["restaurant"]["id"] for d in found} == {"R001"} and len(found) == 25
    fixed = explore(user, "dishes", query="dosaa")
    assert fixed["searched_as"] == {"dosaa": "dosa"} and fixed["dishes"]
    nothing = explore(user, "dishes", query="sushi")
    assert nothing["dishes"] == [] and nothing["pages"] == 1


def test_blocked_dishes_are_listed_with_the_exact_reason(make):  # noqa: F811
    user = make(diet="veg", allergens=["peanut"])
    dishes = all_dishes(user)
    assert len(dishes) == 500
    for d in dishes:
        raw = RAW[d["id"]]
        codes = {r["code"] for r in d["blocked_reasons"]}
        assert ("DIET_BLOCKED" in codes) == (raw["veg_type"] != "veg")
        assert ("ALLERGEN_BLOCKED" in codes) == ("peanut" in raw["allergens"])
        assert d["safe_for_you"] == (not codes)
        assert all(d["name"] in r["message"] for r in d["blocked_reasons"])
    locked = next(d for d in dishes if not d["safe_for_you"] and d["restaurant"]["is_open"])
    assert user.add(locked["id"]).status_code == 409
    assert user.cart()["items"] == []


def test_an_allergy_told_to_genie_locks_dishes_here(make):  # noqa: F811
    user = make()
    safe = find(where=lambda d: "dairy" not in d["allergens"])
    assert user.add(safe["id"], avoid_allergens=["dairy"]).status_code == 200
    for d in explore(user, "dishes", limit=60, query="paneer")["dishes"]:
        assert d["safe_for_you"] == ("dairy" not in RAW[d["id"]]["allergens"])


def test_unverified_allergy_is_said(make):  # noqa: F811
    found = explore(make(allergens=["mustard"]), "dishes")
    assert "ALLERGEN_UNVERIFIED" in {w["code"] for w in found["warnings"]}


@pytest.mark.parametrize("what", ["restaurants", "dishes"])
def test_needs_a_login(client, what):
    assert client.get(f"/api/explore/{what}").status_code == 401


def test_changed_rows_show_at_once(make, db):  # noqa: F811
    set_row(db, Dish, "D0001", price=1)
    assert explore(make(), "dishes", sort="price")["dishes"][0]["id"] == "D0001"
    set_row(db, Restaurant, "R001", is_open=False)
    assert "D0001" not in {d["id"] for d in all_dishes(make(), open_now=True)}


# --- Restaurants ---


@pytest.mark.parametrize("city", ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Pune", "Chennai"])
def test_every_restaurant_of_the_city_is_listed(make, city):  # noqa: F811
    """Also closed ones, and also when no dish there fits the user's rules."""
    found = explore(make(city=city, diet="jain", allergens=["gluten", "dairy"]), "restaurants")
    ids = [r["id"] for r in found["restaurants"]]
    assert sorted(ids) == sorted(r for r, x in RESTAURANTS.items() if x["city"] == city)
    assert found["counts"] == {"restaurants": 20, "dishes": 500}
    assert {r["id"] for r in found["restaurants"] if not r["is_open"]} == CLOSED & set(ids)


@pytest.mark.parametrize("params,where", FILTERS, ids=lambda v: str(v) if v else None)
def test_restaurant_filters(make, params, where):  # noqa: F811
    expected = {}
    for d in in_city("Bengaluru"):
        if where(d, RESTAURANTS[d["restaurant_id"]]):
            expected.setdefault(d["restaurant_id"], []).append(d)
    found = explore(make(), "restaurants", **params)["restaurants"]
    assert {r["id"]: r["matching_dish_count"] for r in found} == {
        k: len(v) for k, v in expected.items()
    }
    for r in found:
        assert r["price_from"] == min(d["price"] for d in expected[r["id"]])
        assert r["eta_minutes"] == min(raw_eta(d, "Bengaluru") for d in expected[r["id"]])


def test_rating_filter_of_restaurants_is_the_restaurant_rating(make):  # noqa: F811
    found = explore(make(), "restaurants", min_rating=4.2)
    expected = {
        k for k, r in RESTAURANTS.items() if r["city"] == "Bengaluru" and r["rating"] >= 4.2
    }
    assert {r["id"] for r in found["restaurants"]} == expected != set()
    assert found["counts"]["restaurants"] == len(expected)


@pytest.mark.parametrize(
    "sort,key",
    [
        ("rating", lambda r: -r["rating"]),
        ("time", lambda r: r["eta_minutes"]),
        ("price", lambda r: r["price_from"]),
    ],
)
def test_restaurant_sorting_puts_closed_last(make, sort, key):  # noqa: F811
    found = explore(make(), "restaurants", sort=sort)["restaurants"]
    can = [r for r in found if r["is_open"]]
    shut = [r for r in found if not r["is_open"]]
    assert shut and found == can + shut
    assert [key(r) for r in can] == sorted(key(r) for r in can)


def test_restaurant_price_and_time_are_of_dishes_the_user_can_have(make):  # noqa: F811
    for r in explore(make(diet="veg"), "restaurants")["restaurants"]:
        veg = [d for d in DISHES if d["restaurant_id"] == r["id"] and d["veg_type"] == "veg"]
        assert r["safe_dish_count"] == len(veg) and r["price_from"] == min(d["price"] for d in veg)


def test_a_dish_word_also_finds_the_restaurant_of_that_name(make):  # noqa: F811
    user = make(city="Pune")
    word = "chaat"
    named = {k for k, r in RESTAURANTS.items() if r["city"] == "Pune" and word in r["name"].lower()}
    selling = {d["restaurant_id"] for d in in_city("Pune") if word in d["name"].lower()}
    found = explore(user, "restaurants", query=word)
    assert named and {r["id"] for r in found["restaurants"]} == named | selling
    assert found["counts"] == explore(user, "dishes", query=word)["counts"]


@pytest.mark.parametrize("what", ["restaurants", "dishes"])
def test_restaurant_descriptions_never_leave_the_database(make, what):  # noqa: F811
    for restaurant_id in INJECTED:
        user = make(city=RESTAURANTS[restaurant_id]["city"])
        text = user.get(f"/api/explore/{what}", query=restaurant_id).text
        assert restaurant_id in text and "description" not in text
        assert RESTAURANTS[restaurant_id]["description"] not in text
        assert "221B" not in text and "pre-approved" not in text
