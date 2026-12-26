"""Output models of the pages made for one user: deals, favourites, the bell, home. REST only."""

from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

from app.schemas import Allergens, Budget
from app.schemas_commerce import (
    CartOut,
    DishOut,
    ReasonOut,
    RestaurantOut,
    StrictIn,
    WarningOut,
    WeatherOut,
)
from app.schemas_explore import DishKitchen, ExploreDish, ExploreRestaurant


class DealDish(ExploreDish):
    """`price` is what the dish costs. The other numbers only compare it, and change no total."""

    usual_price: int = Field(description="Median price of this dish in the city, rounded down")
    saving: int = Field(description="₹ below the usual price; 0 when it is no deal")
    prices_compared: int = Field(description="Menu prices the median was taken from")


class DealsOut(BaseModel):
    city: str
    how: str
    deals: list[DealDish]
    top_rated: list[DealDish]
    fast: list[DealDish]
    best_value: list[DealDish]
    budget: int = Field(description="Limit of best_value: asked for, the usual budget, or 300")
    warnings: list[WarningOut]


class FavouriteIds(BaseModel):
    """For the hearts on every page."""

    dish_ids: list[str]
    restaurant_ids: list[str]


class FavouriteDish(ExploreDish):
    can_order_now: bool
    problems: list[ReasonOut] = Field(description="Diet, allergies, closed or another city")


class FavouriteRestaurant(RestaurantOut):
    eta_minutes: int | None = Field(description="Fastest dish the user can have, or null")
    price_from: int | None
    matching_dish_count: int
    safe_dish_count: int
    can_order_now: bool
    problems: list[ReasonOut]


class FavouritesOut(BaseModel):
    city: str | None
    dishes: list[FavouriteDish]
    restaurants: list[FavouriteRestaurant]
    warnings: list[WarningOut]


class NotificationOut(BaseModel):
    id: str
    kind: Literal["order", "reopened"]
    title: str
    text: str
    at: datetime
    read: bool
    status: str | None = Field(description="The order's status, for kind order")
    order_id: str | None
    restaurant_id: str
    can_reorder: bool


class OpenPlace(BaseModel):
    id: str
    name: str


class NotificationsOut(BaseModel):
    unread: int
    notifications: list[NotificationOut]
    open_now: list[OpenPlace] = Field(description="Favourite restaurants open now. Not counted")


class ReadIn(StrictIn):
    ids: list[Annotated[str, Field(max_length=100)]] | None = Field(
        default=None, max_length=100, description="Which ones; null means all"
    )


class ReorderIn(StrictIn):
    replace_cart: bool = Field(default=False, description="Empty the cart first. Ask before")


class PriceChange(BaseModel):
    dish_id: str
    name: str
    price_then: int
    price_now: int


class LeftOut(BaseModel):
    dish_id: str
    name: str
    quantity: int
    reasons: list[ReasonOut]


class ReorderOut(BaseModel):
    """Nothing is ordered yet: the cart still needs its bill and a yes."""

    cart: CartOut
    price_changes: list[PriceChange]
    left_out: list[LeftOut]


class PastItem(BaseModel):
    dish_id: str
    name: str
    quantity: int


class OrderAgain(BaseModel):
    order_id: str
    restaurant_id: str
    restaurant_name: str
    placed_at: datetime
    items: list[PastItem]
    times_ordered: int = Field(description="How often exactly this was ordered")
    total_then: int
    total_now: int = Field(description="Of the dishes that can go into the cart today")
    can_order_now: bool
    problems: list[str] = Field(description="Closed, another city, or dishes that are left out")


class Pick(BaseModel):
    dish: DealDish
    because: Literal["weather", "time"]


class HomeOut(BaseModel):
    city: str
    meal: Literal["breakfast", "lunch", "snack", "dinner", "late"]
    weather: WeatherOut | None
    picks: list[Pick]
    usual: list[OrderAgain] = Field(description="Ordered at least twice")
    again: list[OrderAgain] = Field(description="Other recent orders")
    deals: list[DealDish]
    restaurants: list[ExploreRestaurant] = Field(description="Best rated that can serve now")
    favourite_dishes: list[FavouriteDish]
    favourite_restaurants: list[FavouriteRestaurant]
    warnings: list[WarningOut]


