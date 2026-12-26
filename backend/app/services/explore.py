"""Everything in the user's city, for looking around by hand.

Unlike a search for Genie, these lists keep what the user cannot order: a closed restaurant is
marked, and a dish that breaks a rule carries its reasons. The cart refuses both in any case.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Dish, Profile, Restaurant
from app.schemas_explore import (
    DishKitchen,
    ExploreCounts,
    ExploreDish,
    ExploreDishesIn,
    ExploreDishesOut,
    ExploreIn,
    ExploreRestaurant,
    ExploreRestaurantsOut,
)
from app.services.common import (
    active_cart,
    dish_out,
    effective_rules,
    get_profile,
    invalid,
    restaurant_out,
    rule_warnings,
    travel_minutes,
)
from app.services.guardrails import Rules, check_dish
from app.services.normalise import correct_typos, words


@dataclass(frozen=True)
class Kitchen:
    restaurant: Restaurant
    travel: int
    dishes: list[Dish]

    def eta(self, dish: Dish) -> int:
        return dish.prep_minutes + self.travel


@dataclass(frozen=True)
class City:
    """The user's city with the filters applied, except the rating, which each list reads itself."""

    profile: Profile
    rules: Rules
    kitchens: list[Kitchen]
    by_name: list[Kitchen]
    cuisines: list[str]
    typos: dict[str, str]

    def orderable(self, kitchen: Kitchen, dish: Dish) -> bool:
        return kitchen.restaurant.is_open and not check_dish(self.rules, dish)


def _begins(token: str, names: set[str]) -> bool:
    return any(name.startswith(token) for name in names)


def _dish_matcher(
    tokens: set[str], vocabulary: set[str], restaurant: Restaurant
) -> Callable[[Dish], bool]:
    """Words match from their first letters on, because the search runs while the user types.

    As in the search for Genie, a word that dishes use must match the dish itself, or "biryani"
    would list the desserts of a "Biryani Express". Two words of a name mean the restaurant.
    """
    own = {*words(restaurant.name), restaurant.id.casefold()}
    helpers = {t for t in tokens if _begins(t, own | set(words(restaurant.cuisine)))}
    if sum(_begins(t, own) for t in tokens) < 2:
        helpers = {t for t in helpers if not _begins(t, vocabulary)}
    needed = tokens - helpers
    return lambda dish: all(_begins(t, set(words(dish.name))) for t in needed)


def _passes(q: ExploreIn, kitchen: Kitchen, dish: Dish) -> bool:
    return (
        (not q.veg_only or dish.veg_type == "veg")
        and (q.max_price is None or dish.price <= q.max_price)
        and (q.min_spice is None or dish.spice_level >= q.min_spice)
        and (q.max_spice is None or dish.spice_level <= q.max_spice)
        and (q.max_eta_minutes is None or kitchen.eta(dish) <= q.max_eta_minutes)
    )


def load_city(db: Session, user_id: str, q: ExploreIn) -> City:
    if None not in (q.min_spice, q.max_spice) and q.min_spice > q.max_spice:
        raise invalid("min_spice is above max_spice.", "Swap the two, or leave one out.")
    profile = get_profile(db, user_id)
    if profile.city is None or profile.lat is None or profile.lng is None:
        raise invalid("Your profile has no delivery city.", "Set your city in the profile first.")
    rules = effective_rules(profile, active_cart(db, user_id))
    in_city = Restaurant.city == profile.city
    menus: dict[str, list[Dish]] = {}
    for dish in db.scalars(select(Dish).join(Restaurant).where(in_city).order_by(Dish.id)):
        menus.setdefault(dish.restaurant_id, []).append(dish)
    everywhere = [
        Kitchen(r, travel_minutes(profile, r), menus.get(r.id, []))
        for r in db.scalars(select(Restaurant).where(in_city).order_by(Restaurant.id))
    ]

    tokens = set(words(q.query or ""))
    vocabulary: set[str] = set()
    typos: dict[str, str] = {}
    if tokens:  # dish words of every city, also of dishes that nobody sells here
        for name in db.scalars(select(Dish.name).distinct()):
            vocabulary.update(words(name))
        known = {
            w for k in everywhere for w in words(f"{k.restaurant.name} {k.restaurant.cuisine}")
        }
        begun = {t for t in tokens if _begins(t, known | vocabulary)}
        typos = correct_typos(tokens - begun, known, vocabulary)
        tokens = {typos.get(t, t) for t in tokens}

    cuisine = (q.cuisine or "").casefold()
    kitchens, by_name = [], []
    for kitchen in everywhere:
        r = kitchen.restaurant
        if (cuisine and r.cuisine.casefold() != cuisine) or (q.open_now and not r.is_open):
            continue
        fits = [d for d in kitchen.dishes if _passes(q, kitchen, d)]
        named = _dish_matcher(tokens, vocabulary, r)
        if hits := [d for d in fits if named(d)]:
            kitchens.append(Kitchen(r, kitchen.travel, hits))
        elif fits and all(_begins(t, {*words(f"{r.name} {r.cuisine}")}) for t in tokens):
            by_name.append(Kitchen(r, kitchen.travel, fits))  # "biryani" also finds this name
    cuisines = sorted({k.restaurant.cuisine for k in everywhere})
    return City(profile, rules, kitchens, by_name, cuisines, typos)


