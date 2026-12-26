"""Thin routes of the pages made for one user. Every rule lives in app/services."""

from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import Field

from app.deps import Auth, Db
from app.schemas import Allergens, Budget
from app.schemas_commerce import CartOut
from app.schemas_personal import (
    DealsOut,
    FavouriteIds,
    FavouritesOut,
    FeastCartIn,
    FeastIn,
    FeastOut,
    HomeOut,
    NotificationsOut,
    PassportOut,
    ReadIn,
    ReorderIn,
    ReorderOut,
    TasteOut,
    WishOut,
)
from app.services import (
    deals,
    favourites,
    feast,
    home,
    notifications,
    passport,
    reorder,
    taste,
    wish,
)
from app.services.weather import weather_in

router = APIRouter(prefix="/api")


@router.get("/home")
def get_home(auth: Auth, db: Db) -> HomeOut:
    return home.get_home(db, auth.user.id, weather_in(auth.user.profile.city))


@router.get("/wish")
def make_wish(
    auth: Auth,
    db: Db,
    budget: Annotated[Budget | None, Query()] = None,
    seen: Annotated[list[Annotated[str, Field(max_length=64)]], Query(max_length=60)] = (),
) -> WishOut:
    return wish.make_wish(db, auth.user.id, budget, seen, weather_in(auth.user.profile.city))


@router.post("/feasts")
def plan_feast(body: FeastIn, auth: Auth, db: Db) -> FeastOut:
    return feast.plan_feast(db, auth.user.id, body)


@router.post("/feasts/cart")
def feast_to_cart(body: FeastCartIn, auth: Auth, db: Db) -> CartOut:
    return feast.feast_to_cart(db, auth.user.id, body)


@router.get("/passport/{dish_id}")
def get_passport(
    dish_id: str, auth: Auth, db: Db, avoid: Annotated[Allergens, Query()] = ()
) -> PassportOut:
    return passport.get_passport(db, auth.user.id, dish_id, avoid)


@router.get("/taste")
def get_taste(auth: Auth, db: Db) -> TasteOut:
    return taste.get_taste(db, auth.user.id)


@router.get("/deals")
def get_deals(auth: Auth, db: Db, budget: Annotated[Budget | None, Query()] = None) -> DealsOut:
    return deals.get_deals(db, auth.user.id, budget)


@router.get("/favourites")
def list_favourites(auth: Auth, db: Db) -> FavouritesOut:
    return favourites.list_favourites(db, auth.user.id)


@router.get("/favourites/ids")
def favourite_ids(auth: Auth, db: Db) -> FavouriteIds:
    return favourites.favourite_ids(db, auth.user.id)


@router.put("/favourites/{kind}/{item_id}")
def add_favourite(kind: favourites.Kind, item_id: str, auth: Auth, db: Db) -> FavouriteIds:
    return favourites.add_favourite(db, auth.user.id, kind, item_id)


@router.delete("/favourites/{kind}/{item_id}")
def remove_favourite(kind: favourites.Kind, item_id: str, auth: Auth, db: Db) -> FavouriteIds:
    return favourites.remove_favourite(db, auth.user.id, kind, item_id)


@router.get("/notifications")
def list_notifications(auth: Auth, db: Db) -> NotificationsOut:
    return notifications.list_notifications(db, auth.user.id)


@router.post("/notifications/read")
def mark_read(body: ReadIn, auth: Auth, db: Db) -> NotificationsOut:
    return notifications.mark_read(db, auth.user.id, body.ids)


@router.post("/orders/{order_id}/reorder")
def order_again(order_id: str, body: ReorderIn, auth: Auth, db: Db) -> ReorderOut:
    return reorder.order_again(db, auth.user.id, order_id, body.replace_cart)
