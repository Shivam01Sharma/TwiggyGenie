"""Thin routes of the pages made for one user. Every rule lives in app/services."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.deps import Auth, Db
from app.schemas import Budget
from app.schemas_personal import DealsOut
from app.services import deals

router = APIRouter(prefix="/api")


@router.get("/deals")
def get_deals(auth: Auth, db: Db, budget: Annotated[Budget | None, Query()] = None) -> DealsOut:
    return deals.get_deals(db, auth.user.id, budget)
