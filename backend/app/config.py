from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    database_url: str = Field(min_length=1, repr=False)
    session_token_days: int = Field(default=7, ge=1)
    api_token_days: int = Field(default=90, ge=1)
    eval_token_days: int = Field(default=7, ge=1)


@lru_cache
def get_settings() -> Settings:
    return Settings()
