"""Application settings loaded from environment variables."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Campus LMS API (THPT GDPT 2018)"
    database_url: str = "postgresql+asyncpg://cla_user:cla_secret_2026@localhost:5432/campus_lms"
    jwt_secret_key: str = "dev-secret-change-in-production-min-32-bytes"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 120


settings = Settings()
