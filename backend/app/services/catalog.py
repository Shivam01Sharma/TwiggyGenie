"""Restaurant search and menus. At most five queries per search, whatever the number of results."""

import re
from collections import defaultdict
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Dish, Restaurant
from app.schemas_commerce import MenuIn, MenuOut, SearchIn, SearchOut, SearchResult, WarningOut
from app.services.common import (
    active_cart,
    dish_out,
    effective_rules,
    get_profile,
    get_restaurant,
    invalid,
    restaurant_out,
    rule_warnings,
    travel_minutes,
)
from app.services.guardrails import check_dish, dish_allergens, left_out_note
from app.services.normalise import (
    VEGAN,
    VEGAN_WORDS,
    correct_typos,
    normalise_allergens,
    split_cheap,
    split_limits,
    split_taste,
    words,
)

DISHES_PER_RESULT = 3
SIMILAR_NAMES = 3
CLOSED_NAMES = 3
VEG_WORDS = {"veg", "vegetarian"}
_BETWEEN_DISHES = re.compile(r"[,;/&+]|\b(?:and|or|aur)\b", re.IGNORECASE)


def _text_matches(
    tokens: set[str], vocabulary: set[str], restaurant: Restaurant, dishes: list[Dish]
) -> list[Dish]:
    """Dishes matching every word, using the dish name first, then restaurant name and cuisine.

    Only the best-matching dishes are kept, so "biryani" at a Biryani restaurant returns
    biryanis and not everything else it sells. `vocabulary` is every word used in a dish name:
    such a word must match the dish itself, or "chicken biryani" would return any chicken dish
    at "Biryani Express". Two or more words of a restaurant's name mean the restaurant is meant.
    """
    if not tokens:
        return dishes
    name_words = {*words(restaurant.name), restaurant.id.casefold()}
    helpers = name_words | set(words(restaurant.cuisine))
    if len(tokens & name_words) < 2:
        helpers -= vocabulary
    needed = tokens - helpers
    hits = {}
    for dish in dishes:
        name = set(words(dish.name))
        if needed <= name:
            hits[dish.id] = len(tokens & name)
    best = max(hits.values(), default=0)
    return [d for d in dishes if hits.get(d.id) == best]


def _passes(q: SearchIn, dish: Dish, travel: int) -> bool:
    """Every dish filter, checked on one dish."""
    return (
        (not q.veg_only or dish.veg_type == "veg")
        and (q.max_price is None or dish.price <= q.max_price)
        and (q.min_spice is None or dish.spice_level >= q.min_spice)
        and (q.max_spice is None or dish.spice_level <= q.max_spice)
        and (q.max_eta_minutes is None or dish.prep_minutes + travel <= q.max_eta_minutes)
    )


def _similar_names(tokens: set[str], restaurants: list[Restaurant]) -> list[str]:
    """Open restaurants sharing the most words with a name that does not exist."""
    shared = {
        r.id: len(tokens & (set(words(r.name)) - set(words(r.cuisine))))
        for r in restaurants
        if r.is_open
    }
    close = [r for r in restaurants if shared.get(r.id)]
    # A number tells two branches apart better than a common word such as "House".
    numbers = {t for t in tokens if t.isdigit()}
    close.sort(key=lambda r: (not numbers & set(words(r.name)), -shared[r.id], -r.rating, r.id))
    return [f"{r.name} ({r.id}, {r.cuisine})" for r in close[:SIMILAR_NAMES]]


def _several_dishes(
    text: str, vocabulary: set[str], known: set[str], menus: list[tuple[Restaurant, list[Dish]]]
) -> str | None:
    """What to say about "idli and vada": no dish has both names, but each one may exist."""
    parts = [part for part in map(str.strip, _BETWEEN_DISHES.split(text)) if words(part)]
    found, missing = [], []
    for part in parts:
        tokens = set(words(part))
        typos = correct_typos(tokens, known, vocabulary)
        tokens = {typos.get(t, t) for t in tokens}
        exists = any(_text_matches(tokens, vocabulary, r, dishes) for r, dishes in menus)
        (found if exists else missing).append(f'"{part}"')
    if len(parts) < 2 or not found:
        return None
    message = f"This search takes one dish at a time. Search again for {', then '.join(found)}."
    return f"{message} Nothing matches {', '.join(missing)}." if missing else message


