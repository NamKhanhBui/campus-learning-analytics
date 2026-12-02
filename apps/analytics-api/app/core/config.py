"""Configuration settings for Analytics Serving API."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]


class AnalyticsSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Campus Learning Analytics API (OLAP)"
    jwt_secret_key: str = "dev-secret-change-in-production-min-32-bytes"
    jwt_algorithm: str = "HS256"
    duckdb_max_memory: str = "8GB"
    duckdb_temp_dir: str = str((ROOT_DIR / "data" / "aggregated" / "_tmp_duckdb").resolve())
    data_dir: str = str((ROOT_DIR / "data").resolve())


settings = AnalyticsSettings()
