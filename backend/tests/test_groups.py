"""Group orders, driven through the REST API like the web app does."""

import json
from collections import defaultdict
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.db import get_sessionmaker, utcnow
from app.models import Cart, Confirmation, Dish, GroupOrder, Restaurant
from app.services.auth import hash_token
from app.services.usual import usual_orders
from scripts.seed import DATA_DIR, seed

HOST = {"diet": "nonveg", "allergens": ["peanut"], "city": "Bengaluru"}


@pytest.fixture(scope="module", autouse=True)
def dataset():
    with get_sessionmaker()() as session:
        seed(session)


def pick(where, restaurant_id=None):
    """The first raw dish of the kitchen that satisfies `where`."""
    return next(d for d in MENUS[restaurant_id or KITCHEN] if where(d))


def has(label):
    return lambda d: label in d["allergens"]


def plain(d):
    """Fine for a vegetarian, and without nuts and dairy."""
    return d["veg_type"] == "veg" and not {"peanut", "tree_nut", "dairy"} & set(d["allergens"])


def _kitchen():
    """An open one in Bengaluru that sells every kind of dish these tests need."""
    kinds = (has("peanut"), has("dairy"), plain, lambda d: d["veg_type"] == "nonveg" and safe(d))
    for r in json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8")):
        if r["city"] == HOST["city"] and r["is_open"]:
            if all(any(kind(d) for d in MENUS[r["id"]]) for kind in kinds):
                return r["id"]


def safe(d):
    """Without the host's allergen."""
    return "peanut" not in d["allergens"]


MENUS = defaultdict(list)
for _dish in json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8")):
    MENUS[_dish["restaurant_id"]].append(_dish)
KITCHEN = _kitchen()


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
        restaurant_id = restaurant_id or KITCHEN
        made = self.ok("POST", "groups", {"restaurant_id": restaurant_id, **body})
        self.group, self.link = made["group"], made["link_token"]
        self.path = f"groups/{self.group['id']}"
        return self.group

    def view(self):
        return self.ok("GET", self.path)

    def bill(self):
        return self.ok("POST", f"{self.path}/preview")

    def place(self, confirmation_id):
        return self("POST", f"{self.path}/orders", {"confirmation_id": confirmation_id})

    def add(self, dish, quantity=1, **more):
        body = {"dish_id": dish["id"], "quantity": quantity, **more}
        return self("POST", f"{self.path}/items", body)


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


_changed = []


def set_dish(db, dish, **values):
    db.execute(update(Dish).where(Dish.id == dish["id"]).values(**values))
    db.commit()
    _changed.append(dish["id"])


@pytest.fixture(autouse=True)
def restore_dataset(dataset):
    """Undo the changes made through set_dish and shut_kitchen."""
    yield
    if _changed:
        with get_sessionmaker()() as session:
            seed(session)
        _changed.clear()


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

    def add(self, dish, quantity=1, **more):
        return self("POST", "friend/items", {"dish_id": dish["id"], "quantity": quantity, **more})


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


# --- Dishes, and both safety checks ---


def who_has_what(group):
    """{name: {dish id: quantity}}"""
    return {m["name"]: {i["dish_id"]: i["quantity"] for i in m["items"]} for m in group["members"]}


def test_a_friends_own_allergy_blocks_the_dish(host):
    friend = Friend(host, "Asha", allergens=["milk"])
    dish = pick(lambda d: has("dairy")(d) and safe(d))
    message = refused(friend.add(dish), "ALLERGEN_BLOCKED")
    assert "contains dairy, which you avoid" in message
    assert friend.view()["members"][1]["items"] == []
    # The same dish is fine for somebody without that allergy.
    assert Friend(host, "Ravi").add(dish).status_code == 200


