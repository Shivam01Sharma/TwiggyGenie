"""Everything on the home page, in one answer. A new user gets picks, deals and restaurants."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import GroupOrder
from app.schemas_commerce import OrderOut
from app.schemas_explore import ExploreIn, ExploreRestaurant
from app.schemas_personal import HomeOut, OrderAgain, PastItem, Pick
from app.services.common import restaurant_out, rule_warnings
from app.services.deals import Offer, biggest_savings, deal_out, offers
from app.services.explore import City, load_city
from app.services.favourites import list_favourites
from app.services.orders import list_orders
from app.services.reorder import look_again, why_not
from app.services.suggestions import plain_name, suggest
from app.services.weather import Weather

LOOK_BACK = 50
MAX_USUAL = 2
MAX_AGAIN = 3
ROW = 4  # cards in one row of a wide screen


def _order_card(db: Session, city: City, order: OrderOut, times: int) -> OrderAgain:
    today = look_again(db, city.rules, order)
    problem = why_not(city.profile, today)
    left_out = [reason.message for dish in today.left_out for reason in dish.reasons]
    return OrderAgain(
        order_id=order.id,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant_name,
        placed_at=order.placed_at,
        items=[PastItem(dish_id=i.dish_id, name=i.name, quantity=i.quantity) for i in order.items],
        times_ordered=times,
        total_then=order.total,
        total_now=today.total,
        can_order_now=problem is None,
        problems=[problem.message] if problem else left_out,
    )


def _past_orders(
    db: Session, user_id: str, city: City
) -> tuple[list[OrderAgain], list[OrderAgain]]:
    """The usual ones and the other recent ones, each basket once.

    Cancelled orders do not count, and neither do group orders: they are mostly other people's.
    """
    in_groups = set(db.scalars(select(GroupOrder.order_id).where(GroupOrder.host_id == user_id)))
    baskets: dict[frozenset[tuple[str, int]], list[OrderOut]] = {}
    for order in list_orders(db, user_id, limit=LOOK_BACK):  # newest first
        if order.status == "DELIVERED" and order.id not in in_groups:
            basket = frozenset((item.dish_id, item.quantity) for item in order.items)
            baskets.setdefault(basket, []).append(order)
    often = sorted((b for b in baskets.values() if len(b) > 1), key=len, reverse=True)[:MAX_USUAL]
    rest = [b for b in baskets.values() if b not in often][:MAX_AGAIN]
    usual, again = (
        [_order_card(db, city, orders[0], len(orders)) for orders in part] for part in (often, rest)
    )
    return usual, again


def _picks(
    db: Session,
    user_id: str,
    city: City,
    found: list[Offer],
    weather: Weather | None,
    now: datetime | None,
) -> tuple[str, list[Pick]]:
    """The best rated dish on sale for every idea of this hour and this weather."""
    suggested = suggest(db, user_id, weather, now, most=ROW)
    best: dict[str, Offer] = {}
    for offer in sorted(found, key=lambda o: (-o.dish.rating, o.dish.price, o.dish.id)):
        best.setdefault(plain_name(offer.dish.name), offer)
    return suggested.meal, [
        Pick(dish=deal_out(city, best[idea.dish]), because=idea.because)
        for idea in suggested.ideas
        if idea.dish in best
    ]


def _restaurants(city: City) -> list[ExploreRestaurant]:
    result = []
    for kitchen in sorted(city.kitchens, key=lambda k: (-k.restaurant.rating, k.travel)):
        safe = [dish for dish in kitchen.dishes if city.orderable(kitchen, dish)]
        if safe and len(result) < ROW:
            result.append(
                ExploreRestaurant(
                    **restaurant_out(kitchen.restaurant).model_dump(),
                    eta_minutes=min(kitchen.eta(d) for d in safe),
                    price_from=min(d.price for d in safe),
                    matching_dish_count=len(kitchen.dishes),
                    safe_dish_count=len(safe),
                )
            )
    return result


def get_home(
    db: Session, user_id: str, weather: Weather | None = None, now: datetime | None = None
) -> HomeOut:
    city = load_city(db, user_id, ExploreIn())
    found = offers(city)
    meal, picks = _picks(db, user_id, city, found, weather, now)
    usual, again = _past_orders(db, user_id, city)
    favourites = list_favourites(db, user_id)
    return HomeOut(
        city=city.profile.city,
        meal=meal,
        weather={"temperature": weather.temperature, "kind": weather.kind} if weather else None,
        picks=picks,
        usual=usual,
        again=again,
        deals=[deal_out(city, offer) for offer in biggest_savings(found, ROW)],
        restaurants=_restaurants(city),
        favourite_dishes=favourites.dishes[:ROW],
        favourite_restaurants=favourites.restaurants[:ROW],
        warnings=rule_warnings(city.rules),
    )
