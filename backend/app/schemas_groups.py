"""Input and output models of group orders (SPEC sections 3 and 4). REST only: MCP has none."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.schemas import Allergens, Clean, Diet
from app.schemas_commerce import Id, RestaurantOut, StrictIn, WarningOut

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


class LinkOut(BaseModel):
    """What the link shows before joining."""

    restaurant: RestaurantOut
    host_name: str
    expires_at: datetime


class RulesOut(BaseModel):
    diet: str
    allergens: list[str]


class MemberOut(BaseModel):
    id: str
    name: str
    is_host: bool
    is_you: bool


class GroupOut(BaseModel):
    """One group as one of its people may see it."""

    id: str
    status: Literal["open", "ordered", "closed"]
    restaurant: RestaurantOut
    link_status: LinkStatus
    link_expires_at: datetime
    members: list[MemberOut] = Field(description="The host first, then in order of joining")
    your_rules: RulesOut | None = Field(description="A friend's own. The host's are the profile")
    warnings: list[WarningOut]


class GroupCreated(BaseModel):
    group: GroupOut
    link_token: str = Field(description="Shown once. Only its hash is stored")


class FriendJoined(BaseModel):
    group: GroupOut
    token: str


class GroupSummary(BaseModel):
    id: str
    status: Literal["open", "ordered", "closed"]
    restaurant_name: str
    link_status: LinkStatus
    created_at: datetime
