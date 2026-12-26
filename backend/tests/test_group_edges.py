"""Group orders when several things happen at once, or the world changes in the middle."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from group_people import (
    KITCHEN,
    Friend,
    Host,
    Http,
    age_link,
    pick,
    plain,
    refused,
    safe,
    who_has_what,
)
from sqlalchemy import event, func, select, update
from sqlalchemy.exc import IntegrityError

from app.db import get_engine, get_sessionmaker
from app.models import GroupItem, GroupMember, GroupOrder, Order, Restaurant
from app.services import groups
from scripts.seed import seed


@pytest.fixture(scope="module", autouse=True)
def dataset():
    with get_sessionmaker()() as session:
        seed(session)


@pytest.fixture
def host(client):
    host = Host(client)
    host.start()
    return host


@pytest.fixture
def kitchen(db):
    """kitchen(False) closes it. It is open again after the test."""

    def set_open(is_open):
        db.execute(update(Restaurant).where(Restaurant.id == KITCHEN).values(is_open=is_open))
        db.commit()

    yield set_open
    set_open(True)


def at_once(*calls):
    """Runs the calls at the same moment and returns their answers in order."""
    barrier = Barrier(len(calls))

    def run(call):
        barrier.wait()
        return call()

    with ThreadPoolExecutor(len(calls)) as pool:
        return [f.result() for f in [pool.submit(run, call) for call in calls]]


# --- At the same time ---


def test_two_friends_adding_at_once_lose_nothing(host):
    friends = Friend(host, "Asha"), Friend(host, "Ravi")
    dish = pick(plain)
    calls = [lambda f=f: f.add(dish) for f in friends for _ in range(6)]
    assert [r.status_code for r in at_once(*calls)] == [200] * 12
    assert who_has_what(host.view()) == {
        "Eval user": {},
        "Asha": {dish["id"]: 6},
        "Ravi": {dish["id"]: 6},
    }
    assert host.view()["total"] == 12 * dish["price"]


def test_two_friends_cannot_pass_the_limit_together(host):
    friends = [Friend(host, name) for name in ("Asha", "Ravi", "Jaya", "Omar")]
    answers = at_once(*[lambda f=f: f.add(pick(plain), 20) for f in friends])
    assert sorted(r.status_code for r in answers) == [200, 200, 422, 422]


def test_the_last_free_place_goes_to_one(host, monkeypatch):
    monkeypatch.setattr(groups, "MAX_FRIENDS", 1)

    def join(name):
        body = {"name": name, "diet": "veg"}
        return Http(host.client, host.link)("POST", "friend/join", body)

    answers = at_once(*[lambda n=n: join(n) for n in ("Asha", "Ravi", "Jaya")])
    assert sorted(r.status_code for r in answers) == [201, 409, 409]
    assert len(host.view()["members"]) == 2


def test_the_same_name_at_once_is_taken_once(host):
    body = {"name": "Asha", "diet": "veg"}
    joining = Http(host.client, host.link)
    answers = at_once(*[lambda: joining("POST", "friend/join", body)] * 3)
    assert sorted(r.status_code for r in answers) == [201, 422, 422]


def test_a_host_starting_twice_at_once_gets_one_group(client):
    host = Host(client)
    body = {"restaurant_id": KITCHEN}
    answers = at_once(*[lambda: host("POST", "groups", body)] * 3)
    assert sorted(r.status_code for r in answers) == [201, 409, 409]
    assert len(host.ok("GET", "groups")) == 1


def test_two_yeses_at_once_make_one_order(host):
    Friend(host).add(pick(plain))
    same = host.bill()["confirmation_id"]
    answers = at_once(*[lambda: host.place(same)] * 4)
    assert sorted(r.status_code for r in answers) == [200, 409, 409, 409]
    assert len(host.ok("GET", "orders")) == 1


def test_two_different_bills_at_once_make_one_order(host):
    Friend(host).add(pick(plain))
    bills = [host.bill()["confirmation_id"] for _ in range(3)]
    answers = at_once(*[lambda b=b: host.place(b) for b in bills])
    assert sorted(r.status_code for r in answers) == [200, 409, 409]
    assert len(host.ok("GET", "orders")) == 1


@pytest.mark.parametrize("round_", range(5))
def test_a_dish_added_during_the_order_is_in_it_or_refused(host, round_):
    """Never on the page but missing from the kitchen's order."""
    friend = Friend(host)
    friend.add(pick(plain))
    bill = host.bill()["confirmation_id"]
    added, placed = at_once(lambda: friend.add(pick(plain)), lambda: host.place(bill))
    shown = host.view()
    if placed.status_code == 200:
        refused(added, "GROUP_CLOSED")
        (item,) = placed.json()["order"]["items"]
        assert item["quantity"] == 1 and shown["total"] == placed.json()["total"]
    else:
        refused(placed, "CART_CHANGED")
        assert added.status_code == 200 and shown["status"] == "open"
        assert host.ok("GET", "orders") == []


def test_a_change_after_the_last_check_stops_the_order(host, db, monkeypatch):
    """The narrowest gap: everything was checked and the order is just being written."""
    friend = Friend(host)
    friend.add(pick(plain))
    bill = host.bill()["confirmation_id"]
    original = groups.load_state

    def then_somebody_changes(session, group, **options):
        state = original(session, group, **options)
        db.execute(
            update(GroupOrder)
            .where(GroupOrder.id == group.id)
            .values(version=GroupOrder.version + 1)
        )
        db.commit()
        return state

    monkeypatch.setattr("app.services.group_checkout.load_state", then_somebody_changes)
    refused(host.place(bill), "CART_CHANGED")
    monkeypatch.undo()
    assert host.ok("GET", "orders") == []
    refused(host.place(bill), "CART_CHANGED")
    assert host.place(host.bill()["confirmation_id"]).json()["status"] == "placed"


