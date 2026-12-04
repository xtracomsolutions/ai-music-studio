"""Application settings, loaded from environment variables (see .env.example)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AI Music Studio API"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False

    database_url: str = "postgresql+psycopg://ams:ams@localhost:5432/ams"

    # Auth
    jwt_secret: str = Field(default="change-me-in-production-please-32b+", min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 60 * 24 * 7
    session_cookie_name: str = "ams_session"
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # CORS (only needed when the frontend is not served through the same-origin proxy)
    cors_origins: list[str] = ["http://localhost:3000"]

    # Rate limiting (per client IP, per route group)
    rate_limit_auth_per_minute: int = 10
    rate_limit_default_per_minute: int = 240

    # Storage quota defaults (bytes) per plan
    free_storage_quota_bytes: int = 2 * 1024**3

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
