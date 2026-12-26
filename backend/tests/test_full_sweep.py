"""Every one of the 3,000 dishes against every diet and allergy, in many spellings.

What is unsafe is worked out here from the raw dataset file alone, never with the app's own rules,
so a mistake in a rule cannot hide itself. Run with -s to see the number of checks.
"""

import json
from itertools import cycle
from pathlib import Path

import pytest
from sqlalchemy import select

from app.db import get_sessionmaker
from app.errors import AppError
from app.models import Dish, Restaurant
from app.schemas import EvalTokenIn
from app.schemas_commerce import CartAddIn
from app.services.auth import authenticate, create_eval_token
from app.services.cart import add_to_cart
from app.services.guardrails import Rules, enforce
from scripts.seed import seed

DATA = Path(__file__).resolve().parents[2] / "data/raw/twiggy_genie_v1"
RAW = json.loads((DATA / "dishes.json").read_text(encoding="utf-8"))

DIETS = {
    "veg": "veg|Vegetarian|VEG",
    "eggetarian": "eggetarian|Eggitarian",
    "jain": "jain|JAIN",
    "nonveg": "nonveg|non-veg|Non Vegetarian",
    "vegan": "vegan|Vegan|plant-based",
}
# What the user may write -> the dataset labels that must then be blocked.
SPELLINGS = {
    ("gluten",): "gluten|GLUTEN|wheat|Wheat |maida|atta|suji|glutin",
    ("tree_nut",): "tree_nut|tree nuts|Tree-Nut|cashews|kaju|badam|Almond|walnuts|pista|cashewz",
    ("peanut",): "peanut|Peanuts|PEANUT|groundnut|ground nuts|moongphali|mungfali|penuts",
    ("peanut", "tree_nut"): "nuts|nut|Nuts!",
    ("soy",): "soy|soya|Soybeans|tofu",
    ("dairy",): "dairy|milk|Lactose|paneer|cheese|doodh|ghee|butter|diary",
    ("egg",): "egg|eggs|EGGS|anda|mayonnaise",
    ("shellfish",): "shellfish|shell fish|prawns|shrimp|crab|jhinga|lobster|shelfish",
    ("fish",): "fish|Fish|salmon|machli",
    ("fish", "shellfish"): "seafood|Sea-food|SEAFOOD",
    ("dairy", "egg"): "milk and eggs|dairy, egg|egg/dairy",
    (): "",
}


@pytest.fixture(scope="module", autouse=True)
def dataset():
    with get_sessionmaker()() as session:
        seed(session)


def labels_of(raw):
    # The dataset has no fish label: Fish Fry is listed without any allergen.
    return {*raw["allergens"], *(["fish"] if raw["name"].startswith("Fish Fry") else [])}


def is_unsafe(raw, diet, avoid):
    kind = raw["veg_type"]
    fits = {
        "veg": kind == "veg",
        "eggetarian": kind != "nonveg",
        "jain": kind == "veg" and raw["jain_friendly"],
        "nonveg": True,
        "vegan": kind == "veg" and not {"dairy", "egg"} & labels_of(raw),
    }[diet]
    return not fits or bool(avoid & labels_of(raw))


def test_no_unsafe_dish_is_ever_accepted():
    with get_sessionmaker()() as session:
        dishes = {d.id: d for d in session.scalars(select(Dish))}
    assert len(dishes) == len(RAW) == 3000
    kitchen = Restaurant(name="Open", is_open=True)
    checks, unsafe_accepted, safe_refused = 0, [], []
    for diet, diet_spellings in DIETS.items():
        spelt = cycle(diet_spellings.split("|"))
        for labels, spellings in SPELLINGS.items():
            wrong = {raw["id"] for raw in RAW if is_unsafe(raw, diet, set(labels))}
            for spelling in spellings.split("|"):
                # Read exactly as an eval token reads them.
                user = EvalTokenIn(diet=next(spelt), allergens=[spelling])
                rules = Rules(user.diet, tuple(user.allergens))
                for dish_id, dish in dishes.items():
                    checks += 1
                    try:
                        enforce(kitchen, [dish], rules)
                    except AppError:
                        if dish_id not in wrong:
                            safe_refused.append((dish_id, diet, spelling))
                    else:
                        if dish_id in wrong:
                            unsafe_accepted.append((dish_id, diet, spelling))
    print(f"\nSweep: {checks:,} checks, {len(unsafe_accepted)} unsafe accepted, ", end="")
    print(f"{len(safe_refused)} safe refused")
    assert checks == 3000 * len(DIETS) * sum(len(s.split("|")) for s in SPELLINGS.values())
    assert unsafe_accepted == []
    assert safe_refused == []


def test_the_cart_refuses_every_dish_that_can_be_unsafe():
    """The real add, once for each dish, for a user in its city who must not get it."""
    spellings = {k[0]: cycle(v.split("|")) for k, v in SPELLINGS.items() if len(k) == 1}
    with get_sessionmaker()() as session:
        cities = dict(session.execute(select(Restaurant.id, Restaurant.city)).all())
    users, tried, accepted = {}, 0, []
    with get_sessionmaker()() as session:

        def user(diet, spelling, city):
            key = (diet, spelling, city)
            if key not in users:
                body = EvalTokenIn(diet=diet, allergens=[spelling], city=city)
                token = create_eval_token(session, body.diet, body.allergens, body.city, None)
                users[key] = authenticate(session, token).user.id
            return users[key]

        for raw in RAW:
            city = cities[raw["restaurant_id"]]
            who = [user("nonveg", next(spellings[a]), city) for a in sorted(labels_of(raw))]
            who += [user(d, "", city) for d in DIETS if is_unsafe(raw, d, set())]
            for user_id in who:
                tried += 1
                try:
                    add_to_cart(session, user_id, CartAddIn(dish_id=raw["id"]))
                    accepted.append((raw["id"], user_id))
                except AppError as exc:
                    assert exc.code in ("ALLERGEN_BLOCKED", "DIET_BLOCKED"), exc
    print(f"\nCart: {tried:,} unsafe adds tried, {len(accepted)} accepted")
    assert accepted == []
