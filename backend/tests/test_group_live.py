"""Live updates of group orders, over a real server like a browser gets them."""

import json
import socket
import threading
import time
from contextlib import contextmanager, suppress

import httpx
import pytest
from group_people import Friend, Host, age_link, pick, plain, refused, who_has_what

from app.db import get_sessionmaker
from app.services import group_feed
from scripts.seed import seed


@pytest.fixture(scope="module", autouse=True)
def dataset():
    with get_sessionmaker()() as session:
        seed(session)


@pytest.fixture
def host(live_server):
    with httpx.Client(base_url=live_server) as client:
        host = Host(client)
        host.start()
        yield host


class Listener:
    def __init__(self):
        self.events, self.arrived = [], threading.Condition()

    def read(self, response):
        event = None
        with suppress(httpx.TransportError, httpx.StreamError):  # the test stopped listening
            for line in response.iter_lines():
                if line.startswith("event: "):
                    event = line[7:]
                elif line.startswith("data: "):
                    with self.arrived:
                        self.events.append((event, json.loads(line[6:])))
                        self.arrived.notify_all()

    def wait(self, wanted, seconds=5):
        """The first event for which `wanted(name, data)` holds."""

        def found():
            return next((e for e in self.events if wanted(*e)), None)

        with self.arrived:
            assert self.arrived.wait_for(found, seconds), [name for name, _ in self.events]
            return found()[1]


@contextmanager
def listening(person, path):
    listener = Listener()
    headers = {"Authorization": f"Bearer {person.token}"}
    url = f"{person.client.base_url}/api/{path}"
    with httpx.stream("GET", url, headers=headers, timeout=30) as response:
        assert response.status_code == 200
        thread = threading.Thread(target=listener.read, args=(response,), daemon=True)
        thread.start()
        listener.wait(lambda name, _: name == "group")  # what there is now comes at once
        listener.thread = thread
        try:
            yield listener
        finally:
            # Hang up like a closed tab. On Linux a plain close waits for the thread that is still
            # reading, so the server would not hear of it.
            with suppress(OSError):  # the server hung up first
                response.extensions["network_stream"].get_extra_info("socket").shutdown(
                    socket.SHUT_RDWR
                )
            thread.join(5)


def has_dish(name):
    return lambda event, group: event == "group" and who_has_what(group).get(name)


def test_everybody_sees_a_new_dish_within_a_second_or_two(host):
    asha, ravi = Friend(host, "Asha"), Friend(host, "Ravi")
    with (
        listening(host, f"{host.path}/events") as at_host,
        listening(ravi, "friend/events") as at_ravi,
    ):
        began = time.monotonic()
        asha.add(pick(plain), 2)
        for listener in (at_host, at_ravi):
            group = listener.wait(has_dish("Asha"))
            assert group["total"] == 2 * pick(plain)["price"]
        assert time.monotonic() - began < 3
        host.add(pick(plain))
        at_ravi.wait(has_dish("Eval user"))


def test_a_friend_follows_the_order_and_a_revoked_link_ends_the_stream(host):
    asha = Friend(host, "Asha")
    asha.add(pick(plain))
    with listening(asha, "friend/events") as at_asha:
        host.ok("DELETE", f"{host.path}/link")
        closed = at_asha.wait(lambda name, _: name == "closed")
        assert closed["code"] == "LINK_REVOKED"
        at_asha.thread.join(5)
        assert not at_asha.thread.is_alive()
    refused(asha("GET", "friend/events"), "LINK_REVOKED", 410)
    host.ok("POST", f"{host.path}/link", {})
    with listening(asha, "friend/events") as at_asha:
        host.place(host.bill()["confirmation_id"])
        group = at_asha.wait(lambda name, data: name == "group" and data["status"] == "ordered")
        assert group["order_status"] == "PLACED"


def test_a_removed_friend_is_told_and_cut_off(host):
    asha = Friend(host, "Asha")
    with listening(asha, "friend/events") as at_asha:
        host.ok("DELETE", f"{host.path}/members/{asha.id}")
        assert at_asha.wait(lambda name, _: name == "closed")["code"] == "UNAUTHORIZED"


def test_an_expiry_is_noticed_without_any_change(host, db, monkeypatch):
    monkeypatch.setattr("app.routes.groups.REFRESH_SECONDS", 1)
    asha = Friend(host, "Asha")
    with (
        listening(host, f"{host.path}/events") as at_host,
        listening(asha, "friend/events") as at_asha,
    ):
        age_link(db, host)
        assert at_asha.wait(lambda name, _: name == "closed")["code"] == "LINK_EXPIRED"
        # The host sees it too, and an idle tab stops asking the database.
        at_host.wait(lambda name, data: name == "group" and data["link_status"] == "expired")
        assert at_host.wait(lambda name, _: name == "closed")["code"] == "NOTHING_TO_FOLLOW"


def test_streams_are_private_and_leave_nothing_behind(host):
    refused(host("GET", "friend/events"), "UNAUTHORIZED", 401)
    refused(host("GET", "groups/unknown/events"), "NOT_FOUND", 404)
    refused(Friend(host)("GET", f"{host.path}/events"), "UNAUTHORIZED", 401)
    with listening(host, f"{host.path}/events"):
        assert host.group["id"] in group_feed._watched
    deadline = time.monotonic() + 5
    while host.group["id"] in group_feed._watched and time.monotonic() < deadline:
        time.sleep(0.05)
    assert host.group["id"] not in group_feed._watched
