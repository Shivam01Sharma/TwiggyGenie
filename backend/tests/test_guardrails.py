import pytest

from app.errors import AppError
from app.models import Dish, Restaurant
from app.services.guardrails import Rules, check_allergens, check_diet, check_dish, enforce
from app.services.normalise import CANONICAL_ALLERGENS


def dish(name="Test Dish", veg_type="veg", jain=True, allergens=(), inferred=()):
    return Dish(
        name=name,
        veg_type=veg_type,
        jain_friendly=jain,
        allergens=list(allergens),
        inferred_allergens=list(inferred),
    )


ALLOWED = {
    "veg": {("veg", True), ("veg", False)},
    "eggetarian": {("veg", True), ("veg", False), ("egg", True), ("egg", False)},
    "jain": {("veg", True)},
    "nonveg": {(v, j) for v in ("veg", "egg", "nonveg") for j in (True, False)},
}


@pytest.mark.parametrize("diet", ALLOWED)
@pytest.mark.parametrize("veg_type", ["veg", "egg", "nonveg"])
@pytest.mark.parametrize("jain", [True, False])
def test_diet_matrix(diet, veg_type, jain):
    reason = check_diet(diet, dish(veg_type=veg_type, jain=jain))
    assert (reason is None) == ((veg_type, jain) in ALLOWED[diet])
    assert reason is None or reason.code == "DIET_BLOCKED"


def test_unset_diet_allows_but_unknown_diet_blocks():
    assert check_diet(None, dish(veg_type="nonveg")) is None
    assert check_diet("something else", dish()).code == "DIET_BLOCKED"


@pytest.mark.parametrize("avoid", CANONICAL_ALLERGENS)
@pytest.mark.parametrize("present", CANONICAL_ALLERGENS)
def test_allergen_matrix(avoid, present):
    assert (check_allergens([avoid], dish(allergens=[present])) is not None) == (avoid == present)
    assert (check_allergens([avoid], dish(inferred=[present])) is not None) == (avoid == present)


def test_unknown_allergen_matches_dish_names():
    assert check_allergens(["mushrooms"], dish(name="Mushroom Fry")).code == "ALLERGEN_BLOCKED"
    assert check_allergens(["lemon juice"], dish(name="Lemon Rice"))
    assert check_allergens(["sesame"], dish(name="Lemon Rice")) is None


def test_all_reasons_reported_and_allergen_code_wins():
    bad = dish(veg_type="nonveg", allergens=["egg"])
    assert {r.code for r in check_dish(Rules("veg", ("egg",)), bad)} == {
        "DIET_BLOCKED",
        "ALLERGEN_BLOCKED",
    }
    closed = Restaurant(name="Shut", is_open=False)
    with pytest.raises(AppError) as error:
        enforce(closed, [bad], Rules("veg", ("egg",)))
    assert error.value.code == "ALLERGEN_BLOCKED"
    assert "closed" in error.value.message
    with pytest.raises(AppError) as error:
        enforce(closed, [dish()], Rules("veg"))
    assert error.value.code == "RESTAURANT_CLOSED"
