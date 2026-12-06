"""Application settings loaded from environment variables."""
from functools import lru_cache
import os

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_database_url() -> str:
    if os.getenv("RENDER"):
        return "sqlite:////tmp/studioagent.db"
    return "sqlite:///./studioagent.db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"

    # Credentials (server-side only)
    cloudflare_account_id: str = ""
    cloudflare_api_token: str = ""
    gemini_api_key: str = ""
    fal_key: str = ""
    enable_paid_image_providers: bool = False

    # Models
    gemini_text_model: str = "gemini-3.5-flash-lite"
    gemini_image_model: str = "gemini-3.1-flash-image"

    # Infrastructure
    database_url: str = Field(default_factory=_default_database_url)
    redis_url: str = "redis://localhost:6379/0"
    cors_origins: str = "http://localhost:3000"

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, v):
        if v is None or (isinstance(v, str) and not v.strip()):
            return _default_database_url()
        return v.strip() if isinstance(v, str) else v

    # Limits and spending protection
    max_upload_mb: int = 8
    min_image_px: int = 64
    max_image_px: int = 4096
    max_prompt_chars: int = 1000
    daily_budget_usd: float = 2.00
    daily_generation_limit: int = 25
    max_cost_per_request_usd: float = 0.10
    rate_limit_per_minute: int = 4
    app_access_token: str = ""  # when set, required in the X-Access-Token header

    # Agent behaviour
    provider_timeout_seconds: float = 90.0
    llm_timeout_seconds: float = 30.0
    max_retries: int = Field(default=2, ge=0, le=2)
    retry_backoff_seconds: float = 1.5
    job_ttl_seconds: int = 3600

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
