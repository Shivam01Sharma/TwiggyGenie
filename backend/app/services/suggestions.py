"""Ideas for an empty chat, from the time of day in India.

Every idea is a dish that an open restaurant in the user's city sells now and that passes the same
diet and allergy rules as everything else.
"""

import re
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import utcnow
from app.models import Dish, Restaurant
from app.schemas_commerce import SuggestionOut, SuggestionsOut
from app.services.common import active_cart, effective_rules, get_profile, rule_warnings
from app.services.guardrails import Rules, check_dish

INDIA = timezone(timedelta(hours=5, minutes=30))  # no daylight saving, so no time zone data
MAX_IDEAS = 3

# From this hour on. Names as in the dataset, without the size. Each list ends with dishes that are
# Jain-friendly and free of listed allergens, so that between them every city has an idea.
_MEALS = (
    (5, "breakfast", (
        "Masala Dosa", "Aloo Paratha", "Rava Upma", "Idli Sambar", "Medu Vada", "Millet Khichdi",
    )),
    (11, "lunch", (
        "Veg Thali", "Hyderabadi Chicken Biryani", "Dal Makhani", "Lemon Rice", "Jeera Rice",
        "Idli Sambar", "Millet Khichdi",
    )),
    (16, "snack", (
        "Pav Bhaji", "Pani Puri", "Vada Pav", "Medu Vada", "Sprouts Chaat",
    )),
    (19, "dinner", (
        "Butter Chicken", "Paneer Butter Masala", "Veg Dum Biryani", "Prawn Curry", "Jeera Rice",
        "Idli Sambar", "Millet Khichdi",
    )),
    (23, "late", (
        "Chicken Kathi Roll", "Egg Fried Rice", "Veg Hakka Noodles", "Masala Dosa", "Idli Sambar",
        "Millet Khichdi",
    )),
)  # fmt: skip
_SIZE = re.compile(r"\s*\([^)]*\)$")


def meal_at(now: datetime) -> tuple[str, tuple[str, ...]]:
    hour = now.astimezone(INDIA).hour
    started = [meal for meal in _MEALS if meal[0] <= hour]
    _, name, dishes = (started or _MEALS)[-1]  # before 5 it is still late at night
    return name, dishes


def _lowest_prices(db: Session, city: str | None, rules: Rules) -> dict[str, int]:
    """Every dish that can be ordered now under these rules, by name without the size."""
    query = (
        select(Dish).join(Restaurant).where(Restaurant.city == city, Restaurant.is_open.is_(True))
    )
    prices: dict[str, int] = {}
    for dish in db.scalars(query):
        if not check_dish(rules, dish):
            name = _SIZE.sub("", dish.name)
            prices[name] = min(dish.price, prices.get(name, dish.price))
    return prices


def _ideas(names: Iterable[str], prices: dict[str, int], because: str) -> list[SuggestionOut]:
    return [
        SuggestionOut(dish=name, price_from=prices[name], because=because)
        for name in names
        if name in prices
    ]


def suggest(db: Session, user_id: str, now: datetime | None = None) -> SuggestionsOut:
    profile = get_profile(db, user_id)
    rules = effective_rules(profile, active_cart(db, user_id))
    prices = _lowest_prices(db, profile.city, rules)
    meal, dishes = meal_at(now or utcnow())
    ideas = _ideas(dishes, prices, "time")
    return SuggestionsOut(
        city=profile.city,
        meal=meal,
        ideas=ideas[:MAX_IDEAS],
        warnings=rule_warnings(rules),
    )