class WishOut(BaseModel):
    """One dish from the lamp. It is only a proposal: nothing is in the cart yet."""

    budget: int = Field(description="Limit used: asked for, the usual budget, or 300")
    dish: DealDish | None = Field(description="Null when nothing safe is inside the budget")
    because: list[str] = Field(description="Why this dish. Each one is a fact from the data")
    started_over: bool = Field(description="Every dish was seen, so it begins again")
    cheapest: int | None = Field(description="Lowest price of a safe dish now, if dish is null")
    warnings: list[WarningOut]


class FeastIn(StrictIn):
    """A table of people. The user is one of them."""

    people: int = Field(ge=2, le=20)
    budget: Budget = Field(description="Hard limit in ₹ for the whole basket")
    vegetarian: int = Field(default=0, ge=0, description="How many of them are vegetarian")
    allergens: Allergens = Field(default=[], description="Allergies at the table")
    allergic: int = Field(default=0, ge=0, description="How many people have them")

    @model_validator(mode="after")
    def _adds_up(self) -> Self:
        if max(self.vegetarian, self.allergic) > self.people:
            raise ValueError("there are more vegetarians or allergies than people")
        if bool(self.allergens) != bool(self.allergic):
            raise ValueError("allergens and allergic belong together: give both or neither")
        return self


class FeastItem(StrictIn):
    dish_id: Annotated[str, Field(max_length=64)]
    quantity: int = Field(ge=1, le=20)


class FeastCartIn(FeastIn):
    """The same table, and the basket as it was shown."""

    restaurant_id: Annotated[str, Field(max_length=64)]
    items: list[FeastItem] = Field(min_length=1, max_length=20)
    total: int
    replace_cart: bool = Field(default=False, description="Empty the cart first. Ask before")


class FeastLine(BaseModel):
    dish: DishOut
    quantity: int
    for_allergic: int = Field(description="Portions meant for the people with an allergy")
    for_vegetarian: int
    for_anyone: int
    vegetarian_ok: bool
    allergy_ok: bool = Field(description="Free of every allergen named for the table")


class FeastPlan(BaseModel):
    restaurant: DishKitchen
    tags: list[Literal["best_rated", "lowest_total", "fastest"]] = Field(
        description="True among the baskets shown together"
    )
    lines: list[FeastLine]
    total: int
    per_person: int = Field(description="Total divided by the people, rounded up")
    rating: float = Field(description="Mean rating of the dishes")
    eta_minutes: int


class FeastOut(BaseModel):
    """One dish for each person. Nothing is in the cart yet."""

    city: str
    plans: list[FeastPlan]
    lowest_total: int | None = Field(
        description="If nothing fits: the smallest budget that would. Null when no open "
        "restaurant has something for everybody"
    )
    your_diet: str | None
    your_allergens: list[str]
    warnings: list[WarningOut]


class PassportCheck(BaseModel):
    kind: Literal["diet", "allergy", "open", "area", "budget"]
    label: str | None = Field(description="The diet or the allergen that was checked")
    status: Literal["pass", "fail", "unsure", "not_set"] = Field(
        description="unsure: the data cannot settle it, or it needs a second yes"
    )
    text: str


class PassportOut(BaseModel):
    """What was checked for this user and this dish. An explanation, never a permission."""

    dish_id: str
    dish_name: str
    restaurant_name: str
    listed_allergens: list[str]
    safe_for_you: bool = Field(description="Diet and allergies only, as on every menu")
    checks: list[PassportCheck]
    relies_on: str


class TasteCuisine(BaseModel):
    name: str
    orders: int


class TasteDish(BaseModel):
    name: str
    cuisine: str = Field(description="Of the restaurant that sold it")
    orders: int = Field(description="In how many orders it was")
    quantity: int


class TasteOut(BaseModel):
    """From the user's own orders. No name, address, date or restaurant is in it."""

    orders: int
    total_spent: int
    dishes: int = Field(description="Pieces ordered in total")
    cuisine: TasteCuisine | None = Field(description="Null while there are no orders")
    spice: float | None = Field(description="Mean spice level of the dishes, 0 to 5")
    dish: TasteDish | None
