from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    database_url: str = Field(min_length=1, repr=False)
    session_token_days: int = Field(default=7, ge=1)
    api_token_days: int = Field(default=90, ge=1)
    eval_token_days: int = Field(default=7, ge=1)
    # Seconds after placing: PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED.
    order_schedule_seconds: tuple[int, int, int, int, int] = (0, 20, 60, 120, 180)
    order_tick_seconds: float = Field(default=2, gt=0)

    @field_validator("order_schedule_seconds")
    @classmethod
    def _increasing(cls, value: tuple[int, ...]) -> tuple[int, ...]:
        if value[0] != 0 or list(value) != sorted(set(value)):
            raise ValueError("must start at 0 and strictly increase")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
