"""The user's usual order per restaurant, from their own past orders, re-checked for today."""

from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Dish, GroupOrder, Restaurant
from app.schemas_commerce import OrderOut, UsualItemOut, UsualOut
from app.services.common import active_cart, effective_rules, get_profile
from app.services.guardrails import check_dish, check_open
from app.services.normalise import words
from app.services.orders import list_orders

LOOK_BACK = 50


def usual_orders(
    db: Session, user_id: str, text: str = "", avoid: list[str] | None = None, limit: int = 3
) -> list[UsualOut]:
    """The most repeated basket at each restaurant; the newest wins a tie.

    Restaurants named in `text` come first, then the most recent. Cancelled orders do not count,
    and neither do group orders: they are mostly other people's dishes.
    """
    in_groups = set(db.scalars(select(GroupOrder.order_id).where(GroupOrder.host_id == user_id)))
    by_restaurant: dict[str, list[OrderOut]] = {}
    for order in list_orders(db, user_id, limit=LOOK_BACK):  # newest first
        if order.status != "CANCELLED" and order.id not in in_groups:
            by_restaurant.setdefault(order.restaurant_id, []).append(order)
    if not by_restaurant:
        return []

    mentioned = set(words(text))

    def named(restaurant_id: str) -> int:
        return len(mentioned & set(words(by_restaurant[restaurant_id][0].restaurant_name)))

    chosen = sorted(by_restaurant, key=named, reverse=True)[:limit]  # stable: keeps recency
    baskets: dict[str, tuple[frozenset[tuple[str, int]], int]] = {}
    for restaurant_id in chosen:
        counts = Counter(
            frozenset((i.dish_id, i.quantity) for i in order.items)
            for order in by_restaurant[restaurant_id]
        )
        baskets[restaurant_id] = counts.most_common(1)[0]  # insertion order breaks ties

    dish_ids = {dish_id for basket, _ in baskets.values() for dish_id, _ in basket}
    dishes = {d.id: d for d in db.scalars(select(Dish).where(Dish.id.in_(dish_ids)))}
    restaurants = {r.id: r for r in db.scalars(select(Restaurant).where(Restaurant.id.in_(chosen)))}
    profile = get_profile(db, user_id)
    rules = effective_rules(profile, active_cart(db, user_id)).avoiding(avoid or [])

    result = []
    for restaurant_id, (basket, times) in baskets.items():
        restaurant = restaurants[restaurant_id]
        problems = [r.message for r in [check_open(restaurant)] if r]
        if profile.city != restaurant.city:
            problems.append(f"{restaurant.name} does not deliver to {profile.city}.")
        items = []
        for dish_id, quantity in sorted(basket):
            dish = dishes[dish_id]
            problems += [r.message for r in check_dish(rules, dish)]
            items.append(
                UsualItemOut(
                    dish_id=dish_id, name=dish.name, quantity=quantity, price_now=dish.price
                )
            )
        result.append(
            UsualOut(
                restaurant_id=restaurant_id,
                restaurant_name=restaurant.name,
                times_ordered=times,
                items=items,
                total_now=sum(i.price_now * i.quantity for i in items),
                can_order_now=not problems,
                problems=problems,
            )
        )
    return result
