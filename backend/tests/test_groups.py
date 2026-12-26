"""Group orders, driven through the REST API like the web app does."""

from datetime import datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.db import get_sessionmaker, utcnow
from app.models import Cart, GroupOrder, Restaurant
from app.services.auth import hash_token
from scripts.seed import seed

HOST = {"diet": "nonveg", "allergens": ["peanut"], "city": "Bengaluru"}


@pytest.fixture(scope="module", autouse=True)
def dataset():
    with get_sessionmaker()() as session:
        seed(session)


class Http:
    """One person's calls, with one bearer token."""

    def __init__(self, client, token):
        self.client, self.token = client, token

    def __call__(self, method, path, json=None, token=None):
        headers = {"Authorization": f"Bearer {token or self.token}"}
        return self.client.request(method, f"/api/{path}", json=json, headers=headers)

    def ok(self, *args, **kwargs):
        response = self(*args, **kwargs)
        assert response.status_code < 300, response.text
        return response.json()


class Host(Http):
    def __init__(self, client, **profile):
        body = HOST | profile
        super().__init__(client, client.post("/api/eval/token", json=body).json()["token"])
        self.city = body["city"]

    def start(self, restaurant_id=None, **body):
        restaurant_id = restaurant_id or self.ok("GET", "restaurants")["restaurants"][0]["id"]
        made = self.ok("POST", "groups", {"restaurant_id": restaurant_id, **body})
        self.group, self.link = made["group"], made["link_token"]
        self.path = f"groups/{self.group['id']}"
        return self.group

    def view(self):
        return self.ok("GET", self.path)


@pytest.fixture
def host(client):
    host = Host(client)
    host.start()
    return host


def refused(response, code, status=409):
    assert (response.status_code, response.json()["code"]) == (status, code), response.text
    assert response.json()["suggestion"]
    return response.json()["message"]


def age_link(db, host):
    """The link's time is over."""
    past = utcnow() - timedelta(seconds=1)
    db.execute(
        update(GroupOrder).where(GroupOrder.id == host.group["id"]).values(link_expires_at=past)
    )
    db.commit()


# --- The host and the link ---


def test_a_host_starts_a_group_with_a_link_that_expires(client, db):
    host = Host(client)
    group = host.start(name="Meera", expires_in_minutes=30)
    assert (group["status"], group["link_status"]) == ("open", "open")
    left = datetime.fromisoformat(group["link_expires_at"]) - utcnow()
    assert timedelta(minutes=29) < left <= timedelta(minutes=30)
    assert [(m["name"], m["is_host"], m["is_you"]) for m in group["members"]] == [
        ("Meera", True, True)
    ]
    assert host.view() == group
    listed = host.ok("GET", "groups")
    assert [(g["id"], g["status"]) for g in listed] == [(group["id"], "open")]


def test_the_link_is_long_random_and_stored_only_as_a_hash(client, db):
    links = set()
    for _ in range(5):
        host = Host(client)
        host.start()
        links.add(host.link)
        assert len(host.link) == 43  # 32 random bytes
        row = db.get(GroupOrder, host.group["id"])
        assert row.token_hash == hash_token(host.link)
        assert host.link not in str(vars(row)) and host.link not in str(host.view())
    assert len(links) == 5


@pytest.mark.parametrize("minutes", [0, 4, 361, "soon"])
def test_the_link_lives_five_minutes_to_six_hours(client, minutes):
    host = Host(client)
    body = {"restaurant_id": "R001", "expires_in_minutes": minutes}
    refused(host("POST", "groups", body), "INVALID_INPUT", 422)


def test_only_one_open_group_per_host(host):
    again = {"restaurant_id": host.group["restaurant"]["id"]}
    refused(host("POST", "groups", again), "GROUP_ALREADY_OPEN")
    assert host.ok("DELETE", host.path)["status"] == "closed"
    host.start()


