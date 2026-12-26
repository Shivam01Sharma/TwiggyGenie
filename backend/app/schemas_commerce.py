"""Input and output models for search, carts and orders. Shared by REST and MCP."""

from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from app.schemas import Allergens, Budget, City, Clean

SearchText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200), Clean]
Id = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64), Clean]
Spice = Annotated[int, Field(ge=0, le=5)]
MAX_RESULTS = 50


def _cap_results(value: object) -> object:
    """Asking for too many results is harmless, so give the most we allow instead of failing."""
    return min(value, MAX_RESULTS) if isinstance(value, int) else value


def _lower(value: object) -> object:
    return value.strip().lower() if isinstance(value, str) else value


Limit = Annotated[int, Field(ge=1, le=MAX_RESULTS), BeforeValidator(_cap_results)]
Mode = Annotated[Literal["add", "set"], BeforeValidator(_lower)]


class StrictIn(BaseModel):
    """Unknown fields (an address, an override flag) are rejected, not silently ignored."""

    model_config = ConfigDict(extra="forbid")


class SearchIn(StrictIn):
    query: SearchText | None = Field(
        default=None,
        description="Only a dish, cuisine or restaurant name, e.g. 'paneer biryani'. Add the word "
        "cheapest to sort by price instead of rating. Leave the "
        "query out when none was named, and use the filters for spice, price and time",
    )
    cuisine: SearchText | None = None
    veg_only: bool = False
    max_price: Budget | None = Field(default=None, description="Highest price of one dish, in ₹")
    min_rating: float | None = Field(default=None, ge=0, le=5, description="Restaurant rating")
    max_eta_minutes: int | None = Field(default=None, ge=1, le=1440)
    min_spice: Spice | None = Field(default=None, description="0 (mild) to 5 (hottest)")
    max_spice: Spice | None = Field(default=None, description="0 (mild) to 5 (hottest)")
    exclude_allergens: Allergens = Field(
        default=[],
        description="Extra allergens for this search, on top of the profile's. 'vegan' also works",
    )
    city: City | None = Field(
        default=None, description="Only the user's own delivery city works. Better left out"
    )
    include_closed: bool = False
    limit: Limit = 10

    @model_validator(mode="after")
    def _spice_range(self) -> Self:
        if None not in (self.min_spice, self.max_spice) and self.min_spice > self.max_spice:
            raise ValueError("min_spice cannot be above max_spice")
        return self


class MenuIn(StrictIn):
    query: SearchText | None = Field(default=None, description="Show only dishes matching this")
    only_safe: bool = Field(default=False, description="Hide dishes the user cannot order")
    min_spice: Spice | None = Field(default=None, description="0 (mild) to 5 (hottest)")
    max_spice: Spice | None = Field(
        default=None, description="For something less spicy: the current dish's level minus 1"
    )


class GetMenuIn(MenuIn):
    restaurant_id: Id = Field(description="For example R001")


class NoInput(StrictIn):
    """Tools without arguments."""


class TrackIn(StrictIn):
    order_id: Id | None = Field(default=None, description="Leave out for the latest order")


class OrderIdIn(StrictIn):
    order_id: Id


class CartAddIn(StrictIn):
    dish_id: Id = Field(description="Dish id from a search or menu, e.g. D0001")
    restaurant_id: Id | None = Field(
        default=None, description="Optional check that the dish is from this restaurant"
    )
    quantity: int = Field(default=1, ge=0, le=50, description="0 with mode=set removes the item")
    mode: Mode = "add"
    replace_cart: bool = Field(
        default=False, description="Drop another restaurant's items first. Ask the user before"
    )
    avoid_allergens: Allergens = Field(
        default=[],
        description="Extra allergens the user mentioned; kept for this whole cart. 'vegan' means "
        "vegetarian without dairy and egg",
    )
    max_total: Budget | None = Field(
        default=None, description="Hard limit in ₹ the user set for this whole order"
    )


