"""Thin routes: every rule lives in app/services."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.deps import Auth, Db
from app.schemas_commerce import (
    CartAddIn,
    CartOut,
    MenuIn,
    MenuOut,
    OrderOut,
    PlaceIn,
    PlaceOut,
    PreviewOut,
    SearchIn,
    SearchOut,
    SuggestionsOut,
)
from app.services import cart, catalog, orders, suggestions
from app.services.weather import weather_in

router = APIRouter(prefix="/api")


@router.get("/restaurants")
def search_restaurants(q: Annotated[SearchIn, Query()], auth: Auth, db: Db) -> SearchOut:
    return catalog.search_restaurants(db, auth.user.id, q)


@router.get("/restaurants/{restaurant_id}/menu")
def get_menu(restaurant_id: str, q: Annotated[MenuIn, Query()], auth: Auth, db: Db) -> MenuOut:
    return catalog.get_menu(db, auth.user.id, restaurant_id, q)


@router.get("/suggestions")
def suggest(auth: Auth, db: Db) -> SuggestionsOut:
    weather = weather_in(auth.user.profile.city)
    return suggestions.suggest(db, auth.user.id, weather)


@router.get("/cart")
def view_cart(auth: Auth, db: Db) -> CartOut:
    return cart.view_cart(db, auth.user.id)


@router.post("/cart/items")
def add_to_cart(body: CartAddIn, auth: Auth, db: Db) -> CartOut:
    return cart.add_to_cart(db, auth.user.id, body)


@router.delete("/cart/items/{dish_id}")
def remove_from_cart(dish_id: str, auth: Auth, db: Db) -> CartOut:
    return cart.remove_item(db, auth.user.id, dish_id)


@router.post("/orders/preview")
def preview_order(auth: Auth, db: Db) -> PreviewOut:
    return orders.preview_order(db, auth.user.id)


@router.post("/orders")
def place_order(body: PlaceIn, auth: Auth, db: Db) -> PlaceOut:
    return orders.place_order(db, auth.user.id, body.confirmation_id)


@router.get("/orders")
def list_orders(
    auth: Auth, db: Db, limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[OrderOut]:
    return orders.list_orders(db, auth.user.id, limit=limit)


@router.get("/orders/{order_id}")
def track_order(order_id: str, auth: Auth, db: Db) -> OrderOut:
    return orders.track_order(db, auth.user.id, order_id)


@router.post("/orders/{order_id}/cancel")
def cancel_order(order_id: str, auth: Auth, db: Db) -> OrderOut:
    return orders.cancel_order(db, auth.user.id, order_id)