def search_restaurants(db: Session, user_id: str, q: SearchIn) -> SearchOut:
    profile = get_profile(db, user_id)
    if profile.city is None or profile.lat is None or profile.lng is None:
        raise invalid("Your profile has no delivery city.", "Set your city in the profile first.")
    if q.city and q.city != profile.city:
        raise invalid(
            f"This user's delivery city is {profile.city}, so {q.city} cannot be searched.",
            f"Search without city, or ask the user to change it to {q.city} in their profile.",
        )
    rules = effective_rules(profile, active_cart(db, user_id)).avoiding(q.exclude_allergens)
    in_city = Restaurant.city == profile.city
    restaurants = list(db.scalars(select(Restaurant).where(in_city)))
    menus: dict[str, list[Dish]] = defaultdict(list)
    for dish in db.scalars(select(Dish).join(Restaurant).where(in_city).order_by(Dish.id)):
        menus[dish.restaurant_id].append(dish)

    query = q.query or ""
    if VEGAN_WORDS.search(query):  # "vegan biryani": a restriction, not a part of the name
        query = VEGAN_WORDS.sub(" ", query)
        rules = rules.avoiding(normalise_allergens([VEGAN]))
    text, price, minutes = split_limits(query)
    # The stricter of the words and the filters: neither may loosen the other.
    limits = {
        "max_price": min((n for n in (price, q.max_price) if n is not None), default=None),
        "max_eta_minutes": min(
            (n for n in (minutes, q.max_eta_minutes) if n is not None), default=None
        ),
    }
    q = q.model_copy(update=limits)
    text, cheapest = split_cheap(text)
    text, min_spice, max_spice = split_taste(text)
    if q.min_spice is None and q.max_spice is None:  # explicit filters win over words
        q = q.model_copy(update={"min_spice": min_spice, "max_spice": max_spice})
    tokens = set(words(text))
    if tokens and tokens <= VEG_WORDS:  # "veg food", but not "veg biryani", which is a dish
        tokens, q = set(), q.model_copy(update={"veg_only": True})
    cuisine = set(words(q.cuisine or ""))
    vocabulary: set[str] = set()
    if tokens:  # from every city: "biryani" is a dish word even where nobody sells it
        for name in db.scalars(select(Dish.name).distinct()):
            vocabulary.update(words(name))
    known = {w for r in restaurants for w in words(f"{r.name} {r.cuisine}")}
    typos = correct_typos(tokens, known, vocabulary)
    tokens = {typos.get(t, t) for t in tokens}
    text_matches = 0
    blocked: list[Dish] = []
    closed: list[Restaurant] = []
    found: list[tuple[tuple, SearchResult]] = []
    for restaurant in restaurants:
        if not cuisine <= set(words(restaurant.cuisine)):
            continue
        candidates = _text_matches(tokens, vocabulary, restaurant, menus[restaurant.id])
        text_matches += len(candidates)
        if q.min_rating is not None and restaurant.rating < q.min_rating:
            continue
        travel = travel_minutes(profile, restaurant)
        candidates = [d for d in candidates if _passes(q, d, travel)]
        if candidates and not restaurant.is_open and not q.include_closed:
            closed.append(restaurant)
            continue
        safe = [d for d in candidates if not check_dish(rules, d)]
        blocked += [d for d in candidates if d not in safe]
        if not safe:
            continue
        safe.sort(key=lambda d: (d.price if cheapest else 0, -d.rating, d.price, d.id))
        result = SearchResult(
            **restaurant_out(restaurant).model_dump(),
            eta_minutes=min(d.prep_minutes for d in safe) + travel,
            matching_dish_count=len(safe),
            dishes=[dish_out(d, rules, travel) for d in safe[:DISHES_PER_RESULT]],
        )
        name_hits = len(tokens & set(words(safe[0].name)))
        price = safe[0].price if cheapest else 0
        key = (not restaurant.is_open, -name_hits, price, -restaurant.rating, result.eta_minutes)
        found.append(((*key, restaurant.id), result))
    found.sort(key=lambda pair: pair[0])

    if found:
        match = "restaurant matches" if len(found) == 1 else "restaurants match"
        message = f"{len(found)} {match} in {profile.city}."
    elif not text_matches:
        served = [(r, menus[r.id]) for r in restaurants if cuisine <= set(words(r.cuisine))]
        several = _several_dishes(text, vocabulary, known, served)
        message = several or (
            f"Nothing in {profile.city} matches that dish, restaurant or cuisine."
        )
        if not several and (similar := _similar_names(tokens, restaurants)):
            message += f" Open restaurants with a similar name: {', '.join(similar)}."
    else:
        message = f"No open restaurant in {profile.city} has a safe dish matching every filter."
    if typos:
        meant = ", ".join(f'"{new}" for "{old}"' for old, new in sorted(typos.items()))
        message += f" Searched {meant}."
    if blocked:
        message += f" {left_out_note(rules, blocked)}"
    if closed:
        names = ", ".join(f"{r.name} ({r.id})" for r in closed[:CLOSED_NAMES])
        more = f" and {len(closed) - CLOSED_NAMES} more" if len(closed) > CLOSED_NAMES else ""
        message += f" Closed right now, so not listed: {names}{more}."
    return SearchOut(
        city=profile.city,
        total_matches=len(found),
        restaurants=[result for _, result in found[: q.limit]],
        message=message,
        available_cuisines=sorted({r.cuisine for r in restaurants}),
        warnings=rule_warnings(rules),
    )


