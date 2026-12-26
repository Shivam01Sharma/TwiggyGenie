"""Taste story: what the user's own past orders say about their taste. Plain counting.

Cancelled orders do not count, and neither do group orders: they are mostly other people's food.
"""

from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Dish, GroupOrder, Order, OrderItem, Restaurant
from app.schemas_personal import TasteCuisine, TasteDish, TasteOut


def get_taste(db: Session, user_id: str) -> TasteOut:
    in_groups = select(GroupOrder.order_id).where(
        GroupOrder.host_id == user_id, GroupOrder.order_id.is_not(None)
    )
    mine = [
        Order.user_id == user_id,
        Order.cancelled_at.is_(None),
        Order.id.not_in(in_groups),
    ]
    orders = db.execute(
        select(Order.id, Order.total, Restaurant.cuisine)
        .join(Restaurant, Restaurant.id == Order.restaurant_id)
        .where(*mine)
        .order_by(Order.placed_at.desc(), Order.id)
    ).all()
    if not orders:
        return TasteOut(orders=0, total_spent=0, dishes=0, cuisine=None, spice=None, dish=None)

    items = db.execute(
        select(OrderItem.name, OrderItem.quantity, Dish.spice_level, Restaurant.cuisine)
        .join(Order, Order.id == OrderItem.order_id)
        .join(Dish, Dish.id == OrderItem.dish_id)
        .join(Restaurant, Restaurant.id == Order.restaurant_id)
        .where(*mine)
        .order_by(Order.placed_at.desc(), Order.id, OrderItem.dish_id)
    ).all()
    # In how many orders, then how many pieces. The newest wins a tie: it is counted first.
    cuisines = Counter(order.cuisine for order in orders)
    in_orders: Counter[str] = Counter()
    pieces: Counter[str] = Counter()
    cuisine_of: dict[str, str] = {}
    for item in items:
        in_orders[item.name] += 1
        pieces[item.name] += item.quantity
        cuisine_of.setdefault(item.name, item.cuisine)
    total = sum(pieces.values())
    cuisine, cuisine_orders = cuisines.most_common(1)[0]
    dish = max(in_orders, key=lambda name: (in_orders[name], pieces[name]))
    return TasteOut(
        orders=len(orders),
        total_spent=sum(order.total for order in orders),
        dishes=total,
        cuisine=TasteCuisine(name=cuisine, orders=cuisine_orders),
        spice=round(sum(item.spice_level * item.quantity for item in items) / total, 1),
        dish=TasteDish(
            name=dish, cuisine=cuisine_of[dish], orders=in_orders[dish], quantity=pieces[dish]
        ),
    )
