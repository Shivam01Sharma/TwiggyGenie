"""Guest accounts: no email, a chosen city, diet and allergies, and the same rules as everyone."""

from datetime import datetime, timedelta

import pytest

from app.db import get_sessionmaker, utcnow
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


def test_a_guest_has_the_chosen_profile_and_can_order_at_once(client):
    session = start(client)
    left = datetime.fromisoformat(session["expires_at"]) - utcnow()
    assert timedelta(hours=23) < left <= timedelta(days=1)
    me = client.get("/api/me").json()
    assert (me["is_guest"], me["is_eval"], me["email"]) == (True, False, None)
    profile = me["profile"]
    assert (profile["city"], profile["diet"]) == ("Pune", "veg")
    assert profile["allergens"] == ["peanut"]
    assert profile["address_text"] == "City Centre, Pune"

    found = client.get("/api/restaurants").json()["restaurants"]
    dish = found[0]["dishes"][0]
    assert client.post("/api/cart/items", json={"dish_id": dish["id"]}).status_code == 200
    preview = client.post("/api/orders/preview").json()
    body = {"confirmation_id": preview["confirmation_id"]}
    assert client.post("/api/orders", json=body).json()["status"] == "placed"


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