def dish_kinds(db: Session) -> list[dict[str, Any]]:
    """One dish for every name in the data, with what the diet and allergy rules look at."""
    first = select(func.min(Dish.id)).group_by(Dish.name, Dish.veg_type, Dish.jain_friendly)
    return [
        {
            "name": dish.name,
            "veg_type": dish.veg_type,
            "jain_friendly": dish.jain_friendly,
            "allergens": dish_allergens(dish),
        }
        for dish in db.scalars(select(Dish).where(Dish.id.in_(first)))
    ]


def get_menu(db: Session, user_id: str, restaurant_id: str, q: MenuIn) -> MenuOut:
    restaurant = get_restaurant(db, restaurant_id)
    profile = get_profile(db, user_id)
    rules = effective_rules(profile, active_cart(db, user_id))
    travel = travel_minutes(profile, restaurant)
    text, cheapest = split_cheap(q.query or "")
    tokens = set(words(text))
    query = select(Dish).where(Dish.restaurant_id == restaurant.id).order_by(Dish.id)
    menu = list(db.scalars(query))
    matching = [
        d
        for d in menu
        if tokens <= set(words(d.name))
        and (q.min_spice is None or d.spice_level >= q.min_spice)
        and (q.max_spice is None or d.spice_level <= q.max_spice)
    ]
    hidden = [d for d in matching if check_dish(rules, d)] if q.only_safe else []
    shown = [d for d in matching if d not in hidden]
    if cheapest:
        shown.sort(key=lambda d: (d.price, d.id))
    message = f"Showing {len(shown)} of {len(menu)} dishes."
    if not matching:
        message = f"None of the {len(menu)} dishes here match. Leave out the filters to see all."
    if hidden:
        message += f" {left_out_note(rules, hidden)}"
    warnings = rule_warnings(rules)
    if not restaurant.is_open:
        warnings.append(
            WarningOut(
                code="RESTAURANT_CLOSED",
                message=f"{restaurant.name} is closed right now, so nothing can be ordered.",
            )
        )
    if profile.city and profile.city != restaurant.city:
        warnings.append(
            WarningOut(
                code="OUT_OF_AREA",
                message=f"{restaurant.name} is in {restaurant.city} and does not deliver to "
                f"{profile.city}.",
            )
        )
    return MenuOut(
        restaurant=restaurant_out(restaurant),
        dishes=[dish_out(d, rules, travel) for d in shown],
        message=message,
        warnings=warnings,
    )