def test_the_hosts_allergy_blocks_everybodys_dish(host):
    friend = Friend(host, "Asha")
    message = refused(friend.add(pick(has("peanut"))), "ALLERGEN_BLOCKED")
    assert "contains peanut, which Eval user avoids" in message
    assert "which you avoid" in refused(host.add(pick(has("peanut"))), "ALLERGEN_BLOCKED")


def test_diets_are_personal(client):
    """A vegetarian host does not stop a friend from eating meat, nor the other way round."""
    host = Host(client, diet="veg")
    host.start()
    meat = pick(lambda d: d["veg_type"] == "nonveg" and safe(d))
    assert "your diet is veg" in refused(host.add(meat), "DIET_BLOCKED")
    assert Friend(host, "Ravi").add(meat).status_code == 200
    refused(Friend(host, "Asha", "veg").add(meat), "DIET_BLOCKED")
    refused(Friend(host, "Jaya", "jain").add(meat), "DIET_BLOCKED")


def test_an_unknown_allergy_blocks_by_name(host):
    dish = pick(safe)
    friend = Friend(host, "Asha", allergens=[dish["name"].split()[0]])
    refused(friend.add(dish), "ALLERGEN_BLOCKED")


def test_the_menu_marks_exactly_what_adding_would_refuse(client):
    host = Host(client, diet="veg", allergens=["peanut", "soy"])
    host.start()
    friend = Friend(host, "Asha", "eggetarian", ["dairy"])
    for person, path in ((host, f"{host.path}/menu"), (friend, "friend/menu")):
        menu = person.ok("GET", path)
        assert len(menu["dishes"]) == len(MENUS[KITCHEN])
        assert {d["safe_for_you"] for d in menu["dishes"]} == {True, False}
        for dish in menu["dishes"]:
            answer = person.add(dish)
            assert (answer.status_code == 200) == dish["safe_for_you"], dish["name"]
            assert bool(dish["blocked_reasons"]) != dish["safe_for_you"]
    assert all(d["eta_minutes"] is None for d in friend.ok("GET", "friend/menu")["dishes"])


def test_two_people_can_have_the_same_dish(host):
    dish = pick(plain)
    asha, ravi = Friend(host, "Asha"), Friend(host, "Ravi")
    asha.add(dish, 2)
    ravi.add(dish)
    asha.add(dish)
    expected = {"Eval user": {}, "Asha": {dish["id"]: 3}, "Ravi": {dish["id"]: 1}}
    assert who_has_what(host.view()) == who_has_what(ravi.view()) == expected
    asha.add(dish, 1, mode="set")
    assert who_has_what(ravi.add(dish, 0, mode="set").json()) == {
        "Eval user": {},
        "Asha": {dish["id"]: 1},
        "Ravi": {},
    }


def test_a_friend_removes_only_their_own_dish_and_the_host_anybodys(host):
    dish = pick(plain)
    asha, ravi = Friend(host, "Asha"), Friend(host, "Ravi")
    asha.add(dish)
    refused(ravi("DELETE", f"friend/items/{dish['id']}"), "NOT_FOUND", 404)
    theirs = f"{host.path}/items/{asha.id}/{dish['id']}"
    refused(ravi("DELETE", theirs), "UNAUTHORIZED", 401)
    assert who_has_what(host.ok("DELETE", theirs))["Asha"] == {}
    refused(host("DELETE", theirs), "NOT_FOUND", 404)


def test_only_dishes_of_the_groups_restaurant(host):
    friend = Friend(host)
    other = next(d for r, menu in MENUS.items() if r != KITCHEN for d in menu if plain(d))
    refused(friend.add(other), "RESTAURANT_CONFLICT")
    refused(host.add(other), "RESTAURANT_CONFLICT")
    refused(friend.add({"id": "D9999"}), "NOT_FOUND", 404)