class PlaceIn(StrictIn):
    confirmation_id: str = Field(
        max_length=200, description="From preview_order, or from needs_second_confirmation"
    )


class ReasonOut(BaseModel):
    code: str
    message: str


class WarningOut(BaseModel):
    code: str
    message: str


class RestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    about: str
    rating: float
    open_hours: str
    is_open: bool
    price_band: int


class DishOut(BaseModel):
    id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int | None
    safe_for_you: bool
    blocked_reasons: list[ReasonOut]


class SearchResult(RestaurantOut):
    eta_minutes: int = Field(description="Fastest matching dish, delivered")
    matching_dish_count: int
    dishes: list[DishOut] = Field(description="Up to 3 dishes that pass every filter")


class SearchOut(BaseModel):
    city: str
    total_matches: int
    restaurants: list[SearchResult]
    message: str
    available_cuisines: list[str]
    warnings: list[WarningOut]


class MenuOut(BaseModel):
    restaurant: RestaurantOut
    dishes: list[DishOut]
    message: str = Field(default="", description="How many dishes are shown, and why not more")
    warnings: list[WarningOut]


class CartItemOut(BaseModel):
    dish_id: str
    name: str
    price: int
    quantity: int
    line_total: int
    veg_type: str
    spice_level: int
    allergens: list[str]
    blocked_reasons: list[ReasonOut]


class CartOut(BaseModel):
    restaurant: RestaurantOut | None
    items: list[CartItemOut]
    total: int
    eta_minutes: int | None
    avoid_allergens: list[str]
    max_total: int | None
    version: int
    warnings: list[WarningOut]


class AddressOut(BaseModel):
    address_text: str
    city: str


class PreviewOut(BaseModel):
    confirmation_id: str
    expires_at: datetime
    restaurant: RestaurantOut
    items: list[CartItemOut]
    total: int
    charges_note: str
    address: AddressOut
    eta_minutes: int
    requires_second_confirmation: bool
    second_confirmation_reason: str | None = Field(
        default=None, description="Why the user will be asked twice; null when once is enough"
    )
    warnings: list[WarningOut]


class OrderItemOut(BaseModel):
    dish_id: str
    name: str
    price: int
    quantity: int
    line_total: int


class OrderEventOut(BaseModel):
    status: str
    at: datetime


class OrderOut(BaseModel):
    id: str
    status: str
    restaurant_id: str
    restaurant_name: str
    items: list[OrderItemOut]
    total: int
    address: AddressOut
    placed_at: datetime
    cancelled_at: datetime | None
    timeline: list[OrderEventOut]
    estimated_delivery_at: datetime | None = Field(description="From the delivery simulator")
    eta_minutes: int | None = Field(description="Minutes left in the delivery simulator")
    can_cancel: bool


class PlaceOut(BaseModel):
    status: Literal["placed", "needs_second_confirmation"]
    message: str
    order: OrderOut | None = None
    confirmation_id: str | None = None
    expires_at: datetime | None = None
    second_confirmation_reason: str | None = None
    total: int


class UsualItemOut(BaseModel):
    dish_id: str
    name: str
    quantity: int
    price_now: int


class UsualOut(BaseModel):
    """What the user usually orders at one restaurant, checked against today's rules."""

    restaurant_id: str
    restaurant_name: str
    times_ordered: int
    items: list[UsualItemOut]
    total_now: int
    can_order_now: bool
    problems: list[str]


class SuggestionOut(BaseModel):
    dish: str
    price_from: int
    cuisine: str
    because: Literal["weather", "time"]


class WeatherOut(BaseModel):
    temperature: int
    kind: Literal["rain", "hot", "cold", "mild"]


class SuggestionsOut(BaseModel):
    city: str | None
    meal: Literal["breakfast", "lunch", "snack", "dinner", "late"]
    weather: WeatherOut | None
    ideas: list[SuggestionOut]
    warnings: list[WarningOut]
