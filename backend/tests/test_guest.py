"""Guest accounts: no email, a chosen city, diet and allergies, and the same rules as everyone."""

from datetime import datetime, timedelta
from uuid import uuid4

import pytest

from app.db import get_sessionmaker, utcnow
from app.errors import AppError
from app.services.orders import order_transaction
from app.services.rate_limit import guest_by_ip, guest_total
from scripts.seed import seed

GUEST = {"city": "Pune", "diet": "veg", "allergens": ["peanuts"]}


@pytest.fixture(scope="module", autouse=True)
def dataset():
    with get_sessionmaker()() as session:
        seed(session)


def start(client, **changes):
    response = client.post("/api/auth/guest", json=GUEST | changes)
    assert response.status_code == 201, response.text
    client.headers["Authorization"] = f"Bearer {response.json()['token']}"
    return response.json()


def test_a_guest_has_the_chosen_profile(client):
    session = start(client)
    left = datetime.fromisoformat(session["expires_at"]) - utcnow()
    assert timedelta(hours=23) < left <= timedelta(days=1)
    me = client.get("/api/me").json()
    assert (me["is_guest"], me["is_eval"], me["email"]) == (True, False, None)
    profile = me["profile"]
    assert (profile["city"], profile["diet"]) == ("Pune", "veg")
    assert profile["allergens"] == ["peanut"]
    assert profile["address_text"] == "City Centre, Pune"


def fill_cart(client) -> str:
    dish = client.get("/api/restaurants").json()["restaurants"][0]["dishes"][0]
    assert client.post("/api/cart/items", json={"dish_id": dish["id"]}).status_code == 200
    return dish["id"]


def place(client):
    bill = client.post("/api/orders/preview").json()["confirmation_id"]
    return client.post("/api/orders", json={"confirmation_id": bill})


def new_account(client, **profile) -> dict[str, str]:
    """An account made elsewhere, so without the visit that the client is in."""
    who = {"email": f"{uuid4().hex}@example.com", "password": "correct horse"}
    made = client.post("/api/auth/signup", json=who, headers={"Authorization": ""})
    assert made.status_code == 201, made.text
    if profile:
        headers = {"Authorization": f"Bearer {made.json()['token']}"}
        assert client.put("/api/profile", json=profile, headers=headers).status_code == 200
    return who


def use(client, answer) -> dict:
    client.headers["Authorization"] = f"Bearer {answer.json()['token']}"
    return answer.json()


def cart_ids(client) -> list[str]:
    return [item["dish_id"] for item in client.get("/api/cart").json()["items"]]


def test_a_guest_cannot_order_but_keeps_the_bill_for_the_account(client):
    start(client)
    dish = fill_cart(client)
    before = client.get("/api/me").json()
    bill = {"confirmation_id": client.post("/api/orders/preview").json()["confirmation_id"]}
    refused = client.post("/api/orders", json=bill)
    assert (refused.status_code, refused.json()["code"]) == (403, "LOGIN_REQUIRED")
    assert client.get("/api/orders").json() == []

    who = {"email": f"{uuid4().hex}@example.com", "password": "correct horse"}
    old = client.headers["Authorization"]
    assert use(client, client.post("/api/auth/signup", json=who))["recovery_code"]
    after = client.get("/api/me").json()
    assert after == before | {"email": who["email"], "is_guest": False}
    assert cart_ids(client) == [dish]
    assert client.post("/api/orders", json=bill).json()["status"] == "placed"
    # The session of the visit is over, and the new password works.
    assert client.get("/api/me", headers={"Authorization": old}).status_code == 401
    assert client.post("/api/auth/login", json=who).status_code == 200


def test_a_guest_cannot_order_over_mcp_or_for_a_group(client, db):
    from app.mcp_server import TOOLS

    start(client)
    fill_cart(client)
    user_id = client.get("/api/me").json()["id"]
    bill = client.post("/api/orders/preview").json()["confirmation_id"]
    tool = TOOLS["place_order"]
    with pytest.raises(AppError) as refused:
        tool.run(db, user_id, tool.input(confirmation_id=bill))
    assert refused.value.code == "LOGIN_REQUIRED"
    with pytest.raises(AppError) as refused, order_transaction(db, user_id, bill):
        pytest.fail("a group order got through")
    assert refused.value.code == "LOGIN_REQUIRED"


def test_a_taken_email_leaves_the_visit_as_it_was(client):
    who = new_account(client)
    start(client)
    dish = fill_cart(client)
    refused = client.post("/api/auth/signup", json=who)
    assert (refused.status_code, refused.json()["code"]) == (409, "EMAIL_TAKEN")
    assert client.get("/api/me").json()["is_guest"] and cart_ids(client) == [dish]


def test_a_login_brings_the_cart_and_the_allergies_of_the_visit(client):
    who = new_account(client, city="Pune", diet="nonveg", address_text="12 Hill Road")
    start(client)
    dish = fill_cart(client)
    wrong = client.post("/api/auth/login", json=who | {"password": "wrong"})
    assert wrong.status_code == 401 and cart_ids(client) == [dish]

    old = client.headers["Authorization"]
    assert use(client, client.post("/api/auth/login", json=who))["cart_moved"] is True
    assert client.get("/api/me", headers={"Authorization": old}).status_code == 401
    assert cart_ids(client) == [dish]
    assert client.get("/api/cart").json()["avoid_allergens"] == ["peanut"]
    assert client.get("/api/me").json()["profile"]["allergens"] == []
    assert place(client).json()["status"] == "placed"


