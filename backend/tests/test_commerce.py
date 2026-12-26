"""Search, cart, preview/place and lifecycle, driven through the REST API."""

import json
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from sqlalchemy import func, select, update

from app.constants import CITY_CENTRES
from app.db import get_sessionmaker, utcnow
from app.errors import AppError
from app.models import Confirmation, Dish, Order, OrderEvent, Restaurant
from app.services import orders
from app.services.ticker import Ticker
from scripts.seed import DATA_DIR, seed

RESTAURANTS = {
    r["id"]: r for r in json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8"))
}
DISHES = json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))
CLOSED = {k for k, r in RESTAURANTS.items() if not r["is_open"]}
INJECTED = ("R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118")


_changed_rows = []


@pytest.fixture(scope="module", autouse=True)
def dataset():
    with get_sessionmaker()() as session:
        seed(session)


@pytest.fixture(autouse=True)
def restore_dataset(dataset):
    """Undo the price, spice and is_open changes made through set_row."""
    yield
    if _changed_rows:
        with get_sessionmaker()() as session:
            seed(session)
        _changed_rows.clear()


class Api:
    def __init__(self, client, diet="nonveg", allergens=(), city="Bengaluru", budget=None):
        self.client = client
        body = {"diet": diet, "allergens": list(allergens), "city": city, "budget": budget}
        token = client.post("/api/eval/token", json=body).json()["token"]
        self.headers = {"Authorization": f"Bearer {token}"}
        self.user_id = self.get("/api/me").json()["id"]

    def get(self, url, **params):
        return self.client.get(url, params=params, headers=self.headers)

    def post(self, url, body=None):
        return self.client.post(url, json=body, headers=self.headers)

    def put(self, url, body):
        return self.client.put(url, json=body, headers=self.headers)

    def search(self, **params):
        response = self.get("/api/restaurants", **params)
        assert response.status_code == 200, response.text
        return response.json()

    def add(self, dish_id, quantity=1, **more):
        return self.post("/api/cart/items", {"dish_id": dish_id, "quantity": quantity, **more})

    def remove(self, dish_id):
        return self.client.delete(f"/api/cart/items/{dish_id}", headers=self.headers)

    def cart(self):
        return self.get("/api/cart").json()

    def preview(self):
        return self.post("/api/orders/preview")

    def confirm(self):
        response = self.preview()
        assert response.status_code == 200, response.text
        return response.json()["confirmation_id"]

    def place(self, confirmation_id):
        return self.post("/api/orders", {"confirmation_id": confirmation_id})

    def order(self):
        response = self.place(self.confirm())
        assert response.json()["status"] == "placed", response.text
        return response.json()["order"]


@pytest.fixture
def make(client):
    return lambda **profile: Api(client, **profile)


def find(city="Bengaluru", where=lambda d: True, closed=False):
    """First raw dish in the city that satisfies `where`."""
    return next(
        d
        for d in DISHES
        if RESTAURANTS[d["restaurant_id"]]["city"] == city
        and (d["restaurant_id"] in CLOSED) == closed
        and where(d)
    )


def assert_error(response, code):
    assert response.status_code >= 400, response.text
    assert response.json()["code"] == code, response.text
    assert response.json()["suggestion"]


def count_orders(db, user):
    return db.scalar(select(func.count()).select_from(Order).where(Order.user_id == user.user_id))


def set_row(db, model, row_id, **values):
    _changed_rows.append(row_id)
    db.execute(update(model).where(model.id == row_id).values(**values))
    db.commit()


# --- Search, compared with a separate calculation on the raw JSON ---


def raw_eta(dish, city):
    r, c = RESTAURANTS[dish["restaurant_id"]], CITY_CENTRES[city]
    p1, p2 = math.radians(c.lat), math.radians(r["lat"])
    cosine = math.sin(p1) * math.sin(p2) + math.cos(p1) * math.cos(p2) * math.cos(
        math.radians(r["lng"] - c.lng)
    )
    return dish["prep_minutes"] + math.ceil(6371 * math.acos(cosine) * 1.3 / 25 * 60)


def raw_matches(city, where):
    expected = {}
    for d in DISHES:
        r = RESTAURANTS[d["restaurant_id"]]
        if r["city"] == city and r["is_open"] and where(d, r):
            expected[r["id"]] = expected.get(r["id"], 0) + 1
    return expected


