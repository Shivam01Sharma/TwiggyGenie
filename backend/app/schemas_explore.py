"""Input and output models of the Explore pages. REST only: MCP clients use the search tools."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.schemas import Budget
from app.schemas_commerce import (
    DishOut,
    RestaurantOut,
    SearchText,
    Spice,
    StrictIn,
    WarningOut,
)

MAX_PAGE_SIZE = 60


class ExploreIn(StrictIn):
    """Filters of both lists. Every one applies to one and the same dish."""

    query: SearchText | None = Field(default=None, description="Matches from the first letters on")
    cuisine: SearchText | None = None
    veg_only: bool = False
    max_price: Budget | None = Field(default=None, description="Highest price of one dish, in ₹")
    min_rating: float | None = Field(
        default=None, ge=0, le=5, description="Of the restaurant or the dish, whichever is listed"
    )
    max_eta_minutes: Annotated[int, Field(ge=1, le=1440)] | None = None
    min_spice: Spice | None = None
    max_spice: Spice | None = None
    open_now: bool = False
    sort: Literal["rating", "time", "price"] = "rating"


class ExploreDishesIn(ExploreIn):
    page: int = Field(default=1, ge=1, le=10_000)
    limit: int = Field(default=24, ge=1, le=MAX_PAGE_SIZE)


class ExploreCounts(BaseModel):
    """How many entries each list has with the same filters."""

    restaurants: int
    dishes: int


class ExploreOut(BaseModel):
    city: str
    counts: ExploreCounts
    available_cuisines: list[str]
    searched_as: dict[str, str] = Field(description="Corrected words: {typed: meant}")
    warnings: list[WarningOut]


class ExploreRestaurant(RestaurantOut):
    eta_minutes: int = Field(description="Fastest matching dish, delivered")
    price_from: int = Field(description="Cheapest matching dish")
    matching_dish_count: int
    safe_dish_count: int = Field(description="Matching dishes that fit the user's rules")


class ExploreRestaurantsOut(ExploreOut):
    restaurants: list[ExploreRestaurant]


class DishKitchen(BaseModel):
    id: str
    name: str
    cuisine: str
    rating: float
    is_open: bool


class ExploreDish(DishOut):
    restaurant: DishKitchen


class ExploreDishesOut(ExploreOut):
    page: int
    pages: int
    dishes: list[ExploreDish]
