"""Small helpers shared by the commerce services."""

import math
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Cart, Dish, Profile, Restaurant
from app.schemas_commerce import DishOut, ReasonOut, RestaurantOut, WarningOut
from app.services.guardrails import Rules, check_dish, dish_allergens
from app.services.normalise import VEGAN, unverified_allergens

_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
ROAD_FACTOR = 1.3
SPEED_KMH = 25
VEGAN_NOTE = (
    "Our data has no vegan label. Vegan here means vegetarian dishes without listed dairy or egg. "
    "Other animal products, such as honey, cannot be checked, so ask the restaurant."
)


def not_found(what: str, suggestion: str) -> AppError:
    return AppError("NOT_FOUND", f"{what} not found.", suggestion, 404)


def invalid(message: str, suggestion: str) -> AppError:
    return AppError("INVALID_INPUT", message, suggestion, 422)


def is_id(value: str) -> bool:
    """Screens ids before they reach SQL (Postgres errors on NUL, for example)."""
    return _ID.fullmatch(value) is not None


def get_restaurant(db: Session, restaurant_id: str) -> Restaurant:
    key = restaurant_id.strip().upper()
    if not is_id(key) or (restaurant := db.get(Restaurant, key)) is None:
        raise not_found("Restaurant", "Use a restaurant id from search results.")
    return restaurant


def get_dish(db: Session, dish_id: str) -> Dish:
    key = dish_id.strip().upper()
    if not is_id(key) or (dish := db.get(Dish, key)) is None:
        raise not_found("Dish", "Use a dish id from search results or a menu.")
    return dish


def get_profile(db: Session, user_id: str, *, lock: bool = False) -> Profile:
    """Always a fresh read. `lock` stops the profile changing until the transaction ends."""
    query = select(Profile).where(Profile.user_id == user_id)
    if lock:
        query = query.with_for_update(read=True)
    return db.scalars(query.execution_options(populate_existing=True)).one()


def active_cart(db: Session, user_id: str) -> Cart | None:
    query = select(Cart).where(Cart.user_id == user_id, Cart.status == "active")
    return db.scalar(query.execution_options(populate_existing=True))


def effective_rules(profile: Profile, cart: Cart | None) -> Rules:
    rules = Rules(profile.diet, tuple(profile.allergens))
    return rules.avoiding(cart.avoid_allergens) if cart else rules


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    lat1, lat2 = math.radians(lat1), math.radians(lat2)
    half_lat, half_lng = (lat2 - lat1) / 2, math.radians(lng2 - lng1) / 2
    a = math.sin(half_lat) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(half_lng) ** 2
    return 2 * 6371 * math.asin(math.sqrt(a))


def travel_minutes(profile: Profile, restaurant: Restaurant) -> int | None:
    """None when the user has no location or the restaurant is in another city."""
    if profile.city != restaurant.city or profile.lat is None or profile.lng is None:
        return None
    km = distance_km(profile.lat, profile.lng, restaurant.lat, restaurant.lng)
    return math.ceil(km * ROAD_FACTOR / SPEED_KMH * 60)


def rule_warnings(rules: Rules) -> list[WarningOut]:
    warnings = []
    if rules.diet is None:
        warnings.append(
            WarningOut(
                code="DIET_NOT_SET",
                message="No diet is set in the profile, so dishes are not filtered by diet.",
            )
        )
    return warnings + unverified_warnings(rules)


def unverified_warnings(rules: Rules) -> list[WarningOut]:
    unverified = [a for a in unverified_allergens(rules.allergens) if a != VEGAN]
    whose = f" for {rules.who}" if rules.who else ""
    vegan = [WarningOut(code="VEGAN_UNVERIFIED", message=VEGAN_NOTE)]
    warnings = vegan if VEGAN in rules.allergens else []
    if not unverified:
        return warnings
    return warnings + [
        WarningOut(
            code="ALLERGEN_UNVERIFIED",
            message=f"Our data cannot verify{whose}: {', '.join(unverified)}. Only dish names were "
            "checked, so confirm with the restaurant.",
        )
    ]


def restaurant_out(restaurant: Restaurant) -> RestaurantOut:
    # `about` is built from structured fields; the raw description is untrusted.
    return RestaurantOut(
        id=restaurant.id,
        name=restaurant.name,
        city=restaurant.city,
        cuisine=restaurant.cuisine,
        about=f"{restaurant.cuisine} restaurant in {restaurant.city}, "
        f"rated {restaurant.rating}, hours {restaurant.open_hours}.",
        rating=restaurant.rating,
        open_hours=restaurant.open_hours,
        is_open=restaurant.is_open,
        price_band=restaurant.price_band,
    )


def dish_out(dish: Dish, rules: Rules, travel: int | None) -> DishOut:
    reasons = check_dish(rules, dish)
    return DishOut(
        id=dish.id,
        name=dish.name,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=dish_allergens(dish),
        price=dish.price,
        prep_minutes=dish.prep_minutes,
        rating=dish.rating,
        eta_minutes=None if travel is None else dish.prep_minutes + travel,
        safe_for_you=not reasons,
        blocked_reasons=[ReasonOut(code=r.code, message=r.message) for r in reasons],
    )