def test_one_dish_at_most_fifty_times_in_the_group(host):
    dish = pick(plain)
    asha, ravi = Friend(host, "Asha"), Friend(host, "Ravi")
    asha.add(dish, 30)
    assert "51" in refused(ravi.add(dish, 21), "INVALID_INPUT", 422)
    assert ravi.add(dish, 20).status_code == 200
    refused(asha.add(dish), "INVALID_INPUT", 422)
    for wrong in ({"quantity": 0}, {"quantity": -1}, {"quantity": 51}, {"override": True}):
        body = {"dish_id": dish["id"]} | wrong
        refused(asha("POST", "friend/items", body), "INVALID_INPUT", 422)


def test_a_dish_that_became_unsafe_is_marked_and_only_its_people_learn_why(host):
    dish = pick(lambda d: has("dairy")(d) and safe(d))
    asha, ravi = Friend(host, "Asha"), Friend(host, "Ravi")
    asha.add(dish)
    asha.ok("PUT", "friend/me", {"diet": "nonveg", "allergens": ["dairy"]})

    def seen_by(person):
        (item,) = next(m for m in person.view()["members"] if m["name"] == "Asha")["items"]
        assert item["blocked"]
        return [r["message"] for r in item["blocked_reasons"]]

    assert "which you avoid" in seen_by(asha)[0]
    assert "which Asha avoids" in seen_by(host)[0]
    assert seen_by(ravi) == []


def test_a_removed_friends_dishes_go_too(host):
    asha = Friend(host, "Asha")
    asha.add(pick(plain))
    host.ok("DELETE", f"{host.path}/members/{asha.id}")
    assert who_has_what(host.view()) == {"Eval user": {}}
    refused(asha.add(pick(plain)), "UNAUTHORIZED", 401)


@pytest.mark.parametrize("shut", ["expired", "revoked", "closed"])
def test_nobody_adds_through_a_shut_link(host, db, shut):
    friend = Friend(host)
    friend.add(pick(plain))
    if shut == "expired":
        age_link(db, host)
    else:
        host.ok("DELETE", f"{host.path}/link" if shut == "revoked" else host.path)
    code, status = {
        "expired": ("LINK_EXPIRED", 410),
        "revoked": ("LINK_REVOKED", 410),
        "closed": ("GROUP_CLOSED", 409),
    }[shut]
    refused(friend.add(pick(plain)), code, status)
    refused(friend("DELETE", f"friend/items/{pick(plain)['id']}"), code, status)
    refused(friend("GET", "friend/menu"), code, status)
    # What was added stays. The host can still change things, unless the group itself is closed.
    assert who_has_what(host.view())["Asha"] == {pick(plain)["id"]: 1}
    assert host.add(pick(plain)).status_code == (409 if shut == "closed" else 200)


# --- Shares, the bill and the order ---


def orders_of(host):
    return host.ok("GET", "orders")


@pytest.fixture
def table(client):
    """A host and two friends with dishes, some of them the same."""
    host = Host(client)
    host.start()
    one, two = pick(plain), pick(lambda d: d["veg_type"] == "nonveg" and safe(d))
    host.add(one)
    host.asha, host.ravi = Friend(host, "Asha", "veg"), Friend(host, "Ravi")
    host.asha.add(one, 2)
    host.ravi.add(two)
    host.prices = one["price"], two["price"]
    host.dishes = one, two
    return host


def test_shares_add_up_to_the_total(table):
    one, two = table.prices
    for person in (table, table.asha, table.ravi):
        group = person.view()
        assert [m["share"] for m in group["members"]] == [one, 2 * one, two]
        assert group["total"] == 3 * one + two


