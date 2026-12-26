"""Real price differences between restaurants. No discount exists, so none is ever claimed.

The usual price of a dish is the median of what every restaurant of the city asks for a dish of
exactly that name, size included. A deal is a dish that costs clearly less than that.
"""

from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from statistics import median

from sqlalchemy.orm import Session

from app.models import Dish
from app.schemas_explore import DishKitchen, ExploreIn
from app.schemas_personal import DealDish, DealsOut
from app.services.common import dish_out, rule_warnings
from app.services.explore import City, Kitchen, load_city

MIN_PRICES = 3  # a median of fewer says nothing about what is usual
MIN_SAVING = 10  # ₹
MIN_SAVING_SHARE = 0.1
SECTION = 8
TOP_RATED_MAX_PRICE = 200
FAST_MINUTES = 30
GOOD_RATING = 4.0
FALLBACK_BUDGET = 300


@dataclass(frozen=True)
class Offer:
    """A dish that this user can order now, next to the usual price of its name."""

    kitchen: Kitchen
    dish: Dish
    usual: int
    compared: int

    @property
    def saving(self) -> int:
        """0 when there are too few prices to call one usual."""
        return max(0, self.usual - self.dish.price) if self.compared >= MIN_PRICES else 0

    @property
    def share(self) -> float:
        return self.saving / self.usual if self.usual else 0

    @property
    def is_deal(self) -> bool:
        return self.saving >= MIN_SAVING and self.share >= MIN_SAVING_SHARE


def offers(city: City) -> list[Offer]:
    """`city` must be loaded without filters, or the medians would be of a part of the city."""
    prices: dict[str, list[int]] = defaultdict(list)
    for kitchen in city.kitchens:  # closed ones too: their prices are also usual here
        for dish in kitchen.dishes:
            prices[dish.name].append(dish.price)
    return [
        Offer(kitchen, dish, int(median(prices[dish.name])), len(prices[dish.name]))
        for kitchen in city.kitchens
        for dish in kitchen.dishes
        if city.orderable(kitchen, dish)
    ]


def _best(found: Iterable[Offer], key: Callable[[Offer], tuple], limit: int) -> list[Offer]:
    """The first of every dish name, so that one dish does not fill a whole section."""
    first: dict[str, Offer] = {}
    for offer in sorted(found, key=lambda o: (*key(o), o.dish.id)):
        first.setdefault(offer.dish.name, offer)
    return list(first.values())[:limit]


def biggest_savings(found: Iterable[Offer], limit: int = 12) -> list[Offer]:
    return _best((o for o in found if o.is_deal), lambda o: (-o.saving, -o.dish.rating), limit)


def deal_out(city: City, offer: Offer) -> DealDish:
    kitchen = offer.kitchen
    return DealDish(
        **dish_out(offer.dish, city.rules, kitchen.travel).model_dump(),
        restaurant=DishKitchen.model_validate(kitchen.restaurant, from_attributes=True),
        usual_price=offer.usual,
        saving=offer.saving if offer.is_deal else 0,  # ₹3 less is not worth a mention
        prices_compared=offer.compared,
    )


def get_deals(db: Session, user_id: str, budget: int | None = None) -> DealsOut:
    city = load_city(db, user_id, ExploreIn())
    found = offers(city)
    budget = budget or city.profile.default_budget or FALLBACK_BUDGET
    sections = {
        "deals": biggest_savings(found),
        "top_rated": _best(
            (o for o in found if o.dish.price <= TOP_RATED_MAX_PRICE),
            lambda o: (-o.dish.rating, o.dish.price),
            SECTION,
        ),
        "fast": _best(
            (o for o in found if o.kitchen.eta(o.dish) <= FAST_MINUTES),
            lambda o: (-o.dish.rating, o.kitchen.eta(o.dish)),
            SECTION,
        ),
        "best_value": _best(
            (
                o
                for o in found
                if o.is_deal and o.dish.price <= budget and o.dish.rating >= GOOD_RATING
            ),
            lambda o: (-o.share, -o.dish.rating),
            SECTION,
        ),
    }
    return DealsOut(
        city=city.profile.city,
        how=f"The usual price is the middle one of all prices for the same dish and size in "
        f"{city.profile.city}, from at least {MIN_PRICES} menu prices. A dish is shown as a deal "
        f"when it costs at least ₹{MIN_SAVING} and {MIN_SAVING_SHARE:.0%} less than that. These "
        "are normal menu prices, not discounts, so nothing changes on your bill.",
        budget=budget,
        warnings=rule_warnings(city.rules),
        **{name: [deal_out(city, o) for o in chosen] for name, chosen in sections.items()},
    )