@pytest.mark.parametrize(
    "profile",
    [{"city": "Mumbai", "diet": "veg"}, {}],
)
def test_a_cart_that_does_not_fit_the_account_stays_behind(client, profile):
    who = new_account(client, **profile)
    start(client)
    fill_cart(client)
    assert use(client, client.post("/api/auth/login", json=who))["cart_moved"] is False
    assert cart_ids(client) == []
    assert client.get("/api/cart").json()["avoid_allergens"] == []


def test_an_unsafe_dish_does_not_come_along(client):
    start(client, diet="nonveg", allergens=[])
    place_ = client.get("/api/restaurants", params={"cuisine": "Street Food"}).json()
    menu = client.get(f"/api/restaurants/{place_['restaurants'][0]['id']}/menu").json()["dishes"]
    peanut = next(d for d in menu if "peanut" in d["allergens"])
    assert client.post("/api/cart/items", json={"dish_id": peanut["id"]}).status_code == 200
    who = new_account(client, city="Pune", diet="nonveg", allergens=["peanut"])
    assert use(client, client.post("/api/auth/login", json=who))["cart_moved"] is False
    assert cart_ids(client) == []


def test_the_accounts_own_cart_is_never_emptied(client):
    who = new_account(client, city="Pune", diet="veg")
    use(client, client.post("/api/auth/login", json=who))
    own = fill_cart(client)
    start(client, diet="jain")
    fill_cart(client)
    assert use(client, client.post("/api/auth/login", json=who))["cart_moved"] is False
    assert cart_ids(client) == [own]
    start(client)
    assert use(client, client.post("/api/auth/login", json=who))["cart_moved"] is None


def test_a_login_with_the_session_of_another_account_moves_nothing(client):
    first = new_account(client, city="Pune", diet="veg")
    second = new_account(client, city="Pune", diet="veg")
    use(client, client.post("/api/auth/login", json=first))
    dish = fill_cart(client)
    old = client.headers["Authorization"]
    assert use(client, client.post("/api/auth/login", json=second))["cart_moved"] is None
    assert cart_ids(client) == []
    client.headers["Authorization"] = old
    assert cart_ids(client) == [dish]


def test_the_guardrails_hold_for_a_guest(client):
    start(client)
    place = client.get("/api/restaurants", params={"cuisine": "Street Food"}).json()
    menu = client.get(f"/api/restaurants/{place['restaurants'][0]['id']}/menu").json()["dishes"]
    peanut = next(d for d in menu if "peanut" in d["allergens"])
    meat = next(d for d in menu if d["veg_type"] == "nonveg")
    for dish, code in ((peanut, "ALLERGEN_BLOCKED"), (meat, "DIET_BLOCKED")):
        response = client.post("/api/cart/items", json={"dish_id": dish["id"]})
        assert response.json()["code"] == code


def test_every_guest_is_a_separate_user(client):
    start(client)
    first = client.get("/api/me").json()["id"]
    start(client)
    assert client.get("/api/me").json()["id"] != first


@pytest.mark.parametrize(
    "change",
    [
        {"city": "Atlantis"},
        {"diet": "keto"},
        {"diet": None},
        {"allergies": ["peanut"]},  # misspelt: must not be dropped in silence
        {"address_text": "221B Baker Street"},
    ],
)
def test_bad_choices_are_refused(client, change):
    response = client.post("/api/auth/guest", json=GUEST | change)
    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_INPUT"


def test_a_logged_out_guest_is_gone(client):
    start(client)
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/me").status_code == 401


def test_new_guests_are_limited_per_visitor(client, monkeypatch):
    monkeypatch.setattr("app.routes.auth.client_ip", lambda request: "192.0.2.1")
    for _ in range(guest_by_ip.limit):
        start(client)
    client.post("/api/auth/guest", json=GUEST | {"city": "Atlantis"})
    refused = client.post("/api/auth/guest", json=GUEST)
    assert refused.status_code == 429 and refused.json()["code"] == "RATE_LIMITED"
    assert "minutes or create an account" in refused.json()["suggestion"]
    assert 0 < int(refused.headers["Retry-After"]) <= 3601
    # The guest who is already here keeps working, and so does somebody else.
    assert client.get("/api/me").status_code == 200
    monkeypatch.setattr("app.routes.auth.client_ip", lambda request: "192.0.2.2")
    start(client)


def test_new_guests_are_limited_in_total_without_using_up_the_visitors_own(client, monkeypatch):
    monkeypatch.setattr(guest_total, "limit", 1)
    start(client)
    for _ in range(guest_by_ip.limit):
        assert client.post("/api/auth/guest", json=GUEST).status_code == 429
    monkeypatch.setattr(guest_total, "limit", 100)
    start(client)
