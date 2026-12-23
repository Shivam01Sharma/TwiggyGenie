"""Diet, allergen and closed-restaurant rules (SPEC section 3) as pure functions.

There is no override parameter, on purpose. Services call these at add, preview and place.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from app.errors import AppError
from app.models import Dish, Restaurant
from app.services.normalise import CANONICAL_ALLERGENS, unverified_allergens, words

_SUGGESTIONS = {
    "ALLERGEN_BLOCKED": "Choose a dish marked safe_for_you. This check cannot be overridden.",
    "DIET_BLOCKED": "Choose a dish marked safe_for_you. This check cannot be overridden.",
    "RESTAURANT_CLOSED": "Search for a restaurant that is open now.",
}
# When several rules fail, the most serious one supplies the error code.
_SEVERITY = tuple(_SUGGESTIONS)


@dataclass(frozen=True)
class Rules:
    """The user's diet and effective allergens (profile + anything added in chat)."""

    diet: str | None
    allergens: tuple[str, ...] = ()

    def avoiding(self, extra: Iterable[str]) -> "Rules":
        return Rules(self.diet, tuple(dict.fromkeys([*self.allergens, *extra])))


@dataclass(frozen=True)
class Reason:
    code: str
    message: str


def dish_allergens(dish: Dish) -> list[str]:
    return sorted({*dish.allergens, *(dish.inferred_allergens or [])})


def check_diet(diet: str | None, dish: Dish) -> Reason | None:
    """None means the user has not set a diet: nothing to enforce, but callers warn about it."""
    allowed = {
        None: True,
        "nonveg": True,
        "eggetarian": dish.veg_type in ("veg", "egg"),
        "veg": dish.veg_type == "veg",
        "jain": dish.veg_type == "veg" and dish.jain_friendly,
    }.get(diet, False)
    if allowed:
        return None
    kind = "not Jain-friendly" if dish.veg_type == "veg" else dish.veg_type
    return Reason("DIET_BLOCKED", f"{dish.name} is {kind}; your diet is {diet}.")


def check_allergens(allergens: Iterable[str], dish: Dish) -> Reason | None:
    allergens = list(allergens)
    labels = dish_allergens(dish)
    known = [a for a in allergens if a in CANONICAL_ALLERGENS and a in labels]
    name_words = set(words(dish.name))
    # The data has no label for these, so any shared word in the dish name blocks it.
    by_name = [a for a in unverified_allergens(allergens) if name_words & set(words(a))]
    if not known and not by_name:
        return None
    parts = [f"contains {', '.join(known)}"] if known else []
    if by_name:
        parts.append(f"matches {', '.join(by_name)} by name")
    return Reason("ALLERGEN_BLOCKED", f"{dish.name} {' and '.join(parts)}, which you avoid.")


def check_open(restaurant: Restaurant) -> Reason | None:
    if restaurant.is_open:
        return None
    return Reason("RESTAURANT_CLOSED", f"{restaurant.name} is closed right now.")


def check_dish(rules: Rules, dish: Dish) -> list[Reason]:
    return [r for r in (check_allergens(rules.allergens, dish), check_diet(rules.diet, dish)) if r]


def enforce(restaurant: Restaurant, dishes: Iterable[Dish], rules: Rules) -> None:
    """Raise if any dish is unsafe or the restaurant is closed."""
    reasons = [reason for dish in dishes for reason in check_dish(rules, dish)]
    if closed := check_open(restaurant):
        reasons.append(closed)
    if reasons:
        code = min((r.code for r in reasons), key=_SEVERITY.index)
        raise AppError(code, " ".join(r.message for r in reasons), _SUGGESTIONS[code], 409)
