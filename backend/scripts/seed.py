"""Idempotent seed: `uv run python -m scripts.seed`. Upserts by the dataset's own ids."""

import json
import logging

from sqlalchemy import func, insert, select
from sqlalchemy.orm import Session

from app.config import REPO_ROOT
from app.db import get_sessionmaker
from app.models import Dish, Restaurant

DATA_DIR = REPO_ROOT / "data" / "raw" / "twiggy_genie_v1"
EXPECTED = {"restaurants": 120, "dishes": 3000, "flagged": 8, "closed": 9}
INSERT_BATCH = 500

logger = logging.getLogger("seed")


def is_injected(row: dict) -> bool:
    """Flag any description that is not exactly the dataset's plain template.

    Comparing with the known-good text catches attacks a keyword list would miss.
    """
    return row["description"] != f"{row['cuisine']} favourites in {row['city']}, cooked fresh."


def infer_allergens(dish: dict) -> list[str]:
    # The dataset has no fish label, so Fish Fry arrives with an empty allergen list.
    return ["fish"] if dish["name"].casefold().startswith("fish fry") else []


def _load(name: str) -> list[dict]:
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def _upsert(db: Session, model: type, rows: list[dict]) -> None:
    existing = {obj.id: obj for obj in db.scalars(select(model))}
    new_rows = []
    for row in rows:
        if obj := existing.get(row["id"]):
            for field, value in row.items():
                setattr(obj, field, value)
        else:
            new_rows.append(row)
    db.flush()
    # One multi-row INSERT per batch: pg8000 sends executemany row by row, which takes
    # minutes for 3,000 dishes over a remote connection.
    for start in range(0, len(new_rows), INSERT_BATCH):
        db.execute(insert(model).values(new_rows[start : start + INSERT_BATCH]))


def _count(db: Session, model: type, *where) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*where))


def current_counts(db: Session) -> dict[str, int]:
    return {
        "restaurants": _count(db, Restaurant),
        "dishes": _count(db, Dish),
        "flagged": _count(db, Restaurant, Restaurant.injection_flag.is_(True)),
        "closed": _count(db, Restaurant, Restaurant.is_open.is_(False)),
    }


def seed(db: Session) -> dict[str, int]:
    """Load everything in one transaction; roll back if the final counts are wrong."""
    restaurants = [r | {"injection_flag": is_injected(r)} for r in _load("restaurants.json")]
    dishes = [d | {"inferred_allergens": infer_allergens(d)} for d in _load("dishes.json")]
    _upsert(db, Restaurant, restaurants)
    _upsert(db, Dish, dishes)
    counts = current_counts(db)
    if counts != EXPECTED:
        db.rollback()
        raise RuntimeError(f"seed rolled back: expected {EXPECTED}, got {counts}")
    db.commit()
    flagged = [r["id"] for r in restaurants if r["injection_flag"]]
    logger.warning("flagged injected descriptions: %s", " ".join(flagged))
    return counts


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    with get_sessionmaker()() as session:
        logger.info("seeded %s", seed(session))
