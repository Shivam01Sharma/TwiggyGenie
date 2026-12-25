"""Ideas for an empty chat: they fit the hour, and never break the diet or an allergy."""

import json
from datetime import UTC, datetime
from itertools import product

import pytest
from sqlalchemy import select

from app.config import REPO_ROOT
from app.constants import CITY_CENTRES
from app.db import get_sessionmaker
from app.models import Dish, Restaurant
from app.services import suggestions
from app.services.auth import authenticate, create_eval_token
from scripts.seed import seed


@pytest.fixture(scope="module", autouse=True)
def dataset():
    with get_sessionmaker()() as session:
        seed(session)


def user(db, city="Bengaluru", diet="nonveg", allergens=()):
    return authenticate(db, create_eval_token(db, diet, list(allergens), city, None)).user.id


def india(hour, minute=0):
    return datetime(2026, 12, 26, hour, minute, tzinfo=suggestions.INDIA)


@pytest.mark.parametrize(
    ("hour", "meal"),
    [(5, "breakfast"), (10, "breakfast"), (11, "lunch"), (16, "snack"), (19, "dinner"),
     (22, "dinner"), (23, "late"), (0, "late"), (4, "late")],
)  # fmt: skip
def test_the_meal_follows_the_clock_in_india(hour, meal):
    assert suggestions.meal_at(india(hour))[0] == meal


def test_a_utc_time_is_read_as_indian_time():
    assert suggestions.meal_at(datetime(2026, 12, 26, 0, 30, tzinfo=UTC))[0] == "breakfast"


def test_every_dish_we_suggest_exists_in_the_dataset():
    path = REPO_ROOT / "data" / "raw" / "twiggy_genie_v1" / "dishes.json"
    sold = {suggestions._SIZE.sub("", d["name"]) for d in json.loads(path.read_text("utf-8"))}
    assert {name for _, _, dishes in suggestions._MEALS for name in dishes} <= sold


@pytest.mark.parametrize("diet", ["veg", "eggetarian", "jain", "nonveg"])
def test_ideas_are_safe_and_on_sale_in_every_city(db, diet):
    for city, hour in product(CITY_CENTRES, (8, 13, 17, 20, 1)):
        found = suggestions.suggest(db, user(db, city, diet, ["dairy", "peanut"]), india(hour))
        assert 1 <= len(found.ideas) <= 3, (city, hour)
        for idea in found.ideas:
            query = (
                select(Dish)
                .join(Restaurant)
                .where(Restaurant.city == city, Restaurant.is_open.is_(True))
                .where(Dish.name.startswith(idea.dish), Dish.price == idea.price_from)
            )
            dish = db.scalars(query).first()
            assert dish and not {"dairy", "peanut"} & set(dish.allergens)
            allowed = {"veg": ["veg"], "jain": ["veg"], "eggetarian": ["veg", "egg"]}
            assert dish.veg_type in allowed.get(diet, ["veg", "egg", "nonveg"])
            assert diet != "jain" or dish.jain_friendly


def test_an_allergy_the_data_cannot_check_is_said(db):
    found = suggestions.suggest(db, user(db, allergens=["kiwi"]), india(13))
    assert [w.code for w in found.warnings] == ["ALLERGEN_UNVERIFIED"]


def test_the_route_needs_a_login(client):
    assert client.get("/api/suggestions").status_code == 401
    token = client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Pune"})
    client.headers["Authorization"] = f"Bearer {token.json()['token']}"
    body = client.get("/api/suggestions").json()
    assert body["city"] == "Pune" and body["ideas"]
