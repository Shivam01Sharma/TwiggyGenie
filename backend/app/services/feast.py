"""Feast planner: up to three real baskets for a table of people, each from one restaurant.

One dish for each person, chosen by arithmetic and not by a model. The cart belongs to the user,
so the user's own diet and allergies apply to every dish, as in every other cart.
"""

import math
from collections import Counter
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Dish
from app.schemas_commerce import CartOut
from app.schemas_explore import DishKitchen, ExploreIn
from app.schemas_personal import FeastCartIn, FeastIn, FeastLine, FeastOut, FeastPlan
from app.services.cart import refill
from app.services.common import dish_out, get_restaurant, rule_warnings, unverified_warnings
from app.services.explore import City, Kitchen, load_city
from app.services.guardrails import Rules, check_dish, enforce
from app.services.suggestions import plain_name

MAX_PLANS = 3
NOT_A_MEAL = "Desserts"  # a cuisine of the dataset: sweets alone do not feed anybody
REPEAT = 0.6  # stars a dish loses every time it is already on the table


@dataclass(frozen=True)
class Table:
    """How many dishes of each kind are needed. The strictest are chosen first.

    We are not told whether a person with an allergy is also one of the vegetarians. So as soon
    as anybody is vegetarian, the dishes for allergies are vegetarian too: right in both cases.
    """

    allergic: int
    vegetarian: int
    anyone: int
    allergy_rules: Rules
    veg_rules: Rules

    def seats(self) -> list[tuple[str, Rules]]:
        strictest = Rules("veg" if self.veg_rules.diet else None, self.allergy_rules.allergens)
        return (
            [("allergic", strictest)] * self.allergic
            + [("vegetarian", self.veg_rules)] * self.vegetarian
            + [("anyone", Rules(None))] * self.anyone
        )


@dataclass(frozen=True)
class Basket:
    kitchen: Kitchen
    seats: list[tuple[str, Dish]]

    @property
    def total(self) -> int:
        return sum(dish.price for _, dish in self.seats)

    @property
    def rating(self) -> float:
        return round(sum(dish.rating for _, dish in self.seats) / len(self.seats), 1)

    @property
    def eta(self) -> int:
        return max(self.kitchen.eta(dish) for _, dish in self.seats)

    @property
    def quantities(self) -> Counter[str]:
        return Counter(dish.id for _, dish in self.seats)


def _table(q: FeastIn) -> Table:
    vegetarian = min(q.vegetarian, q.people - q.allergic)
    return Table(
        allergic=q.allergic,
        vegetarian=vegetarian,
        anyone=q.people - q.allergic - vegetarian,
        allergy_rules=Rules(None, tuple(q.allergens)),
        veg_rules=Rules("veg" if q.vegetarian else None),
    )


def _choices(city: City, kitchen: Kitchen, table: Table) -> list[tuple[str, list[Dish]]] | None:
    """For every seat the dishes that suit it, or None when somebody would go without."""
    mine = [dish for dish in kitchen.dishes if not check_dish(city.rules, dish)]
    suits: dict[Rules, list[Dish]] = {}
    seats = table.seats()
    for _, rules in seats:
        if rules not in suits:
            suits[rules] = [dish for dish in mine if not check_dish(rules, dish)]
    if not all(suits.values()):
        return None
    return [(who, suits[rules]) for who, rules in seats]


def _fill(kitchen: Kitchen, choices: list[tuple[str, list[Dish]]], budget: int) -> Basket | None:
    """A good and varied dish for every seat. Nobody spends what a later seat still needs."""
    floors = [min(dish.price for dish in dishes) for _, dishes in choices]
    if sum(floors) > budget:
        return None
    left, needed = budget, sum(floors)
    taken: Counter[str] = Counter()
    seats = []
    for i, (who, dishes) in enumerate(choices):
        needed -= floors[i]
        fair = left // (len(choices) - i)
        limit = max(floors[i], min(left - needed, fair))
        best = min(
            (dish for dish in dishes if dish.price <= limit),
            key=lambda d: (REPEAT * taken[plain_name(d.name)] - d.rating, d.price, d.id),
        )
        taken[plain_name(best.name)] += 1
        left -= best.price
        seats.append((who, best))
    return Basket(kitchen, seats)


