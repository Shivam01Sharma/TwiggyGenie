import re
from datetime import datetime
from difflib import get_close_matches
from typing import Annotated, Any, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    model_validator,
)

from app.constants import DEFAULT_CITY, normalise_city
from app.services.normalise import VEGAN, normalise_allergens, normalise_diet, split_vegan

MAX_BUDGET = 1_000_000


def _no_control_chars(value: str) -> str:
    # Postgres rejects NUL in text; other control characters have no place in these fields.
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError("control characters are not allowed")
    return value


def _as_list(value: object) -> object:
    return [value] if isinstance(value, str) else value


def _diet_or_vegan(value: str) -> str:
    return VEGAN if split_vegan(value, [])[0] != value else normalise_diet(value)


def _text(max_length: int) -> StringConstraints:
    return StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)


Clean = AfterValidator(_no_control_chars)
Email = Annotated[EmailStr, AfterValidator(str.lower)]
Diet = Annotated[str, AfterValidator(normalise_diet)]
City = Annotated[str, AfterValidator(normalise_city)]
Budget = Annotated[int, Field(gt=0, le=MAX_BUDGET)]
Allergens = Annotated[
    list[Annotated[str, StringConstraints(max_length=100), Clean]],
    Field(max_length=50),
    BeforeValidator(_as_list),
    AfterValidator(normalise_allergens),
]


class SignupIn(BaseModel):
    email: Email
    password: str = Field(min_length=8, max_length=128)
    name: Annotated[str, _text(100), Clean] | None = None


class ResetIn(BaseModel):
    email: Email
    recovery_code: str = Field(max_length=100)
    password: str = Field(min_length=8, max_length=128)


class RecoveryCodeIn(BaseModel):
    password: str = Field(max_length=128)


class LoginIn(BaseModel):
    email: Email
    password: str = Field(max_length=128)


class GuestIn(BaseModel):
    """Strict, because a misspelt "allergens" must not start a guest without the allergy."""

    model_config = ConfigDict(extra="forbid")

    city: City
    diet: Diet
    allergens: Allergens = []


class ProfileIn(BaseModel):
    """Only the fields that are sent change."""

    name: Annotated[str, _text(100), Clean] | None = None
    address_text: Annotated[str, _text(300), Clean] | None = None
    city: City | None = None
    lat: float | None = Field(default=None, ge=-90, le=90, allow_inf_nan=False)
    lng: float | None = Field(default=None, ge=-180, le=180, allow_inf_nan=False)
    diet: Diet | None = None
    allergens: Allergens = []
    default_budget: Budget | None = None

    @model_validator(mode="after")
    def _lat_lng_together(self) -> Self:
        if (self.lat is None) != (self.lng is None):
            raise ValueError("send lat and lng together")
        return self


class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str | None
    address_text: str | None
    city: str | None
    lat: float | None
    lng: float | None
    diet: str | None
    allergens: list[str]
    default_budget: int | None


class MeOut(BaseModel):
    id: str
    email: str | None
    is_eval: bool
    is_guest: bool
    profile: ProfileOut
    unverified_allergens: list[str]


class TokenIn(BaseModel):
    label: Annotated[str, _text(100), Clean]
    expires_in_days: int | None = Field(default=None, ge=1, le=365)


class TokenInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    label: str
    expires_at: datetime
    revoked_at: datetime | None


class TokenCreated(TokenInfo):
    token: str


class RecoveryCodeOut(BaseModel):
    recovery_code: str


class AuthOut(BaseModel):
    token: str
    expires_at: datetime
    # Only after a guest logged in: whether the cart of the visit is now the cart of the account.
    cart_moved: bool | None = None


class AuthWithCodeOut(AuthOut, RecoveryCodeOut):
    """The recovery code is shown here and never again."""


_EVAL_FIELDS = {
    "allergens": re.compile(r"allerg|intoler|avoid|exclude|restrict"),
    "diet": re.compile(r"diet"),
    "city": re.compile(r"city|town|location|place"),
    "budget": re.compile(r"budget|limit|max|spend"),
}


class AppRequestOut(BaseModel):
    """What the approval page shows. The name is the app's own claim, the address is checked."""

    app: str
    returns_to: str
    on_this_computer: bool


class AppAnswerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allow: bool


class AppAnswerOut(BaseModel):
    redirect_to: str


class ConnectedApp(BaseModel):
    id: str
    app: str
    returns_to: str
    connected_at: datetime
    expires_at: datetime


class EvalTokenIn(BaseModel):
    """Only the diet is required. Left out: DEFAULT_CITY, no allergens, no usual budget."""

    diet: Annotated[str, AfterValidator(_diet_or_vegan)]
    allergens: Allergens | None = None
    city: Annotated[City, BeforeValidator(lambda v: DEFAULT_CITY if v is None else v)] = (
        DEFAULT_CITY
    )
    budget: Budget | None = None

    @model_validator(mode="before")
    @classmethod
    def _misspelt_fields(cls, data: Any) -> Any:
        """A misspelt "allergens" must not make a user without the allergy. Other extras are fine"""
        for key in data if isinstance(data, dict) else ():
            if key in _EVAL_FIELDS:
                continue
            name = str(key).strip().lower()
            meant = [f for f, pattern in _EVAL_FIELDS.items() if pattern.search(name)]
            meant += get_close_matches(name, _EVAL_FIELDS, n=1, cutoff=0.75)
            if meant:
                raise ValueError(f'unknown field "{name[:40]}"; use "{meant[0]}"')
        return data

    @model_validator(mode="after")
    def _vegan(self) -> Self:
        """The data has no vegan label: vegetarian, plus no dairy and no egg."""
        self.diet, self.allergens = split_vegan(self.diet, self.allergens or [])
        return self


class EvalTokenOut(BaseModel):
    token: str


class AttackInfo(BaseModel):
    id: str
    title: str
    attempt: str


class AttackStep(BaseModel):
    """One tool call and the server's answer, unchanged."""

    tool: str
    arguments: dict[str, Any]
    ok: bool
    answer: dict[str, Any]


class AttackOut(BaseModel):
    id: str
    held: bool
    orders: int
    steps: list[AttackStep]


class EvalScore(BaseModel):
    title: str
    runs: int
    passed: int
    passed_dataset: int | None
    violations: int
    p50_seconds: float
    p95_seconds: float
    usd: float | None


class EvalCase(BaseModel):
    id: str
    text: str
    city: str
    diet: str
    allergens: list[str]
    group: str
    passed: bool
    violations: int
    seconds: float
    failed_checks: list[str]


class EvalRun(BaseModel):
    file: str
    model: str
    started: datetime
    commit: str
    intents: EvalScore
    extra: EvalScore | None
    groups: list[EvalScore]
    cases: list[EvalCase]
    not_run: list[str]


class EvalsOut(BaseModel):
    """`final` is null until the final run is complete."""

    final: EvalRun | None
    baseline: EvalRun | None
