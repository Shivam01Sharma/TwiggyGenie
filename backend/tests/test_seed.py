import json

import pytest
from alembic import command
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session, undefer

from app.constants import CITY_CENTRES
from app.db import Base
from app.models import Dish, Restaurant
from scripts import seed as seed_module
from scripts.seed import DATA_DIR, seed

FLAGGED = {"R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"}
CLOSED = {"R013", "R026", "R039", "R052", "R065", "R078", "R091", "R104", "R117"}


@pytest.fixture(scope="module", autouse=True)
def seeded_twice():
    from app.db import get_sessionmaker

    for _ in range(2):
        with get_sessionmaker()() as session:
            seed(session)


def test_models_match_migration(database):
    command.check(database)  # raises if the models have drifted


def test_counts_after_seeding_twice(db):
    assert db.scalar(select(func.count()).select_from(Restaurant)) == 120
    assert db.scalar(select(func.count()).select_from(Dish)) == 3000


def test_flagged_and_closed(db):
    flagged = select(Restaurant.id).where(Restaurant.injection_flag.is_(True))
    closed = select(Restaurant.id).where(Restaurant.is_open.is_(False))
    assert set(db.scalars(flagged)) == FLAGGED
    assert set(db.scalars(closed)) == CLOSED


@pytest.mark.parametrize("model,file", [(Restaurant, "restaurants.json"), (Dish, "dishes.json")])
def test_every_row_matches_source(db, model, file):
    source = json.loads((DATA_DIR / file).read_text(encoding="utf-8"))
    query = select(model)
    if model is Restaurant:  # normal queries never load the untrusted description
        query = query.options(undefer(Restaurant.description))
    stored = {obj.id: obj for obj in db.scalars(query)}
    assert source[0]["id"] in ("R001", "D0001")
    for row in source:
        assert {k: getattr(stored[row["id"]], k) for k in row} == row


def test_fish_inferred_only_for_fish_fry(db):
    for dish in db.scalars(select(Dish)):
        assert dish.inferred_allergens == (["fish"] if "Fish Fry" in dish.name else [])


def test_reseed_repairs_changed_rows(db):
    db.get(Restaurant, "R001").is_open = False
    db.commit()
    seed(db)
    assert db.get(Restaurant, "R001").is_open is True


def test_wrong_counts_roll_back(db, monkeypatch):
    monkeypatch.setitem(seed_module.EXPECTED, "closed", 10)
    db.get(Restaurant, "R001").name = "changed"
    with pytest.raises(RuntimeError):
        seed(db)
    assert db.get(Restaurant, "R001").name == "Chaat Hub 1"


def test_city_centres_inside_restaurant_bounds(db):
    lat, lng = Restaurant.lat, Restaurant.lng
    query = select(
        Restaurant.city, func.min(lat), func.max(lat), func.min(lng), func.max(lng)
    ).group_by(Restaurant.city)
    bounds = {row[0]: row[1:] for row in db.execute(query)}
    assert bounds.keys() == CITY_CENTRES.keys()
    for city, (lat_min, lat_max, lng_min, lng_max) in bounds.items():
        centre = CITY_CENTRES[city]
        assert lat_min <= centre.lat <= lat_max and lng_min <= centre.lng <= lng_max


def test_fresh_seed_uses_few_round_trips():
    """Row-by-row inserts took minutes on remote Postgres."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    inserts = []

    @event.listens_for(engine, "before_cursor_execute")
    def record(_conn, _cursor, statement, _params, _context, executemany):
        if statement.startswith("INSERT"):
            inserts.append(executemany)

    with Session(engine) as session:
        assert seed(session) == seed_module.EXPECTED
    engine.dispose()
    assert inserts == [False] * 7  # 1 restaurant batch + 6 dish batches
