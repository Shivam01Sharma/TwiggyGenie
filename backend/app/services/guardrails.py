"""Diet, allergen and closed-restaurant rules (SPEC section 3) as pure functions.

There is no override parameter, on purpose. Services call these at add, preview and place.
"""

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

from app.errors import AppError
from app.models import Dish, Restaurant
from app.services.normalise import CANONICAL_ALLERGENS, VEGAN, unverified_allergens, words

_SUGGESTIONS = {
    "ALLERGEN_BLOCKED": "Choose a dish marked safe_for_you. This check cannot be overridden.",
    "DIET_BLOCKED": "Choose a dish marked safe_for_you. This check cannot be overridden.",
    "RESTAURANT_CLOSED": "Search for a restaurant that is open now.",
}
# When several rules fail, the most serious one supplies the error code.
_SEVERITY = tuple(_SUGGESTIONS)
REMOVE_IT = (
    "It is still in the cart. Remove it (add_to_cart with mode=set and quantity=0) and offer a "
    "dish marked safe_for_you. This check cannot be overridden."
)


@dataclass(frozen=True)
class Rules:
    """The user's diet and effective allergens (profile + anything added in chat).

    `who` names the person in messages to somebody else, in a group order. None means "you".
    """

    diet: str | None
    allergens: tuple[str, ...] = ()
    who: str | None = None

    def avoiding(self, extra: Iterable[str]) -> "Rules":
        return replace(self, allergens=tuple(dict.fromkeys([*self.allergens, *extra])))


@dataclass(frozen=True)
class Reason:
    code: str
    message: str


def dish_allergens(dish: Dish) -> list[str]:
    return sorted({*dish.allergens, *(dish.inferred_allergens or [])})


def check_diet(diet: str | None, dish: Dish, who: str | None = None) -> Reason | None:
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
    whose = f"{who}'s" if who else "your"
    return Reason("DIET_BLOCKED", f"{dish.name} is {kind}; {whose} diet is {diet}.")


def check_allergens(allergens: Iterable[str], dish: Dish, who: str | None = None) -> Reason | None:
    allergens = list(allergens)
    labels = dish_allergens(dish)
    known = [a for a in allergens if a in CANONICAL_ALLERGENS and a in labels]
    name_words = set(words(dish.name))
    # The data has no label for these, so any shared word in the dish name blocks it.
    by_name = [
        a for a in unverified_allergens(allergens) if a != VEGAN and name_words & set(words(a))
    ]
    if not known and not by_name:
        return None
    parts = [f"contains {', '.join(known)}"] if known else []
    if by_name:
        parts.append(f"matches {', '.join(by_name)} by name")
    avoids = f"{who} avoids" if who else "you avoid"
    return Reason("ALLERGEN_BLOCKED", f"{dish.name} {' and '.join(parts)}, which {avoids}.")


def check_vegan(allergens: Iterable[str], dish: Dish, who: str | None = None) -> Reason | None:
    """Vegetarian only. Dairy and egg are ordinary allergens and are checked there."""
    if VEGAN not in allergens or dish.veg_type == "veg":
        return None
    whom = f"{who} wants" if who else "you want"
    return Reason("DIET_BLOCKED", f"{dish.name} is {dish.veg_type}; {whom} vegan food only.")


def check_open(restaurant: Restaurant) -> Reason | None:
    if restaurant.is_open:
        return None
    return Reason("RESTAURANT_CLOSED", f"{restaurant.name} is closed right now.")


def check_dish(rules: Rules, dish: Dish) -> list[Reason]:
    named = {"who": rules.who} if rules.who else {}
    found = (
        check_allergens(rules.allergens, dish, **named),
        check_diet(rules.diet, dish, **named) or check_vegan(rules.allergens, dish, **named),
    )
    return [reason for reason in found if reason]


def left_out_note(rules: Rules, dishes: Iterable[Dish]) -> str:
    """Why these unsafe dishes are not in a list, counted by reason: "2 with peanut"."""
    counts: Counter[str] = Counter()
    dishes = list(dishes)
    for dish in dishes:
        known = set(rules.allergens) & set(CANONICAL_ALLERGENS) & set(dish_allergens(dish))
        counts.update(f"with {label}" for label in known)
        if not known and check_allergens(rules.allergens, dish):
            counts["named like an allergy"] += 1
        if check_diet(rules.diet, dish):
            counts[f"not {rules.diet}"] += 1
        elif check_vegan(rules.allergens, dish):
            counts["not vegan"] += 1
    why = ", ".join(f"{n} {reason}" for reason, n in sorted(counts.items()))
    return f"Matching dishes left out because this user cannot have them: {len(dishes)} ({why})."


def enforce(
    restaurant: Restaurant, dishes: Iterable[Dish], rules: Rules, *, in_cart: bool = False
) -> None:
    """Raise if any dish is unsafe or the restaurant is closed.

    `in_cart` only changes the advice: an unsafe dish that is already there must be removed.
    """
    try:
        enforce_each(restaurant, [(dish, [rules]) for dish in dishes])
    except AppError as exc:
        if in_cart and exc.code in ("ALLERGEN_BLOCKED", "DIET_BLOCKED"):
            exc.suggestion = REMOVE_IT
        raise


def enforce_each(restaurant: Restaurant, checks: Iterable[tuple[Dish, Sequence[Rules]]]) -> None:
    """Like enforce, for dishes that each have their own rules, possibly of several people."""
    reasons = [
        r for dish, everyone in checks for rules in everyone for r in check_dish(rules, dish)
    ]
    if closed := check_open(restaurant):
        reasons.append(closed)
    if reasons:
        code = min((r.code for r in reasons), key=_SEVERITY.index)
        raise AppError(code, " ".join(r.message for r in reasons), _SUGGESTIONS[code], 409)