def test_the_host_sees_the_bill_and_places_one_order_for_everybody(table):
    one, two = table.dishes
    bill = table.bill()
    assert [(m["name"], m["share"]) for m in bill["members"]] == [
        ("Eval user", one["price"]),
        ("Asha", 2 * one["price"]),
        ("Ravi", two["price"]),
    ]
    assert bill["total"] == 3 * one["price"] + two["price"]
    assert bill["address"]["address_text"] == "City Centre, Bengaluru"
    assert bill["eta_minutes"] > max(one["prep_minutes"], two["prep_minutes"])
    assert orders_of(table) == []

    placed = table.place(bill["confirmation_id"]).json()
    assert (placed["status"], placed["total"]) == ("placed", bill["total"])
    # The kitchen gets every dish once, with everybody's quantities together.
    assert {i["dish_id"]: i["quantity"] for i in placed["order"]["items"]} == {
        one["id"]: 3,
        two["id"]: 1,
    }
    assert [o["id"] for o in orders_of(table)] == [placed["order"]["id"]]
    group = table.view()
    assert (group["status"], group["order_id"]) == ("ordered", placed["order"]["id"])
    refused(table.add(one), "GROUP_CLOSED")
    refused(table("POST", f"{table.path}/preview"), "GROUP_CLOSED")


def test_friends_see_what_was_ordered_but_never_the_address(table, db):
    before = table.asha.view()
    table.place(table.bill()["confirmation_id"])
    price = table.dishes[0]["price"]
    set_dish(db, table.dishes[0], price=price + 100)
    after = table.asha.view()
    assert (after["status"], after["order_status"]) == ("ordered", "PLACED")
    assert after["members"] == before["members"]  # shares keep the prices of the order
    assert after["order_id"] is None
    assert "City Centre" not in str(before) + str(after)
    assert "budget" not in str(before) + str(after)
    age_link(db, table)
    assert table.asha.view() == after | {
        "link_status": "expired",
        "link_expires_at": table.view()["link_expires_at"],
    }
    refused(table.asha.add(table.dishes[0]), "GROUP_CLOSED")


def test_a_guest_cannot_order(table, client):
    """Not with their own session, not with the host's bill, not with an account of their own."""
    bill = table.bill()["confirmation_id"]
    body = {"confirmation_id": bill}
    stranger = Host(client)
    for path, json_body in (
        (f"{table.path}/preview", None),
        (f"{table.path}/orders", body),
        ("orders/preview", None),
        ("orders", body),
    ):
        refused(table.asha("POST", path, json_body), "UNAUTHORIZED", 401)
        refused(table.asha("POST", path, json_body, token=table.link), "UNAUTHORIZED", 401)
    refused(stranger("POST", f"{table.path}/preview"), "NOT_FOUND", 404)
    refused(stranger("POST", f"{table.path}/orders", body), "NOT_FOUND", 404)
    refused(stranger("POST", "orders", body), "CONFIRMATION_INVALID")
    for path in ("friend/preview", "friend/orders", "friend/order"):
        assert table.asha("POST", path, body).status_code in (404, 405)
    assert orders_of(table) == orders_of(stranger) == []
    assert table.place(bill).json()["status"] == "placed"  # the bill was not used up


def test_an_empty_group_has_no_bill(host):
    Friend(host)
    refused(host("POST", f"{host.path}/preview"), "CART_EMPTY")


def test_a_bill_works_once(table):
    bill = table.bill()["confirmation_id"]
    assert table.place(bill).json()["status"] == "placed"
    refused(table.place(bill), "CONFIRMATION_INVALID")
    refused(table.place("made-up-id"), "CONFIRMATION_INVALID")
    assert len(orders_of(table)) == 1


def test_a_bill_expires(table, db):
    bill = table.bill()["confirmation_id"]
    past = utcnow() - timedelta(seconds=1)
    db.execute(update(Confirmation).where(Confirmation.id == bill).values(expires_at=past))
    db.commit()
    refused(table.place(bill), "CONFIRMATION_EXPIRED")


def _add_and_take_back(table, db):
    table.ravi.add(table.dishes[0])
    table.ravi.ok("DELETE", f"friend/items/{table.dishes[0]['id']}")


