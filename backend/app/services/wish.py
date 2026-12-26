"""Rub the lamp: one dish that this user can order now inside a budget, and why it was chosen.

Plain arithmetic on the real menus. No model is asked, and every reason given is a fact.
"""

from collections.abc import Iterable
from datetime import datetime

from sqlalchemy.orm import Session

from app.db import utcnow
from app.schemas_explore import ExploreIn
from app.schemas_personal import WishOut
from app.services.common import rule_warnings
from app.services.deals import FALLBACK_BUDGET, Offer, deal_out, offers
from app.services.explore import load_city
from app.services.suggestions import dishes_for, meal_at, plain_name
from app.services.weather import Weather

# What a reason is worth, in stars of the dish's rating.
FITS = 0.4
IS_DEAL = 0.3
_MEAL_WORDS = {
    "breakfast": "Good for breakfast",
    "lunch": "Good for lunch",
    "snack": "Good for a snack at this hour",
    "dinner": "Good for dinner",
    "late": "Good late at night",
}
_WEATHER_WORDS = {
    "rain": "Good for the rain",
    "hot": "Good for the heat",
    "cold": "Good for the cold",
}


def make_wish(
    db: Session,
    user_id: str,
    budget: int | None = None,
    seen: Iterable[str] = (),
    weather: Weather | None = None,
    now: datetime | None = None,
) -> WishOut:
    """The best dish not `seen` yet. When all were seen, it starts again from the best."""
    city = load_city(db, user_id, ExploreIn())
    budget = budget or city.profile.default_budget or FALLBACK_BUDGET
    safe = offers(city)
    inside = [offer for offer in safe if offer.dish.price <= budget]
    if not inside:
        return WishOut(
            budget=budget,
            dish=None,
            because=[],
            started_over=False,
            cheapest=min((offer.dish.price for offer in safe), default=None),
            warnings=rule_warnings(city.rules),
        )

    seen = {dish_id.strip().upper() for dish_id in seen}
    known = {plain_name(offer.dish.name) for offer in safe if offer.dish.id in seen}
    fresh = [offer for offer in inside if plain_name(offer.dish.name) not in known]
    meal, for_meal = meal_at(now or utcnow())
    for_weather = dishes_for(weather)

    def worth(offer: Offer) -> float:
        name = plain_name(offer.dish.name)
        fits = (name in for_meal) + (name in for_weather)
        return offer.dish.rating + FITS * fits + IS_DEAL * offer.is_deal

    best = min(fresh or inside, key=lambda o: (-worth(o), o.dish.price, o.dish.id))
    name = plain_name(best.dish.name)
    because = [f"₹{best.dish.price}, inside your ₹{budget}"]
    if name in for_weather:
        because.append(_WEATHER_WORDS[weather.kind])
    if name in for_meal:
        because.append(_MEAL_WORDS[meal])
    if best.is_deal:
        because.append(f"₹{best.saving} below the usual price in {city.profile.city}")
    because.append(f"Rated {best.dish.rating} of 5")
    return WishOut(
        budget=budget,
        dish=deal_out(city, best),
        because=because,
        started_over=not fresh,
        cheapest=None,
        warnings=rule_warnings(city.rules),
    )
