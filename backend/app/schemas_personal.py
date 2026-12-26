"""Output models of the pages made for one user: deals, favourites, the bell, home. REST only."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.schemas_commerce import (
    CartOut,
    ReasonOut,
    RestaurantOut,
    StrictIn,
    WarningOut,
    WeatherOut,
)
from app.schemas_explore import ExploreDish, ExploreRestaurant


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
