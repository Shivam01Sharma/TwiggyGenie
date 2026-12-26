"""Ideas for an empty chat, from the time of day in India and the weather in the user's city.

Every idea is a dish that an open restaurant in the user's city sells now and that passes the same
diet and allergy rules as everything else.
"""

import re
from collections.abc import Iterable
from dataclasses import asdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import utcnow
from app.models import Dish, Restaurant
from app.schemas_commerce import SuggestionOut, SuggestionsOut, WeatherOut
from app.services.common import active_cart, effective_rules, get_profile, rule_warnings
from app.services.guardrails import Rules, check_dish
from app.services.weather import Weather

INDIA = timezone(timedelta(hours=5, minutes=30))  # no daylight saving, so no time zone data
MAX_IDEAS = 3
MAX_WEATHER_IDEAS = 1  # the hour says more about a meal than the weather does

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
_WEATHER = {
    "rain": ("Vada Pav", "Pav Bhaji", "Veg Manchurian", "Medu Vada", "Millet Khichdi"),
    "hot": ("Fruit Custard", "Sprouts Chaat", "Quinoa Salad", "Lemon Rice"),
    "cold": ("Dal Makhani", "Rogan Josh", "Mutton Biryani", "Gulab Jamun", "Idli Sambar"),
    "mild": (),
}
_SIZE = re.compile(r"\s*\([^)]*\)$")


def plain_name(name: str) -> str:
    """Without the size: "Veg Thali (Large)" is a Veg Thali."""
    return _SIZE.sub("", name)


def meal_at(now: datetime) -> tuple[str, tuple[str, ...]]:
    hour = now.astimezone(INDIA).hour
    started = [meal for meal in _MEALS if meal[0] <= hour]
    _, name, dishes = (started or _MEALS)[-1]  # before 5 it is still late at night
    return name, dishes


def dishes_for(weather: Weather | None) -> tuple[str, ...]:
    return _WEATHER[weather.kind] if weather else ()


def _on_sale(db: Session, city: str | None, rules: Rules) -> dict[str, tuple[int, str]]:
    """Every dish that can be ordered now under these rules: its lowest price, and the cuisine.

    By name without the size.
    """
    query = (
        select(Dish, Restaurant.cuisine)
        .join(Restaurant)
        .where(Restaurant.city == city, Restaurant.is_open.is_(True))
    )
    found: dict[str, tuple[int, str]] = {}
    for dish, cuisine in db.execute(query):
        if not check_dish(rules, dish):
            name = plain_name(dish.name)
            found[name] = min((dish.price, cuisine), found.get(name, (dish.price, cuisine)))
    return found


def _ideas(
    names: Iterable[str], on_sale: dict[str, tuple[int, str]], because: str
) -> list[SuggestionOut]:
    return [
        SuggestionOut(
            dish=name, price_from=on_sale[name][0], cuisine=on_sale[name][1], because=because
        )
        for name in names
        if name in on_sale
    ]


def suggest(
    db: Session,
    user_id: str,
    weather: Weather | None = None,
    now: datetime | None = None,
    most: int = MAX_IDEAS,
) -> SuggestionsOut:
    """Without the weather, the time alone decides."""
    profile = get_profile(db, user_id)
    rules = effective_rules(profile, active_cart(db, user_id))
    on_sale = _on_sale(db, profile.city, rules)
    meal, dishes = meal_at(now or utcnow())
    ideas = _ideas(dishes_for(weather), on_sale, "weather")
    ideas = ideas[:MAX_WEATHER_IDEAS]
    taken = {idea.dish for idea in ideas}
    ideas += _ideas((name for name in dishes if name not in taken), on_sale, "time")
    return SuggestionsOut(
        city=profile.city,
        meal=meal,
        weather=WeatherOut(**asdict(weather)) if weather else None,
        ideas=ideas[:most],
        warnings=rule_warnings(rules),
    )
