"""Thin routes of the pages made for one user. Every rule lives in app/services."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.deps import Auth, Db
from app.schemas import Budget
from app.schemas_personal import DealsOut, FavouriteIds, FavouritesOut
from app.services import deals, favourites

router = APIRouter(prefix="/api")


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