def test_a_group_needs_an_open_restaurant_in_the_hosts_city(client, db):
    host = Host(client)
    shut = db.scalar(
        select(Restaurant.id).where(Restaurant.city == host.city, Restaurant.is_open.is_(False))
    )
    away = db.scalar(select(Restaurant.id).where(Restaurant.city != host.city, Restaurant.is_open))
    refused(host("POST", "groups", {"restaurant_id": shut}), "RESTAURANT_CLOSED")
    refused(host("POST", "groups", {"restaurant_id": away}), "INVALID_INPUT", 422)
    refused(host("POST", "groups", {"restaurant_id": "R999"}), "NOT_FOUND", 404)
    sneaky = {"restaurant_id": "R001", "address_text": "221B Baker Street"}
    refused(host("POST", "groups", sneaky), "INVALID_INPUT", 422)
    assert host.ok("GET", "groups") == []


def test_a_revoked_link_can_be_replaced(host):
    old = host.link
    assert host.ok("DELETE", f"{host.path}/link")["link_status"] == "revoked"
    made = host.ok("POST", f"{host.path}/link", {"expires_in_minutes": 5})
    assert made["group"]["link_status"] == "open"
    assert made["link_token"] != old


def test_an_expired_link_is_reported(host, db):
    age_link(db, host)
    assert host.view()["link_status"] == "expired"


def test_another_users_group_does_not_exist(host, client):
    other = Host(client)
    for method, path, body in (
        ("GET", host.path, None),
        ("DELETE", host.path, None),
        ("POST", f"{host.path}/link", {}),
        ("DELETE", f"{host.path}/link", None),
    ):
        refused(other(method, path, body), "NOT_FOUND", 404)
    assert host.view()["link_status"] == "open"
    assert client.get(f"/api/{host.path}").status_code == 401


def test_a_closed_group_cannot_be_changed(host):
    host.ok("DELETE", host.path)
    refused(host("DELETE", host.path), "GROUP_CLOSED")
    refused(host("POST", f"{host.path}/link", {}), "GROUP_CLOSED")
    refused(host("DELETE", f"{host.path}/link"), "GROUP_CLOSED")


def test_the_hosts_normal_cart_is_untouched(host, db):
    """The group's own cart row must never become the cart of the chat or of MCP."""
    before = host.ok("GET", "cart")
    assert (before["items"], before["version"]) == ([], 0)
    row = db.get(Cart, db.get(GroupOrder, host.group["id"]).cart_id)
    assert row.status == "ordered"


# --- Friends ---


class Friend(Http):
    def __init__(self, host, name="Asha", diet="nonveg", allergens=()):
        super().__init__(host.client, host.link)
        body = {"name": name, "diet": diet, "allergens": list(allergens)}
        joined = self.ok("POST", "friend/join", body)
        self.token, self.name = joined["token"], name
        self.group = joined["group"]
        self.id = next(m["id"] for m in self.group["members"] if m["is_you"])

    def view(self):
        return self.ok("GET", "friend/group")


def visit(host, link=None):
    return Http(host.client, link or host.link)("GET", "friend/link")


ASHA = {"name": "Asha", "diet": "veg", "allergens": ["milk"]}


def test_a_friend_sees_the_restaurant_and_joins_without_an_account(host):
    shown = visit(host).json()
    assert shown["restaurant"]["id"] == host.group["restaurant"]["id"]
    assert shown["host_name"] == "Eval user"
    friend = Friend(host, "Asha", "vegetarian", ["milk", "mustard"])
    assert friend.group["your_rules"] == {"diet": "veg", "allergens": ["dairy", "mustard"]}
    assert [(m["name"], m["is_you"]) for m in friend.view()["members"]] == [
        ("Eval user", False),
        ("Asha", True),
    ]
    assert [m["name"] for m in host.view()["members"]] == ["Eval user", "Asha"]
    assert host.view()["your_rules"] is None


def test_an_allergy_the_data_cannot_check_is_warned_about(host):
    friend = Friend(host, "Asha", allergens=["mustard"])
    (own,) = friend.view()["warnings"]
    assert own["code"] == "ALLERGEN_UNVERIFIED" and "verify: mustard" in own["message"]
    (told,) = host.view()["warnings"]
    assert "for Asha: mustard" in told["message"]


@pytest.mark.parametrize(
    "change",
    [
        {"name": " "},
        {"name": "x" * 41},
        {"name": "A\nB"},
        {"diet": None},
        {"diet": "keto"},
        {"allergies": ["peanut"]},  # misspelt: must not be dropped in silence
        {"is_host": True},
    ],
)
def test_bad_details_are_refused(host, change):
    joining = Http(host.client, host.link)
    refused(joining("POST", "friend/join", ASHA | change), "INVALID_INPUT", 422)
    assert len(host.view()["members"]) == 1