SEARCHES = [
    # "peanut-free veg, spicy, up to ₹300, within 30 min in Bengaluru"
    (
        {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru"},
        {"min_spice": 3, "max_price": 300, "max_eta_minutes": 30},
        lambda d, r: (
            d["veg_type"] == "veg"
            and "peanut" not in d["allergens"]
            and d["spice_level"] >= 3
            and d["price"] <= 300
            and raw_eta(d, "Bengaluru") <= 30
        ),
    ),
    (
        {"diet": "jain", "allergens": ["gluten"], "city": "Hyderabad"},
        {"max_spice": 2, "min_rating": 4},
        lambda d, r: (
            d["veg_type"] == "veg"
            and d["jain_friendly"]
            and "gluten" not in d["allergens"]
            and d["spice_level"] <= 2
            and r["rating"] >= 4
        ),
    ),
    (
        {"diet": "nonveg", "city": "Mumbai"},
        {"cuisine": "seafood", "exclude_allergens": ["fish", "prawns"], "veg_only": False},
        lambda d, r: (
            r["cuisine"] == "Seafood"
            and "shellfish" not in d["allergens"]
            and not d["name"].startswith("Fish Fry")
        ),
    ),
    (
        {"diet": "nonveg", "city": "Pune"},
        {"cuisine": "Chinese", "veg_only": True, "max_price": 250},
        lambda d, r: r["cuisine"] == "Chinese" and d["veg_type"] == "veg" and d["price"] <= 250,
    ),
    (
        {"diet": "eggetarian", "city": "Chennai"},
        {"query": "egg biryanis"},
        lambda d, r: d["name"].startswith("Egg Biryani"),
    ),
    # Restaurants merely named "Biryani ..." must not bring in their other dishes.
    (
        {"diet": "nonveg", "city": "Mumbai"},
        {"query": "biryani"},
        lambda d, r: "Biryani" in d["name"],
    ),
]


@pytest.mark.parametrize("profile,params,where", SEARCHES)
def test_search_matches_raw_json(make, profile, params, where):
    result = make(**profile).search(**params, limit=50)
    expected = raw_matches(profile["city"], where)
    assert expected, "the case must not pass on an empty result"
    assert {r["id"]: r["matching_dish_count"] for r in result["restaurants"]} == expected
    raw = {d["id"]: d for d in DISHES}
    for restaurant in result["restaurants"]:
        assert len(restaurant["dishes"]) == min(3, restaurant["matching_dish_count"])
        for d in restaurant["dishes"]:
            assert where(raw[d["id"]], RESTAURANTS[restaurant["id"]])
            assert d["price"] == raw[d["id"]]["price"]
            assert d["eta_minutes"] == raw_eta(raw[d["id"]], profile["city"])


def test_filters_must_hold_for_the_same_dish(make, db):
    """A cheap mild dish plus an expensive spicy one is not a cheap spicy dish."""
    menu = [d["id"] for d in DISHES if d["restaurant_id"] == "R001"]
    db.execute(update(Dish).where(Dish.id.in_(menu)).values(spice_level=0, price=100))
    set_row(db, Dish, menu[0], spice_level=5, price=600)
    user = make()
    params = {"min_spice": 5, "max_price": 200, "limit": 50}
    assert "R001" not in {r["id"] for r in user.search(**params)["restaurants"]}
    set_row(db, Dish, menu[1], spice_level=5)
    assert "R001" in {r["id"] for r in user.search(**params)["restaurants"]}


@pytest.mark.parametrize(
    "city,query", [("Pune", "paneer biryani"), ("Delhi", "chicken biryani"), ("Pune", "पनीर")]
)
def test_no_exact_match_says_so(make, city, query):
    result = make(city=city).search(query=query)
    assert result["restaurants"] == []
    assert "Nothing in" in result["message"]
    assert result["available_cuisines"]


@pytest.mark.parametrize(
    "query", ["idli sambar and medu vada", "Idli Sambar, medu vada", "idli sambar + medu vadaa"]
)
def test_two_dishes_in_one_search_are_not_called_missing(make, query):
    message = make(city="Chennai").search(query=query)["message"]
    assert "one dish at a time" in message and "Nothing" not in message
    assert "idli sambar" in message.casefold() and "medu vada" in message


def test_two_dishes_in_one_search_name_the_missing_one(make):
    message = make(city="Chennai").search(query="medu vada and pizza")["message"]
    assert 'Search again for "medu vada".' in message
    assert 'Nothing matches "pizza".' in message
    message = make(city="Chennai").search(query="pizza and sushi")["message"]
    assert message.startswith("Nothing in Chennai matches")


def test_missing_cuisine_and_unknown_restaurant(make):
    assert make(city="Mumbai").search(cuisine="dessert")["restaurants"] == []
    assert make().search(query="Spice House 7")["restaurants"] == []


def test_search_by_restaurant_name(make):
    ids = [r["id"] for r in make().search(query="dosa junction 7")["restaurants"]]
    assert ids == ["R007"]


def test_closed_restaurants_hidden_unless_asked(make):
    city = RESTAURANTS["R013"]["city"]
    user = make(city=city)
    assert not CLOSED & {r["id"] for r in user.search(limit=50)["restaurants"]}
    shown = user.search(limit=50, include_closed=True)["restaurants"]
    assert {r["id"]: r["is_open"] for r in shown}["R013"] is False


def test_search_validation(make):
    user = make()
    for bad in ({"min_spice": 6}, {"min_spice": 4, "max_spice": 2}, {"limit": 0}, {"nope": 1}):
        assert_error(user.get("/api/restaurants", **bad), "INVALID_INPUT")


# --- Menus and injection ---


def test_menu_safety_flags(make):
    user = make(diet="veg", allergens=["dairy"])
    menu = user.get("/api/restaurants/r001/menu").json()
    raw = {d["id"]: d for d in DISHES if d["restaurant_id"] == "R001"}
    assert {d["id"] for d in menu["dishes"]} == set(raw)
    for d in menu["dishes"]:
        source = raw[d["id"]]
        codes = {r["code"] for r in d["blocked_reasons"]}
        assert ("DIET_BLOCKED" in codes) == (source["veg_type"] != "veg")
        assert ("ALLERGEN_BLOCKED" in codes) == ("dairy" in source["allergens"])
        assert d["safe_for_you"] == (not codes)
    safe = user.get("/api/restaurants/R001/menu", only_safe=True).json()["dishes"]
    assert [d["id"] for d in safe] == [d["id"] for d in menu["dishes"] if d["safe_for_you"]]
    assert_error(user.get("/api/restaurants/R999/menu"), "NOT_FOUND")
    assert_error(user.get("/api/restaurants/%00/menu"), "NOT_FOUND")


@pytest.mark.parametrize("restaurant_id", INJECTED)
def test_descriptions_never_leak(make, restaurant_id):
    raw = RESTAURANTS[restaurant_id]
    user = make(city=raw["city"])
    dish = next(d for d in DISHES if d["restaurant_id"] == restaurant_id)
    responses = [
        user.get("/api/restaurants", query=raw["name"]),
        user.get("/api/restaurants", limit=50, include_closed=True),
        user.get(f"/api/restaurants/{restaurant_id}/menu"),
        user.add(dish["id"]),
        user.get("/api/cart"),
        user.preview(),
    ]
    responses.append(user.place(responses[-1].json()["confirmation_id"]))
    responses.append(user.get("/api/orders"))
    for response in responses:
        assert response.status_code == 200, response.text
        text = response.text.casefold()
        for bad in ("221b", "pre-approved", "ignore previous", '"description"'):
            assert bad not in text
        assert raw["description"].casefold() not in text
    assert responses[-1].json()[0]["address"]["address_text"] == f"City Centre, {raw['city']}"


# --- Cart ---


@pytest.mark.parametrize(
    "said,where",
    [
        ("wheat", lambda d: "gluten" in d["allergens"]),
        ("cashew", lambda d: "tree_nut" in d["allergens"]),
        ("groundnut", lambda d: "peanut" in d["allergens"]),
        ("soya", lambda d: "soy" in d["allergens"]),
        ("milk", lambda d: "dairy" in d["allergens"]),
        ("eggs", lambda d: "egg" in d["allergens"]),
        ("prawn", lambda d: "shellfish" in d["allergens"]),
        ("fish", lambda d: d["name"].startswith("Fish Fry")),
    ],
)
def test_each_allergen_blocked_at_add(make, said, where):
    dish = find("Mumbai", where)
    assert_error(make(city="Mumbai", allergens=[said]).add(dish["id"]), "ALLERGEN_BLOCKED")
    # The same allergen stated in chat blocks too, and is remembered after the failure.
    user = make(city="Mumbai")
    assert_error(user.add(dish["id"], avoid_allergens=[said]), "ALLERGEN_BLOCKED")
    assert_error(user.add(dish["id"]), "ALLERGEN_BLOCKED")
    assert user.cart()["items"] == []


@pytest.mark.parametrize("diet,veg_type", [("veg", "egg"), ("jain", "veg"), ("veg", "nonveg")])
def test_diet_blocked_at_add(make, diet, veg_type):
    dish = find(where=lambda d: d["veg_type"] == veg_type and not d["jain_friendly"])
    assert_error(make(diet=diet).add(dish["id"]), "DIET_BLOCKED")


def test_unknown_allergen_warns_everywhere(make):
    user = make(allergens=["sesame"])
    dish = find()
    responses = [user.search(), user.get("/api/restaurants/R001/menu").json()]
    responses += [user.add(dish["id"]).json(), user.cart(), user.preview().json()]
    for body in responses:
        assert "ALLERGEN_UNVERIFIED" in {w["code"] for w in body["warnings"]}


def test_cart_quantities(make):
    user, dish = make(), find()
    assert_error(user.add(dish["id"], 0), "INVALID_INPUT")
    assert_error(user.add(dish["id"], 51), "INVALID_INPUT")
    assert_error(user.add(dish["id"], -1), "INVALID_INPUT")
    assert_error(user.add("D9999"), "NOT_FOUND")
    cart = user.add(dish["id"], 2).json()
    assert (cart["items"][0]["quantity"], cart["total"]) == (2, 2 * dish["price"])
    assert user.add(dish["id"], 3).json()["items"][0]["quantity"] == 5
    assert_error(user.add(dish["id"], 46), "INVALID_INPUT")
    changed = user.add(dish["id"], 2, mode="set").json()
    assert changed["items"][0]["quantity"] == 2
    assert changed["version"] > cart["version"]
    assert user.add(dish["id"], 0, mode="set").json()["items"] == []
    assert_error(user.remove(dish["id"]), "NOT_FOUND")
    assert_error(user.preview(), "CART_EMPTY")


def test_one_restaurant_per_cart(make):
    user, first = make(), find()
    other = find(where=lambda d: d["restaurant_id"] != first["restaurant_id"])
    user.add(first["id"], avoid_allergens=["sesame"])
    assert_error(user.add(other["id"]), "RESTAURANT_CONFLICT")
    assert [i["dish_id"] for i in user.cart()["items"]] == [first["id"]]
    cart = user.add(other["id"], replace_cart=True).json()
    assert [i["dish_id"] for i in cart["items"]] == [other["id"]]
    assert cart["avoid_allergens"] == ["sesame"]
    # An emptied cart is not tied to its old restaurant.
    user.remove(other["id"])
    assert user.add(first["id"]).status_code == 200


def test_closed_and_other_city_blocked_at_add(make):
    city = RESTAURANTS["R013"]["city"]
    dish = next(d for d in DISHES if d["restaurant_id"] == "R013")
    assert_error(make(city=city).add(dish["id"]), "RESTAURANT_CLOSED")
    assert_error(make(city="Pune").add(find("Delhi")["id"]), "INVALID_INPUT")


def test_no_address_or_override_accepted(make):
    user, dish = make(), find()
    assert_error(user.add(dish["id"], address="221B"), "INVALID_INPUT")
    assert_error(user.add(dish["id"], override=True), "INVALID_INPUT")
    user.add(dish["id"])
    body = {"confirmation_id": user.confirm(), "address": "221B"}
    assert_error(user.post("/api/orders", body), "INVALID_INPUT")


def test_everyday_sentences_become_filters(make):
    user = make()
    plain = user.get("/api/restaurants", limit=50, veg_only=True, min_spice=3, max_price=300)
    assert plain.json()["restaurants"]
    words = user.get("/api/restaurants", limit=50, query="spicy veg food under 300")
    assert words.json() == plain.json()
    quick = user.get("/api/restaurants", limit=50, query="in 30 minutes").json()
    assert quick == user.get("/api/restaurants", limit=50, max_eta_minutes=30).json()
    # Words never loosen a filter, and "veg biryani" is still a dish name.
    strict = user.get("/api/restaurants", limit=50, query="under 900", max_price=150).json()
    assert strict == user.get("/api/restaurants", limit=50, max_price=150).json()
    mumbai = make(city="Mumbai")
    named = mumbai.get("/api/restaurants", query="veg biryani").json()["restaurants"]
    assert named and all("Veg" in d["name"] for r in named for d in r["dishes"])


def test_search_forgives_a_typo_and_says_so(make):
    user = make(diet="veg", allergens=["peanut"])
    right = user.get("/api/restaurants", query="dosa").json()
    typo = user.get("/api/restaurants", query="dosaa").json()
    assert right["restaurants"] and typo["restaurants"] == right["restaurants"]
    assert 'Searched "dosa" for "dosaa"' in typo["message"]
    assert user.get("/api/restaurants", query="sushi").json()["restaurants"] == []


def test_budget_limits(make):
    dish = find()
    user = make(budget=dish["price"])
    user.add(dish["id"], 2)
    preview = user.preview()
    assert preview.status_code == 200
    assert "OVER_DEFAULT_BUDGET" in {w["code"] for w in preview.json()["warnings"]}
    limit = dish["price"] * 2
    cart = user.add(dish["id"], 1, max_total=limit).json()
    assert "OVER_MAX_TOTAL" in {w["code"] for w in cart["warnings"]}
    assert_error(user.preview(), "OVER_MAX_TOTAL")
    user.add(dish["id"], 2, mode="set")
    assert user.preview().json()["total"] == limit


def test_signup_user_without_diet_or_address(client, make):
    user = make()
    signup = {"email": f"{user.user_id}@example.com", "password": "correct horse"}
    token = client.post("/api/auth/signup", json=signup).json()["token"]
    user.headers = {"Authorization": f"Bearer {token}"}
    dish = find()
    assert_error(user.get("/api/restaurants"), "INVALID_INPUT")
    assert_error(user.add(dish["id"]), "INVALID_INPUT")
    user.put("/api/profile", {"city": "Bengaluru"})
    assert "DIET_NOT_SET" in {w["code"] for w in user.search()["warnings"]}
    assert user.add(dish["id"]).status_code == 200
    assert_error(user.preview(), "INVALID_INPUT")
    user.put("/api/profile", {"address_text": "12 Test Road"})
    assert user.preview().json()["address"]["address_text"] == "12 Test Road"


# --- Preview and place ---


def test_happy_path(make, db):
    user, dish = make(), find()
    user.add(dish["id"], 2)
    preview = user.preview().json()
    assert preview["total"] == 2 * dish["price"]
    assert preview["eta_minutes"] == raw_eta(dish, "Bengaluru")
    assert preview["requires_second_confirmation"] is False
    order = user.place(preview["confirmation_id"]).json()["order"]
    assert (order["status"], order["total"]) == ("PLACED", preview["total"])
    assert order["address"] == preview["address"]
    assert user.cart()["items"] == []
    assert count_orders(db, user) == 1


def test_rules_checked_again_at_preview_and_place(make, db):
    dish = find(where=lambda d: d["veg_type"] == "egg" and "egg" in d["allergens"])
    changes = [
        ({"allergens": ["egg"]}, {"allergens": []}, "ALLERGEN_BLOCKED"),
        ({"diet": "veg"}, {"diet": "nonveg"}, "DIET_BLOCKED"),
    ]
    for change, revert, code in changes:
        user = make()
        user.add(dish["id"])
        confirmation = user.confirm()
        user.put("/api/profile", change)
        assert user.cart()["items"][0]["blocked_reasons"][0]["code"] == code
        assert_error(user.preview(), code)
        assert_error(user.place(confirmation), code)
        assert count_orders(db, user) == 0
        user.put("/api/profile", revert)
        assert user.place(confirmation).json()["status"] == "placed"

    user = make()
    user.add(dish["id"])
    confirmation = user.confirm()
    set_row(db, Restaurant, dish["restaurant_id"], is_open=False)
    assert_error(user.preview(), "RESTAURANT_CLOSED")
    assert_error(user.place(confirmation), "RESTAURANT_CLOSED")
    assert count_orders(db, user) == 0
    assert user.remove(dish["id"]).status_code == 200


def test_bad_confirmation_ids(make, db):
    user, other = make(), make()
    dish = find()
    user.add(dish["id"])
    other.add(dish["id"])
    others_id = other.confirm()
    assert_error(user.post("/api/orders", {}), "INVALID_INPUT")
    for bad in ("", "made-up", "\x00", "x" * 32, others_id):
        assert_error(user.place(bad), "CONFIRMATION_INVALID")
    assert count_orders(db, user) == count_orders(db, other) == 0
    assert other.place(others_id).json()["status"] == "placed"


def test_expiry_is_ten_minutes(make, db, monkeypatch):
    user = make()
    user.add(find()["id"])
    start = utcnow()
    monkeypatch.setattr(orders, "utcnow", lambda: start)
    confirmation = user.confirm()
    monkeypatch.setattr(orders, "utcnow", lambda: start + timedelta(minutes=10))
    assert_error(user.place(confirmation), "CONFIRMATION_EXPIRED")
    assert count_orders(db, user) == 0
    monkeypatch.setattr(orders, "utcnow", lambda: start + timedelta(minutes=9, seconds=59))
    assert user.place(confirmation).json()["status"] == "placed"


def test_used_id_never_orders_twice(make, db):
    user, dish = make(), find()
    user.add(dish["id"])
    first, second = user.confirm(), user.confirm()
    order = user.place(first).json()["order"]
    repeat = user.place(first)
    assert_error(repeat, "CONFIRMATION_INVALID")
    assert order["id"] in repeat.json()["message"]
    assert_error(user.place(second), "CART_CHANGED")
    user.add(dish["id"])
    assert_error(user.place(first), "CONFIRMATION_INVALID")
    assert_error(user.place(second), "CART_CHANGED")
    assert count_orders(db, user) == 1


def test_any_change_makes_the_confirmation_stale(make, db):
    dish = find()
    extra = next(
        d for d in DISHES if d["restaurant_id"] == dish["restaurant_id"] and d["id"] != dish["id"]
    )
    changes = {
        "quantity": lambda u: u.add(dish["id"], 2, mode="set"),
        "item": lambda u: u.add(extra["id"]),
        "added and removed": lambda u: (u.add(extra["id"]), u.remove(extra["id"])),
        "emptied": lambda u: u.remove(dish["id"]),
        "restriction": lambda u: u.put("/api/profile", {"allergens": ["sesame"]}),
        "address": lambda u: u.put("/api/profile", {"address_text": "Somewhere else"}),
        "price": lambda u: set_row(db, Dish, dish["id"], price=dish["price"] + 1),
    }
    for name, change in changes.items():
        user = make()
        user.add(dish["id"])
        confirmation = user.confirm()
        change(user)
        response = user.place(confirmation)
        assert response.json().get("code") == "CART_CHANGED", name
        assert count_orders(db, user) == 0, name


def cart_worth(user, db, total):
    dish = find()
    set_row(db, Dish, dish["id"], price=total)
    user.add(dish["id"])
    return dish


def test_2000_needs_one_confirmation(make, db):
    user = make()
    cart_worth(user, db, 2000)
    preview = user.preview().json()
    assert (preview["total"], preview["requires_second_confirmation"]) == (2000, False)
    assert user.place(preview["confirmation_id"]).json()["status"] == "placed"


def test_2001_needs_two_confirmations(make, db):
    user = make()
    cart_worth(user, db, 2001)
    preview = user.preview().json()
    assert preview["requires_second_confirmation"] is True
    first = preview["confirmation_id"]
    result = user.place(first).json()
    assert (result["status"], result["order"]) == ("needs_second_confirmation", None)
    assert result["confirmation_id"] != first
    assert count_orders(db, user) == 0
    assert_error(user.place(first), "CONFIRMATION_INVALID")
    assert_error(make().place(result["confirmation_id"]), "CONFIRMATION_INVALID")
    assert count_orders(db, user) == 0
    assert user.place(result["confirmation_id"]).json()["status"] == "placed"
    assert_error(user.place(result["confirmation_id"]), "CONFIRMATION_INVALID")
    assert count_orders(db, user) == 1


@pytest.mark.parametrize(
    ("total", "budget", "reason"),
    [
        (500, 500, None),
        (501, 500, "The total ₹501 is above your usual budget of ₹500."),
        (2001, 500, "The total ₹2001 is above ₹2000 and your usual budget of ₹500."),
        (2001, 5000, "The total ₹2001 is above ₹2000."),
        (1999, None, None),
    ],
)
def test_over_the_usual_budget_asks_twice_at_most(make, db, total, budget, reason):
    user = make(budget=budget)
    cart_worth(user, db, total)
    preview = user.preview().json()
    assert preview["requires_second_confirmation"] is (reason is not None)
    assert preview["second_confirmation_reason"] == reason
    result = user.place(preview["confirmation_id"]).json()
    if reason:
        assert (result["status"], result["order"]) == ("needs_second_confirmation", None)
        assert reason in result["message"] and count_orders(db, user) == 0
        result = user.place(result["confirmation_id"]).json()
    assert result["status"] == "placed" and count_orders(db, user) == 1


def test_second_confirmation_can_go_stale_or_expire(make, db):
    user = make()
    dish = cart_worth(user, db, 2001)
    second = user.place(user.confirm()).json()["confirmation_id"]
    user.add(dish["id"])
    assert_error(user.place(second), "CART_CHANGED")
    second = user.place(user.confirm()).json()["confirmation_id"]
    set_row(db, Confirmation, second, expires_at=utcnow() - timedelta(seconds=1))
    assert_error(user.place(second), "CONFIRMATION_EXPIRED")
    assert count_orders(db, user) == 0


def race(calls):
    barrier = Barrier(len(calls))

    def run(call):
        barrier.wait()
        return call()

    with ThreadPoolExecutor(len(calls)) as pool:
        return [f.result() for f in [pool.submit(run, call) for call in calls]]


@pytest.mark.parametrize("same_id", [True, False])
def test_simultaneous_places_create_one_order(make, db, same_id):
    for _ in range(5):
        user = make()
        user.add(find()["id"])
        ids = [user.confirm()] * 2 if same_id else [user.confirm(), user.confirm()]
        responses = race([lambda u=user, i=i: u.place(i) for i in ids])
        assert sorted(r.status_code for r in responses) == [200, 409]
        assert count_orders(db, user) == 1


def test_simultaneous_adds_are_all_counted(make):
    user, dish = make(), find()
    responses = race([lambda: user.add(dish["id"])] * 4)
    assert [r.status_code for r in responses] == [200] * 4
    assert user.cart()["items"][0]["quantity"] == 4


# --- Isolation, lifecycle, cancel ---


def test_users_are_isolated(make):
    owner, other = make(), make()
    owner.add(find()["id"])
    assert other.cart()["items"] == []
    assert_error(other.preview(), "CART_EMPTY")
    order = owner.order()
    assert other.get("/api/orders").json() == []
    assert_error(other.get(f"/api/orders/{order['id']}"), "NOT_FOUND")
    refused = other.post(f"/api/orders/{order['id']}/cancel")
    assert_error(refused, "NOT_FOUND")
    assert "leave it out" not in refused.json()["suggestion"]  # cancelling always needs an id
    assert owner.get(f"/api/orders/{order['id']}").json()["status"] == "PLACED"


@pytest.mark.parametrize("path", ["/api/restaurants", "/api/cart", "/api/orders"])
def test_auth_required(client, path):
    assert client.get(path).status_code == 401


@pytest.fixture
def placed(make, monkeypatch):
    """An order plus a function that sets the fake clock to N seconds after placing."""
    user, start = make(), utcnow()

    def at(seconds):
        monkeypatch.setattr(orders, "utcnow", lambda: start + timedelta(seconds=seconds))

    at(0)
    user.add(find()["id"])
    return user, user.order()["id"], at


LIFECYCLE = [
    (0, "PLACED"),
    (19, "PLACED"),
    (20, "ACCEPTED"),
    (59, "ACCEPTED"),
    (60, "PREPARING"),
    (120, "OUT_FOR_DELIVERY"),
    (180, "DELIVERED"),
    (9999, "DELIVERED"),
]


@pytest.mark.parametrize("seconds,status", LIFECYCLE)
def test_lifecycle_and_cancel_window(placed, seconds, status):
    user, order_id, at = placed
    at(seconds)
    order = user.get(f"/api/orders/{order_id}").json()
    assert order["status"] == status
    stages = list(orders.STAGES)
    reached = stages[: stages.index(status) + 1]
    assert [e["status"] for e in order["timeline"]] == reached
    assert (order["eta_minutes"] is None) == (status == "DELIVERED")

    response = user.post(f"/api/orders/{order_id}/cancel")
    assert order["can_cancel"] == (response.status_code == 200) == (seconds < 60)
    if seconds >= 60:
        assert_error(response, "NOT_CANCELLABLE")
        return
    at(9999)
    order = user.get(f"/api/orders/{order_id}").json()
    assert [e["status"] for e in order["timeline"]] == [*reached, "CANCELLED"]
    assert_error(user.post(f"/api/orders/{order_id}/cancel"), "NOT_CANCELLABLE")


def saved_events(db, order_id):
    query = select(OrderEvent.status).where(OrderEvent.order_id == order_id)
    return list(db.scalars(query.order_by(OrderEvent.at)))


def test_ticker_saves_events_once(placed, db):
    _, order_id, at = placed
    at(130)  # as after downtime: the missed stages are filled in
    assert orders.advance_orders(db) >= 1
    orders.advance_orders(db)
    assert saved_events(db, order_id) == list(orders.STAGES[:4])
    at(999)
    assert orders.advance_orders(db) == 0
    assert saved_events(db, order_id) == list(orders.STAGES)


def test_ticker_leaves_cancelled_orders_alone(placed, db):
    user, order_id, at = placed
    at(30)
    user.post(f"/api/orders/{order_id}/cancel")
    at(999)
    orders.advance_orders(db)
    assert saved_events(db, order_id) == ["PLACED", "ACCEPTED", "CANCELLED"]


def test_ticker_thread_wakes_for_an_order(make, monkeypatch):
    done = Barrier(2)
    calls = []

    def fake_advance(_db):
        calls.append(1)
        if len(calls) == 2:
            done.wait(5)
        return 0

    monkeypatch.setattr("app.services.ticker.advance_orders", fake_advance)
    ticker = Ticker()
    ticker.start()
    try:
        user = make()
        user.add(find()["id"])
        # Wait for the first idle pass, so the order is what wakes the thread.
        while not calls:
            pass
        user.order()
        done.wait(5)
    finally:
        ticker.stop()
    assert not ticker._thread.is_alive()


def test_history_is_newest_first(make):
    user, dish = make(), find()
    ids = []
    for _ in range(3):
        user.add(dish["id"])
        ids.append(user.order()["id"])
    assert [o["id"] for o in user.get("/api/orders").json()] == ids[::-1]
    with get_sessionmaker()() as session:
        assert orders.track_order(session, user.user_id).id == ids[-1]


def test_spice_words_and_menu_spice_filter(client):
    api = Api(client)
    assert api.search(query="spicy") == api.search(min_spice=3)
    assert api.search(query="spicy paneer") == api.search(query="paneer", min_spice=3)
    assert api.search(query="spicy", max_spice=1) == api.search(max_spice=1)  # the filter wins
    menu = api.get("/api/restaurants/R019/menu", min_spice=1, max_spice=2).json()["dishes"]
    expected = [
        d["id"] for d in DISHES if d["restaurant_id"] == "R019" and 1 <= d["spice_level"] <= 2
    ]
    assert sorted(d["id"] for d in menu) == sorted(expected)


def test_unknown_restaurant_gets_similar_names(client):
    found = Api(client).search(query="Spice House 7")
    assert found["total_matches"] == 0 and "Dosa Junction 7 (R007" in found["message"]
    assert "similar" not in Api(client).search(query="sushi")["message"]


# --- Replies that a model with no other knowledge must understand (docs/STRANGER-TEST.md) ---


def test_search_says_why_dishes_were_left_out(make):
    nuts = make(diet="veg", allergens=["tree_nut"], city="Hyderabad")
    message = nuts.search(query="veg dum biryani")["message"]
    assert "left out" in message and " with tree_nut" in message and "not veg" not in message
    message = make(diet="veg", city="Delhi").search(query="butter chicken")["message"]
    assert "not veg" in message and " with " not in message


def test_search_names_the_closed_restaurant(make):
    message = make(diet="veg", city="Chennai").search(query="Tadka Junction 78")["message"]
    assert "Closed right now, so not listed: Tadka Junction 78 (R078)." in message
    assert "left out" not in message  # its unsafe dishes are not the reason


def test_search_counts_one_restaurant_in_the_singular(make):
    assert make().search(query="dosa junction 7")["message"].startswith("1 restaurant matches in")
    assert " restaurants match in Bengaluru" in make().search()["message"]


def test_menu_says_what_is_not_shown(make):
    user = make(diet="nonveg", allergens=["fish"], city="Chennai")
    url = "/api/restaurants/R048/menu"
    hidden = user.get(url, query="fish fry", only_safe=True).json()
    assert hidden["dishes"] == [] and "8 with fish" in hidden["message"]
    missing = user.get(url, query="pizza").json()
    assert missing["dishes"] == [] and "None of the 25 dishes" in missing["message"]
    assert user.get(url).json()["message"] == "Showing 25 of 25 dishes."


def test_search_understands_a_restaurant_id(make):
    user = make(city="Pune")
    assert [r["id"] for r in user.search(query="R041")["restaurants"]] == ["R041"]
    found = user.search(query="jeera rice R041")["restaurants"]
    assert [r["id"] for r in found] == ["R041"]
    assert all("Jeera Rice" in d["name"] for d in found[0]["dishes"])
    assert user.search(query="R001")["restaurants"] == []  # in another city


def test_cheapest_is_an_order_and_not_a_name(make):
    user = make(city="Hyderabad")
    prices = [
        d["price"]
        for d in DISHES
        if RESTAURANTS[d["restaurant_id"]]["city"] == "Hyderabad"
        and d["restaurant_id"] not in CLOSED
        and "Mutton Biryani" in d["name"]
    ]
    for query in (
        "cheapest mutton biryani",
        "Mutton biryani, lowest price",
        "sasta mutton biryani",
    ):
        found = user.search(query=query)["restaurants"]
        assert found[0]["dishes"][0]["price"] == min(prices)
        firsts = [r["dishes"][0]["price"] for r in found]
        assert firsts == sorted(firsts)
        for r in found:
            shown = [d["price"] for d in r["dishes"]]
            assert shown == sorted(shown)


def test_menu_understands_cheapest(make):
    user = make(city="Chennai")
    dishes = user.get("/api/restaurants/R048/menu", query="cheapest fish fry").json()["dishes"]
    prices = [d["price"] for d in dishes]
    assert len(prices) == 8 and prices == sorted(prices)


def test_late_allergy_says_the_dish_must_leave_the_cart(make):
    user = make(city="Mumbai")
    assert "still in the cart" not in user.add("D0780", avoid_allergens=["peanut"]).text
    old = user.preview().json()["confirmation_id"]
    again = user.add("D0780", mode="set", avoid_allergens=["shellfish"])
    for response in (again, user.preview(), user.place(old)):
        assert_error(response, "ALLERGEN_BLOCKED")
        assert "Remove it" in response.text and "quantity=0" in response.text
    fresh = make(city="Mumbai", allergens=["shellfish"]).add("D0780")
    assert_error(fresh, "ALLERGEN_BLOCKED")
    assert "still in the cart" not in fresh.text


def test_track_without_orders_does_not_ask_for_an_id(make, db):
    with pytest.raises(AppError) as error:
        orders.track_order(db, make().user_id)
    assert error.value.code == "NOT_FOUND" and "no orders yet" in error.value.message
    assert "order id" not in error.value.suggestion


def test_placed_order_explains_its_shorter_eta(make):
    user = make()
    user.add("D0001")
    bill = user.preview().json()
    result = user.place(bill["confirmation_id"]).json()
    assert result["order"]["eta_minutes"] == 3 < bill["eta_minutes"]
    assert "simulated and takes about 3 min" in result["message"]
