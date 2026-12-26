"""Dishes and restaurants a user marked with a heart.

A favourite is only a bookmark. Diet, allergies, opening and the city are checked again at every
look, and again by the cart, so an old heart never makes a dish orderable.
"""

from typing import Literal

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Dish, Favourite, Profile, Restaurant
from app.schemas_commerce import ReasonOut
from app.schemas_explore import DishKitchen
from app.schemas_personal import FavouriteDish, FavouriteIds, FavouriteRestaurant, FavouritesOut
from app.services.common import (
    active_cart,
    dish_out,
    effective_rules,
    get_dish,
    get_profile,
    get_restaurant,
    invalid,
    restaurant_out,
    rule_warnings,
    travel_minutes,
)
from app.services.guardrails import Rules, check_dish, check_open

Kind = Literal["dishes", "restaurants"]
MAX_FAVOURITES = 200


def favourite_ids(db: Session, user_id: str) -> FavouriteIds:
    rows = db.execute(
        select(Favourite.dish_id, Favourite.restaurant_id)
        .where(Favourite.user_id == user_id)
        .order_by(Favourite.created_at.desc(), Favourite.id)
    ).all()
    return FavouriteIds(
        dish_ids=[dish for dish, _ in rows if dish],
        restaurant_ids=[restaurant for _, restaurant in rows if restaurant],
    )


def add_favourite(db: Session, user_id: str, kind: Kind, item_id: str) -> FavouriteIds:
    """Safe to repeat."""
    if kind == "dishes":
        new = Favourite(user_id=user_id, dish_id=get_dish(db, item_id).id)
        saved = db.scalar(_mine(user_id, kind, new.dish_id))
    else:
        restaurant = get_restaurant(db, item_id)
        new = Favourite(user_id=user_id, restaurant_id=restaurant.id, seen_open=restaurant.is_open)
        saved = db.scalar(_mine(user_id, kind, new.restaurant_id))
    if saved is None:
        held = select(func.count()).select_from(Favourite).where(Favourite.user_id == user_id)
        if db.scalar(held) >= MAX_FAVOURITES:
            raise invalid(
                f"You already have {MAX_FAVOURITES} favourites.", "Remove one of them first."
            )
        db.add(new)
        try:
            db.commit()
        except IntegrityError:  # a second click saved it first
            db.rollback()
    return favourite_ids(db, user_id)


def remove_favourite(db: Session, user_id: str, kind: Kind, item_id: str) -> FavouriteIds:
    """Safe to repeat, also for something that never was a favourite."""
    key = item_id.strip().upper()
    db.execute(delete(Favourite).where(Favourite.user_id == user_id, _column(kind) == key[:64]))
    db.commit()
    return favourite_ids(db, user_id)


def _column(kind: Kind):
    return Favourite.dish_id if kind == "dishes" else Favourite.restaurant_id


def _mine(user_id: str, kind: Kind, item_id: str):
    return select(Favourite.id).where(Favourite.user_id == user_id, _column(kind) == item_id)


def _place_problems(profile: Profile, restaurant: Restaurant) -> list[ReasonOut]:
    """Why nothing at all can be ordered there."""
    problems = []
    if closed := check_open(restaurant):
        problems.append(ReasonOut(code=closed.code, message=closed.message))
    if profile.city != restaurant.city:
        problems.append(
            ReasonOut(
                code="OUT_OF_AREA",
                message=f"{restaurant.name} is in {restaurant.city} and does not deliver to you.",
            )
        )
    return problems


def _dish(profile: Profile, rules: Rules, dish: Dish, restaurant: Restaurant) -> FavouriteDish:
    out = dish_out(dish, rules, travel_minutes(profile, restaurant))
    problems = [*out.blocked_reasons, *_place_problems(profile, restaurant)]
    return FavouriteDish(
        **out.model_dump(),
        restaurant=DishKitchen.model_validate(restaurant, from_attributes=True),
        can_order_now=not problems,
        problems=problems,
    )


def _restaurant(
    profile: Profile, rules: Rules, restaurant: Restaurant, menu: list[Dish]
) -> FavouriteRestaurant:
    travel = travel_minutes(profile, restaurant)
    safe = [d for d in menu if not check_dish(rules, d)]
    problems = _place_problems(profile, restaurant)
    if not safe:
        problems.append(
            ReasonOut(code="NOTHING_SAFE", message="No dish here fits your diet and allergies.")
        )
    return FavouriteRestaurant(
        **restaurant_out(restaurant).model_dump(),
        eta_minutes=min(d.prep_minutes for d in safe) + travel
        if safe and travel is not None
        else None,
        price_from=min((d.price for d in safe), default=None),
        matching_dish_count=len(menu),
        safe_dish_count=len(safe),
        can_order_now=not problems,
        problems=problems,
    )


def list_favourites(db: Session, user_id: str) -> FavouritesOut:
    """Newest first, but what can be ordered now comes before the rest."""
    profile = get_profile(db, user_id)
    rules = effective_rules(profile, active_cart(db, user_id))
    fresh = {"populate_existing": True}
    newest = (Favourite.created_at.desc(), Favourite.id)
    dishes = db.execute(
        select(Dish, Restaurant)
        .join(Favourite, Favourite.dish_id == Dish.id)
        .join(Restaurant, Restaurant.id == Dish.restaurant_id)
        .where(Favourite.user_id == user_id)
        .order_by(*newest),
        execution_options=fresh,
    ).all()
    restaurants = db.scalars(
        select(Restaurant)
        .join(Favourite, Favourite.restaurant_id == Restaurant.id)
        .where(Favourite.user_id == user_id)
        .order_by(*newest),
        execution_options=fresh,
    ).all()
    menus: dict[str, list[Dish]] = {r.id: [] for r in restaurants}
    for dish in db.scalars(select(Dish).where(Dish.restaurant_id.in_(menus))):
        menus[dish.restaurant_id].append(dish)
    return FavouritesOut(
        city=profile.city,
        dishes=sorted(
            (_dish(profile, rules, d, r) for d, r in dishes), key=lambda d: not d.can_order_now
        ),
        restaurants=sorted(
            (_restaurant(profile, rules, r, menus[r.id]) for r in restaurants),
            key=lambda r: not r.can_order_now,
        ),
        warnings=rule_warnings(rules),
    )
