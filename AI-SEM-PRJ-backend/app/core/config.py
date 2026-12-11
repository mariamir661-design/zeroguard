from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AI Zero-Day Vulnerability Prediction API"
    api_prefix: str = "/api/v1"
    version: str = "1.0.0"
    risk_threshold: float = 0.30
    high_risk_threshold: float = 0.75
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_database: str = "zeroguard"
    mongodb_scan_collection: str = "scans"
    mongodb_timeout_ms: int = 1000
    gemini_api_key: str | None = None
    google_api_key: str | None = None
    gemini_model: str = "gemini-2.0-flash"


@lru_cache
def get_settings() -> Settings:
    return Settings()