def test_names_are_unique_so_nobody_can_pose_as_somebody_else(host):
    Friend(host, "Asha")
    joining = Http(host.client, host.link)
    for name in ("asha", "EVAL USER"):
        refused(joining("POST", "friend/join", ASHA | {"name": name}), "INVALID_INPUT", 422)


def test_a_group_takes_twenty_friends(host, monkeypatch):
    monkeypatch.setattr("app.services.groups.MAX_FRIENDS", 2)
    Friend(host, "One")
    Friend(host, "Two")
    refused(Http(host.client, host.link)("POST", "friend/join", ASHA), "GROUP_FULL")


def test_wrong_links_and_sessions_open_nothing(host):
    for link in ("x", host.link[:-1], host.link + "x", host.token):
        refused(visit(host, link), "LINK_INVALID", 404)
        refused(Http(host.client, link)("POST", "friend/join", ASHA), "LINK_INVALID", 404)
    # The link itself is not a session, and no token at all is neither.
    refused(Http(host.client, host.link)("GET", "friend/group"), "UNAUTHORIZED", 401)
    assert host.client.get("/api/friend/group").status_code == 401
    assert host.client.get("/api/friend/link").status_code == 404


def assert_shut_out(host, friend, code):
    """Nobody can join, and whoever joined can neither look nor change anything."""
    refused(visit(host), code, 410)
    joining = Http(host.client, host.link)
    refused(joining("POST", "friend/join", ASHA | {"name": "Late"}), code, 410)
    refused(friend("GET", "friend/group"), code, 410)
    refused(friend("PUT", "friend/me", {"diet": "veg"}), code, 410)
    assert len(host.view()["members"]) == 2


def test_an_expired_link_shuts_friends_out(host, db):
    friend = Friend(host)
    age_link(db, host)
    assert_shut_out(host, friend, "LINK_EXPIRED")


def test_a_revoked_link_shuts_friends_out_until_there_is_a_new_one(host):
    friend = Friend(host)
    host.ok("DELETE", f"{host.path}/link")
    assert_shut_out(host, friend, "LINK_REVOKED")
    old, host.link = host.link, host.ok("POST", f"{host.path}/link", {})["link_token"]
    refused(visit(host, old), "LINK_INVALID", 404)
    assert friend.view()["link_status"] == "open"  # who had joined goes on
    Friend(host, "Ravi")


def test_the_host_can_remove_a_friend(host):
    friend, other = Friend(host, "Asha"), Friend(host, "Ravi")
    left = host.ok("DELETE", f"{host.path}/members/{friend.id}")
    assert [m["name"] for m in left["members"]] == ["Eval user", "Ravi"]
    refused(friend("GET", "friend/group"), "UNAUTHORIZED", 401)
    refused(host("DELETE", f"{host.path}/members/{friend.id}"), "NOT_FOUND", 404)
    me = host.view()["members"][0]["id"]
    refused(host("DELETE", f"{host.path}/members/{me}"), "INVALID_INPUT", 422)
    # A friend cannot do it, not even with an account of their own.
    for path in (f"{host.path}/members/{other.id}", host.path, f"{host.path}/link"):
        refused(other("DELETE", path), "UNAUTHORIZED", 401)


def test_a_friend_can_add_a_forgotten_allergy(host):
    friend = Friend(host, "Asha", "nonveg")
    changed = friend.ok("PUT", "friend/me", {"diet": "jain", "allergens": ["nuts"]})
    assert changed["your_rules"] == {"diet": "jain", "allergens": ["peanut", "tree_nut"]}


def test_a_friends_session_opens_nothing_else(host):
    friend = Friend(host)
    for method, path in (
        ("GET", "me"),
        ("GET", "cart"),
        ("GET", "orders"),
        ("GET", "tokens"),
        ("GET", "groups"),
        ("GET", host.path),
        ("POST", "orders/preview"),
    ):
        refused(friend(method, path), "UNAUTHORIZED", 401)
    mcp = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    headers = {"Accept": "application/json, text/event-stream"}
    for token in (friend.token, host.link):
        headers["Authorization"] = f"Bearer {token}"
        assert host.client.post("/mcp", json=mcp, headers=headers).status_code == 401
