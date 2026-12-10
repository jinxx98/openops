"""Application settings, read from OPENOPS_* environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="OPENOPS_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://openops:openops@localhost:5433/openops"
    environment: Literal["development", "production"] = "development"
    max_ingest_bytes: int = 1_048_576
    max_batch_samples: int = 500
    max_future_skew_s: int = 300


@lru_cache
def get_settings() -> Settings:
    return Settings()
