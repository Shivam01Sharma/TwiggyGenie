from sqlalchemy import delete

from app.models import Dish
from scripts import release
from scripts.seed import EXPECTED, current_counts, seed


def test_release_seeds_only_when_data_is_missing(db, monkeypatch):
    calls = []
    monkeypatch.setattr(release, "seed", lambda session: calls.append(1) or seed(session))
    db.execute(delete(Dish).where(Dish.id == "D0001"))
    db.commit()
    release.main()
    release.main()
    assert calls == [1]
    assert current_counts(db) == EXPECTED