# --- The restaurant closes in the middle ---


def test_a_closing_restaurant_stops_adding_the_bill_and_the_order(host, kitchen):
    friend = Friend(host)
    friend.add(pick(plain))
    bill = host.bill()["confirmation_id"]
    kitchen(False)
    refused(friend.add(pick(plain)), "RESTAURANT_CLOSED")
    refused(host.add(pick(plain)), "RESTAURANT_CLOSED")
    refused(host("POST", f"{host.path}/preview"), "RESTAURANT_CLOSED")
    refused(host.place(bill), "RESTAURANT_CLOSED")
    for person in (friend, host):
        shown = person.view()
        assert not shown["restaurant"]["is_open"]
        assert "RESTAURANT_CLOSED" in [w["code"] for w in shown["warnings"]]
        assert shown["total"] == pick(plain)["price"]  # nothing is lost
    friend.ok("DELETE", f"friend/items/{pick(plain)['id']}")  # taking back is still possible
    friend_again = friend("POST", "friend/items", {"dish_id": pick(plain)["id"]})
    refused(friend_again, "RESTAURANT_CLOSED")

    kitchen(True)
    friend.add(pick(plain))
    assert host.place(host.bill()["confirmation_id"]).json()["status"] == "placed"


def test_closing_between_the_two_yeses(client, kitchen):
    host = Host(client, budget=1)
    host.start()
    Friend(host).add(pick(plain))
    second = host.place(host.bill()["confirmation_id"]).json()["confirmation_id"]
    kitchen(False)
    refused(host.place(second), "RESTAURANT_CLOSED")
    kitchen(True)  # nothing was used up
    assert host.place(second).json()["status"] == "placed"


# --- Rules that change in the middle ---


def test_an_allergy_added_later_blocks_the_bill_and_the_order(host):
    """Both people's rules are read again at each step, and the refusal says whose it is."""
    dish = pick(lambda d: "dairy" in d["allergens"] and safe(d))
    friend = Friend(host, "Asha")
    friend.add(dish)
    bill = host.bill()["confirmation_id"]
    friend.ok("PUT", "friend/me", {"diet": "nonveg", "allergens": ["milk"]})
    assert "which Asha avoids" in refused(host.place(bill), "ALLERGEN_BLOCKED")
    refused(host("POST", f"{host.path}/preview"), "ALLERGEN_BLOCKED")

    friend.ok("PUT", "friend/me", {"diet": "nonveg", "allergens": []})
    bill = host.bill()["confirmation_id"]
    host.ok("PUT", "profile", {"allergens": ["milk"]})
    assert "which you avoid" in refused(host.place(bill), "ALLERGEN_BLOCKED")
    refused(host("POST", f"{host.path}/preview"), "ALLERGEN_BLOCKED")
    assert "which Eval user avoids" in str(friend.view()["members"][1]["items"])
    assert host.ok("GET", "orders") == []


def test_a_diet_changed_later_blocks_the_order(host):
    meat = pick(lambda d: d["veg_type"] == "nonveg" and safe(d))
    friend = Friend(host, "Asha")
    friend.add(meat)
    bill = host.bill()["confirmation_id"]
    friend.ok("PUT", "friend/me", {"diet": "veg", "allergens": []})
    assert "Asha's diet is veg" in refused(host.place(bill), "DIET_BLOCKED")


def test_a_host_who_moves_away_cannot_order_and_friends_are_not_told_where(host):
    friend = Friend(host)
    friend.add(pick(plain))
    bill = host.bill()["confirmation_id"]
    host.ok("PUT", "profile", {"city": "Pune"})
    assert "Pune" not in refused(friend.add(pick(plain)), "INVALID_INPUT", 422)
    refused(host.add(pick(plain)), "INVALID_INPUT", 422)
    refused(host.place(bill), "INVALID_INPUT", 422)


def test_the_host_can_order_after_the_link_has_ended(host, db):
    Friend(host).add(pick(plain))
    age_link(db, host)
    assert host.place(host.bill()["confirmation_id"]).json()["status"] == "placed"


# --- The last lines of defence ---


def test_the_database_refuses_impossible_rows(host, db):
    friend = Friend(host)
    friend.add(pick(plain))
    group = db.get(GroupOrder, host.group["id"])
    row = {"member_id": friend.id, "dish_id": pick(plain)["id"], "group_id": group.id}
    copy = {c.name: getattr(group, c.name) for c in GroupOrder.__table__.columns}
    for bad in (
        GroupItem(**row, quantity=1),  # the same dish of the same person twice
        GroupItem(**row | {"dish_id": pick(safe)["id"]}, quantity=51),
        GroupMember(group_id=group.id, name="X", diet="keto", allergens=[]),
        GroupOrder(**copy | {"id": "second", "token_hash": "other"}),  # two open groups
    ):
        db.add(bad)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_a_failed_order_leaves_nothing_behind(host, db, monkeypatch):
    Friend(host).add(pick(plain))
    bill = host.bill()["confirmation_id"]

    def fail(conn, cursor, statement, *_):
        if statement.startswith("UPDATE group_orders") and "order_id=" in statement:
            raise RuntimeError("the connection is gone")

    event.listen(get_engine(), "before_cursor_execute", fail)
    try:
        with pytest.raises(RuntimeError):
            host.place(bill)
    finally:
        event.remove(get_engine(), "before_cursor_execute", fail)
    user_id = host.ok("GET", "me")["id"]
    assert db.scalar(select(func.count()).select_from(Order).where(Order.user_id == user_id)) == 0
    assert host.place(bill).json()["status"] == "placed"  # not even the id was used up
