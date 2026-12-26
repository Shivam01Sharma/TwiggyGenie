"""The people of a group order, for tests: each makes calls with one bearer token."""

import json
from collections import defaultdict
from datetime import timedelta

from sqlalchemy import update

from app.db import utcnow
from app.models import Dish, GroupOrder
from scripts.seed import DATA_DIR

HOST = {"diet": "nonveg", "allergens": ["peanut"], "city": "Bengaluru"}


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


def who_has_what(group):
    """{name: {dish id: quantity}}"""
    return {m["name"]: {i["dish_id"]: i["quantity"] for i in m["items"]} for m in group["members"]}


changed_dishes = []


def set_dish(db, dish, **values):
    db.execute(update(Dish).where(Dish.id == dish["id"]).values(**values))
    db.commit()
    changed_dishes.append(dish["id"])
