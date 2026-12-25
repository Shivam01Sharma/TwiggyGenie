"""The saved eval results. Public, and only what is in the result files."""

from fastapi import APIRouter

from app.schemas import EvalsOut
from app.services.eval_results import saved_results

router = APIRouter(prefix="/api")


@router.get("/evals")
def evals() -> EvalsOut:
    return saved_results()
