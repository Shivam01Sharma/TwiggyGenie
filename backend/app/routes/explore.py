"""The lists of the Explore pages. Rules and filters live in app/services/explore.py."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.deps import Auth, Db
from app.schemas_explore import (
    ExploreDishesIn,
    ExploreDishesOut,
)
from app.services import explore

router = APIRouter(prefix="/api/explore")


@router.get("/dishes")
def list_dishes(q: Annotated[ExploreDishesIn, Query()], auth: Auth, db: Db) -> ExploreDishesOut:
    return explore.explore_dishes(db, auth.user.id, q)