def _listed(city: City, q: ExploreIn) -> tuple[list[Kitchen], list[tuple[Kitchen, Dish]]]:
    least = q.min_rating or 0
    restaurants = [k for k in city.kitchens + city.by_name if k.restaurant.rating >= least]
    dishes = [(k, d) for k in city.kitchens for d in k.dishes if d.rating >= least]
    return restaurants, dishes


def _shared(city: City, restaurants: int, dishes: int) -> dict:
    return {
        "city": city.profile.city,
        "counts": ExploreCounts(restaurants=restaurants, dishes=dishes),
        "available_cuisines": city.cuisines,
        "searched_as": city.typos,
        "warnings": rule_warnings(city.rules),
    }


def explore_restaurants(db: Session, user_id: str, q: ExploreIn) -> ExploreRestaurantsOut:
    """All matching restaurants. Those that cannot serve this user now come last."""
    city = load_city(db, user_id, q)
    kitchens, dishes = _listed(city, q)
    found = []
    for kitchen in kitchens:
        safe = [d for d in kitchen.dishes if not check_dish(city.rules, d)]
        shown = safe or kitchen.dishes  # price and time of what the user may have, if anything
        found.append(
            ExploreRestaurant(
                **restaurant_out(kitchen.restaurant).model_dump(),
                eta_minutes=min(kitchen.eta(d) for d in shown),
                price_from=min(d.price for d in shown),
                matching_dish_count=len(kitchen.dishes),
                safe_dish_count=len(safe),
            )
        )
    first = {
        "rating": lambda r: (-r.rating, r.eta_minutes),
        "time": lambda r: (r.eta_minutes, -r.rating),
        "price": lambda r: (r.price_from, -r.rating),
    }[q.sort]
    found.sort(key=lambda r: (not (r.is_open and r.safe_dish_count), *first(r), r.id))
    return ExploreRestaurantsOut(**_shared(city, len(kitchens), len(dishes)), restaurants=found)


def explore_dishes(db: Session, user_id: str, q: ExploreDishesIn) -> ExploreDishesOut:
    """One page of all matching dishes. Those that cannot be ordered now come last."""
    city = load_city(db, user_id, q)
    kitchens, dishes = _listed(city, q)
    first = {
        "rating": lambda k, d: (-d.rating, d.price),
        "time": lambda k, d: (k.eta(d), -d.rating),
        "price": lambda k, d: (d.price, -d.rating),
    }[q.sort]
    # The id at the end makes the order the same on every page.
    dishes.sort(key=lambda pair: (not city.orderable(*pair), *first(*pair), pair[1].id))
    start = (q.page - 1) * q.limit
    return ExploreDishesOut(
        **_shared(city, len(kitchens), len(dishes)),
        page=q.page,
        pages=max(1, math.ceil(len(dishes) / q.limit)),
        dishes=[
            ExploreDish(
                **dish_out(d, city.rules, k.travel).model_dump(),
                restaurant=DishKitchen.model_validate(k.restaurant, from_attributes=True),
            )
            for k, d in dishes[start : start + q.limit]
        ],
    )
