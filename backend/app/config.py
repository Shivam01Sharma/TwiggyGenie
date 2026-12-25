from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    database_url: str = Field(min_length=1, repr=False)
    session_token_days: int = Field(default=7, ge=1)
    api_token_days: int = Field(default=90, ge=1)
    eval_token_days: int = Field(default=7, ge=1)
    guest_token_days: int = Field(default=1, ge=1)
    # Seconds after placing: PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED.
    order_schedule_seconds: tuple[int, int, int, int, int] = (0, 20, 60, 120, 180)
    order_tick_seconds: float = Field(default=2, gt=0)
    # Any OpenAI-compatible provider. Without these the API runs, but /api/chat answers 503.
    llm_base_url: str = ""
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = ""
    # A second provider for when the first is rate limited or down. Off unless all three are set.
    llm_fallback_base_url: str = ""
    llm_fallback_api_key: SecretStr = SecretStr("")
    llm_fallback_model: str = ""
    # Header in which the host itself puts the visitor's IP, e.g. cf-connecting-ip on Render.
    # Leave empty unless the host overwrites it, or visitors can dodge the login limit.
    client_ip_header: str = ""
    # Shared with the web app, which then may report its visitors' IPs (see app/client_ip.py).
    web_proxy_secret: SecretStr = SecretStr("")
    llm_timeout_seconds: float = Field(default=60, gt=0)

    @property
    def has_fallback(self) -> bool:
        key = self.llm_fallback_api_key.get_secret_value()
        return bool(self.llm_fallback_base_url and key and self.llm_fallback_model)

    @field_validator("order_schedule_seconds")
    @classmethod
    def _increasing(cls, value: tuple[int, ...]) -> tuple[int, ...]:
        if value[0] != 0 or list(value) != sorted(set(value)):
            raise ValueError("must start at 0 and strictly increase")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
