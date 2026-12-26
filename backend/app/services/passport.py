"""Safety passport: every check of one dish for this user, with what it found.

The results come from the same functions that guard the cart, so the card cannot promise more
than the cart allows. It only explains: the checks run again at add, at the bill and at the order.
"""

from collections.abc import Iterable

from sqlalchemy.orm import Session

from app.models import Cart, Dish, Profile
from app.schemas_personal import PassportCheck, PassportOut
from app.services.common import (
    VEGAN_NOTE,
    active_cart,
    effective_rules,
    get_dish,
    get_profile,
    get_restaurant,
)
from app.services.guardrails import (
    Rules,
    check_allergens,
    check_diet,
    check_dish,
    check_open,
    check_vegan,
    dish_allergens,
)
from app.services.normalise import CANONICAL_ALLERGENS, VEGAN

RELIES_ON = (
    "This card relies on the restaurant's own labels. It is not a medical guarantee. If an "
    "allergy is serious, ask the restaurant before you order."
)
_KINDS = {"veg": "vegetarian", "egg": "with egg", "nonveg": "non-vegetarian"}


def _diet(rules: Rules, dish: Dish) -> PassportCheck:
    if rules.diet is None:
        return PassportCheck(
            kind="diet",
            label=None,
            status="not_set",
            text="You have not set a diet, so none was checked.",
        )
    reason = check_diet(rules.diet, dish)
    kind = _KINDS[dish.veg_type]
    if rules.diet == "jain":
        kind += " and Jain-friendly"
    return PassportCheck(
        kind="diet",
        label=rules.diet,
        status="fail" if reason else "pass",
        text=reason.message if reason else f"The menu marks it as {kind}.",
    )


def _allergy(label: str, dish: Dish) -> PassportCheck:
    if label == VEGAN:
        reason = check_vegan([VEGAN], dish)
        status, text = ("fail", reason.message) if reason else ("unsure", VEGAN_NOTE)
    elif reason := check_allergens([label], dish):
        status, text = "fail", reason.message
    elif label not in CANONICAL_ALLERGENS:
        status = "unsure"
        text = f"Menus have no label for {label}. Only the name of the dish was compared."
    elif label == "fish":  # the dataset has no such label, see SPEC section 1
        status = "unsure"
        text = "Menus have no label for fish. Nothing we know about this dish says it has any."
    else:
        status, text = "pass", "Not among the allergens listed for this dish."
    return PassportCheck(kind="allergy", label=label, status=status, text=text)


def _budget(profile: Profile, cart: Cart | None, dish: Dish) -> PassportCheck:
    limit = cart.max_total if cart else None
    usual = profile.default_budget
    if limit is not None and dish.price > limit:
        status, text = "fail", f"₹{dish.price} is above your limit of ₹{limit} for this order."
    elif usual is not None and dish.price > usual:
        status = "unsure"
        text = f"₹{dish.price} is above your usual ₹{usual}, so you will be asked twice."
    elif limit is None and usual is None:
        status, text = "not_set", f"It costs ₹{dish.price}. You have not set a budget."
    else:
        inside = f"your limit of ₹{limit} for this order" if limit else f"your usual ₹{usual}"
        status, text = "pass", f"₹{dish.price} is inside {inside}."
    return PassportCheck(kind="budget", label=None, status=status, text=text)


def get_passport(db: Session, user_id: str, dish_id: str, avoid: Iterable[str] = ()) -> PassportOut:
    """`avoid` are allergies told in the chat, which may not be in the cart yet."""
    dish = get_dish(db, dish_id)
    restaurant = get_restaurant(db, dish.restaurant_id)
    profile, cart = get_profile(db, user_id), active_cart(db, user_id)
    rules = effective_rules(profile, cart).avoiding(avoid)

    checks = [_diet(rules, dish), *(_allergy(label, dish) for label in rules.allergens)]
    if not rules.allergens:
        checks.append(
            PassportCheck(
                kind="allergy",
                label=None,
                status="not_set",
                text="You have not told us about an allergy, so none was checked.",
            )
        )
    closed = check_open(restaurant)
    checks.append(
        PassportCheck(
            kind="open",
            label=None,
            status="fail" if closed else "pass",
            text=closed.message if closed else f"{restaurant.name} takes orders right now.",
        )
    )
    if profile.city != restaurant.city:
        checks.append(
            PassportCheck(
                kind="area",
                label=None,
                status="fail",
                text=f"{restaurant.name} delivers only in {restaurant.city}.",
            )
        )
    checks.append(_budget(profile, cart, dish))
    return PassportOut(
        dish_id=dish.id,
        dish_name=dish.name,
        restaurant_name=restaurant.name,
        listed_allergens=dish_allergens(dish),
        safe_for_you=not check_dish(rules, dish),
        checks=checks,
        relies_on=RELIES_ON,
    )
