"""Input and output models of group orders (SPEC sections 3 and 4). REST only: MCP has none."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.schemas import Allergens, Clean, Diet
from app.schemas_commerce import (
    AddressOut,
    Id,
    Mode,
    ReasonOut,
    RestaurantOut,
    StrictIn,
    WarningOut,
)

PersonName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40), Clean
]
LinkMinutes = Annotated[int, Field(ge=5, le=360)]
LinkStatus = Literal["open", "expired", "revoked"]


class LinkIn(StrictIn):
    expires_in_minutes: LinkMinutes = 60


class GroupIn(LinkIn):
    restaurant_id: Id
    name: PersonName | None = Field(default=None, description="The host's name for friends")


class FriendRulesIn(StrictIn):
    """Strict, because a misspelt "allergens" must not let a friend in without the allergy."""

    diet: Diet
    allergens: Allergens = []


class JoinIn(FriendRulesIn):
    name: PersonName


class GroupItemIn(StrictIn):
    dish_id: Id
    quantity: int = Field(default=1, ge=0, le=50, description="0 with mode=set removes the dish")
    mode: Mode = "add"


class LinkOut(BaseModel):
    """What the link shows before joining."""

    restaurant: RestaurantOut
    host_name: str
    expires_at: datetime


class RulesOut(BaseModel):
    diet: str
    allergens: list[str]


class GroupItemOut(BaseModel):
    dish_id: str
    name: str
    price: int
    quantity: int
    line_total: int
    veg_type: str
    spice_level: int
    allergens: list[str]
    blocked: bool = Field(description="Breaks somebody's rules, so nothing can be ordered")
    blocked_reasons: list[ReasonOut] = Field(description="Only for the host and who added it")


class MemberOut(BaseModel):
    id: str
    name: str
    is_host: bool
    is_you: bool
    items: list[GroupItemOut]
    share: int = Field(description="What this person's dishes cost. The shares add up to the total")


class GroupOut(BaseModel):
    """One group as one of its people may see it."""

    id: str
    status: Literal["open", "ordered", "closed"]
    version: int = Field(description="Higher after every change to dishes or somebody's rules")
    restaurant: RestaurantOut
    link_status: LinkStatus
    link_expires_at: datetime
    members: list[MemberOut] = Field(description="The host first, then in order of joining")
    total: int
    order_id: str | None = Field(description="Only for the host, once it is ordered")
    order_status: str | None = Field(description="How far the order is, for everybody")
    your_rules: RulesOut | None = Field(description="A friend's own. The host's are the profile")
    warnings: list[WarningOut]


class GroupCreated(BaseModel):
    group: GroupOut
    link_token: str = Field(description="Shown once. Only its hash is stored")


class FriendJoined(BaseModel):
    group: GroupOut
    token: str


class GroupPreviewOut(BaseModel):
    """The bill, person by person. For the host only."""

    confirmation_id: str
    expires_at: datetime
    version: int = Field(description="Of the group. The bill is useless once this is higher")
    restaurant: RestaurantOut
    members: list[MemberOut] = Field(description="Everybody who has a dish")
    total: int
    charges_note: str
    address: AddressOut
    eta_minutes: int
    requires_second_confirmation: bool
    second_confirmation_reason: str | None
    warnings: list[WarningOut]


class GroupSummary(BaseModel):
    id: str
    status: Literal["open", "ordered", "closed"]
    restaurant_name: str
    link_status: LinkStatus
    created_at: datetime
