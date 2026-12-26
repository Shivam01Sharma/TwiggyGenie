"""Output models of the pages made for one user: deals, favourites, the bell, home. REST only."""

from pydantic import BaseModel, Field

from app.schemas_commerce import ReasonOut, RestaurantOut, WarningOut
from app.schemas_explore import ExploreDish


class DealDish(ExploreDish):
    """`price` is what the dish costs. The other numbers only compare it, and change no total."""

    usual_price: int = Field(description="Median price of this dish in the city, rounded down")
    saving: int = Field(description="How far the price is below the usual price, in ₹; 0 if not")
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
