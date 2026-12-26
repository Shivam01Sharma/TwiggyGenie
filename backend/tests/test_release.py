from sqlalchemy import delete, select, union

from app.models import CartItem, Dish, GroupItem, OrderItem
from scripts import release
from scripts.seed import EXPECTED, current_counts, seed


def test_release_seeds_only_when_data_is_missing(db, monkeypatch):
    seed(db)
    calls = []
    monkeypatch.setattr(release, "seed", lambda session: calls.append(1) or seed(session))
    # Other tests may have ordered D0001, so remove a dish that nothing refers to.
    used = union(*(select(table.dish_id) for table in (CartItem, GroupItem, OrderItem)))
    dish_id = db.scalar(select(Dish.id).where(Dish.id.not_in(used)).order_by(Dish.id).limit(1))
    db.execute(delete(Dish).where(Dish.id == dish_id))
    db.commit()
    release.main()
    release.main()
    assert calls == [1]
    assert current_counts(db) == EXPECTED