def _pick(baskets: list[Basket]) -> list[Basket]:
    """The best rated, the cheapest and the fastest, each from another restaurant."""
    chosen: list[Basket] = []
    for first in (
        lambda b: (-b.rating, b.total),
        lambda b: (b.total, -b.rating),
        lambda b: (b.eta, -b.rating),
    ):
        rest = [b for b in baskets if b not in chosen]
        if rest:
            chosen.append(min(rest, key=lambda b: (*first(b), b.kitchen.restaurant.id)))
    return chosen[:MAX_PLANS]


def _plan_out(city: City, table: Table, people: int, basket: Basket, tags: list[str]) -> FeastPlan:
    dishes = {dish.id: dish for _, dish in basket.seats}
    meant = Counter((who, dish.id) for who, dish in basket.seats)
    return FeastPlan(
        restaurant=DishKitchen.model_validate(basket.kitchen.restaurant, from_attributes=True),
        tags=tags,
        lines=[
            FeastLine(
                dish=dish_out(dish, city.rules, basket.kitchen.travel),
                quantity=quantity,
                for_allergic=meant["allergic", dish_id],
                for_vegetarian=meant["vegetarian", dish_id],
                for_anyone=meant["anyone", dish_id],
                vegetarian_ok=not check_dish(Rules("veg"), dish),
                allergy_ok=not check_dish(table.allergy_rules, dish),
            )
            for dish_id, quantity in basket.quantities.items()
            for dish in [dishes[dish_id]]
        ],
        total=basket.total,
        per_person=math.ceil(basket.total / people),
        rating=basket.rating,
        eta_minutes=basket.eta,
    )


def _tags(shown: list[Basket], basket: Basket) -> list[str]:
    """True among the baskets that are shown together."""
    if len(shown) < 2:
        return []
    return [
        name
        for name, best in (
            ("best_rated", basket.rating == max(b.rating for b in shown)),
            ("lowest_total", basket.total == min(b.total for b in shown)),
            ("fastest", basket.eta == min(b.eta for b in shown)),
        )
        if best
    ]


def plan_feast(db: Session, user_id: str, q: FeastIn) -> FeastOut:
    city, table = load_city(db, user_id, ExploreIn()), _table(q)
    baskets, lowest = [], []
    for kitchen in city.kitchens:
        if not kitchen.restaurant.is_open or kitchen.restaurant.cuisine == NOT_A_MEAL:
            continue
        if choices := _choices(city, kitchen, table):
            lowest.append(sum(min(dish.price for dish in dishes) for _, dishes in choices))
            if basket := _fill(kitchen, choices, q.budget):
                baskets.append(basket)
    shown = _pick(baskets)
    return FeastOut(
        city=city.profile.city,
        plans=[_plan_out(city, table, q.people, b, _tags(shown, b)) for b in shown],
        lowest_total=None if shown else min(lowest, default=None),
        your_diet=city.rules.diet,
        your_allergens=list(city.rules.allergens),
        warnings=rule_warnings(city.rules)
        + unverified_warnings(Rules(None, tuple(q.allergens), "your guests")),
    )


def feast_to_cart(db: Session, user_id: str, q: FeastCartIn) -> CartOut:
    """Works the basket out again, so that only what the planner itself stands for is added."""
    city = load_city(db, user_id, ExploreIn())
    restaurant = get_restaurant(db, q.restaurant_id)
    kitchen = next((k for k in city.kitchens if k.restaurant.id == restaurant.id), None)
    enforce(restaurant, [], city.rules)
    choices = kitchen and _choices(city, kitchen, _table(q))
    basket = choices and _fill(kitchen, choices, q.budget)
    asked = {item.dish_id.upper(): item.quantity for item in q.items}
    if not basket or (basket.quantities, basket.total) != (asked, q.total):
        raise AppError(
            "FEAST_CHANGED",
            "This basket is not the same any more: the menu, a price or your profile changed.",
            "Plan the feast again.",
            409,
        )
    dishes = {dish.id: dish for _, dish in basket.seats}
    lines = [(dishes[dish_id], quantity) for dish_id, quantity in basket.quantities.items()]
    return refill(db, user_id, restaurant, lines, q.replace_cart)