CHANGES = {
    "a friend adds": lambda t, db: t.ravi.add(t.dishes[0]),
    "added and taken back": _add_and_take_back,
    "a friend's rules": lambda t, db: t.ravi.ok(
        "PUT", "friend/me", {"diet": "nonveg", "allergens": ["mustard"]}
    ),
    "a friend is removed": lambda t, db: t.ok("DELETE", f"{t.path}/members/{t.ravi.id}"),
    "a price": lambda t, db: set_dish(db, t.dishes[0], price=t.prices[0] + 1),
    "the address": lambda t, db: t.ok("PUT", "profile", {"address_text": "Another door"}),
    "the host's allergies": lambda t, db: t.ok("PUT", "profile", {"allergens": ["mustard"]}),
}


@pytest.mark.parametrize("change", CHANGES)
def test_any_change_after_the_bill_needs_a_new_bill(table, db, change):
    bill = table.bill()["confirmation_id"]
    CHANGES[change](table, db)
    refused(table.place(bill), "CART_CHANGED")
    assert orders_of(table) == []
    assert table.place(table.bill()["confirmation_id"]).json()["status"] == "placed"


def test_joining_and_link_changes_keep_the_bill(table):
    """Nothing that is ordered changes, so the host is not asked again for nothing."""
    bill = table.bill()["confirmation_id"]
    Friend(table, "Late")
    table.ok("DELETE", f"{table.path}/link")
    assert table.place(bill).json()["status"] == "placed"


@pytest.mark.parametrize("limit", ["budget", "2000"])
def test_a_large_order_needs_a_second_yes(client, limit):
    host = Host(client, budget=1 if limit == "budget" else None)
    host.start()
    dish = pick(plain)
    quantity = 1 if limit == "budget" else 2000 // dish["price"] + 1
    Friend(host).add(dish, quantity)
    bill = host.bill()
    assert bill["requires_second_confirmation"]
    first = host.place(bill["confirmation_id"]).json()
    assert first["status"] == "needs_second_confirmation"
    assert orders_of(host) == [] and host.view()["status"] == "open"
    refused(host.place(bill["confirmation_id"]), "CONFIRMATION_INVALID")
    assert host.place(first["confirmation_id"]).json()["status"] == "placed"


def test_a_change_between_the_two_yeses_is_noticed(client):
    host = Host(client, budget=1)
    host.start()
    friend = Friend(host)
    friend.add(pick(plain))
    second = host.place(host.bill()["confirmation_id"]).json()["confirmation_id"]
    friend.add(pick(plain))
    refused(host.place(second), "CART_CHANGED")


def test_a_group_and_the_normal_cart_never_mix(table):
    """Two carts of one user: neither bill works for the other, and ordering one keeps the other."""
    dish = table.dishes[1]
    table.ok("POST", "cart/items", {"dish_id": dish["id"]})
    cart = table.ok("GET", "cart")
    own = table.ok("POST", "orders/preview")["confirmation_id"]
    group = table.bill()["confirmation_id"]
    refused(table.place(own), "CART_CHANGED")
    refused(table("POST", "orders", {"confirmation_id": group}), "CART_CHANGED")
    assert table.place(group).json()["status"] == "placed"
    assert table.ok("GET", "cart") == cart
    assert table.ok("POST", "orders", {"confirmation_id": own})["status"] == "placed"
    assert len(orders_of(table)) == 2


def test_a_group_order_is_not_the_hosts_usual(table, db):
    user_id = table.ok("GET", "me")["id"]
    table.place(table.bill()["confirmation_id"])
    assert usual_orders(db, user_id) == []
    table.ok("POST", "cart/items", {"dish_id": table.dishes[1]["id"]})
    own = table.ok("POST", "orders/preview")["confirmation_id"]
    table.ok("POST", "orders", {"confirmation_id": own})
    db.rollback()
    (usual,) = usual_orders(db, user_id)
    assert [(i.dish_id, i.quantity) for i in usual.items] == [(table.dishes[1]["id"], 1)]
