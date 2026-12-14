"""Application settings, read from OPENOPS_* environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="OPENOPS_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://openops:openops@localhost:5433/openops"
    environment: Literal["development", "production"] = "development"
    max_ingest_bytes: int = 1_048_576
    max_batch_samples: int = 500
    max_future_skew_s: int = 300
    # Ingest requests admitted per agent key per minute; 0 disables the limit.
    ingest_rate_per_min: int = Field(default=120, ge=0)
    # Seconds between offline checks; 0 disables the background loop (tests run it directly).
    offline_check_s: float = 15
    # Retention (ADR-0002): samples, then resolved alerts and events, older than these are
    # removed every `retention_interval_s` seconds; 0 disables the loop (tests run it directly).
    retention_samples_days: int = Field(default=7, ge=1)
    retention_history_days: int = Field(default=90, ge=1)
    retention_interval_s: float = 3600
    # Dashboard administrator (single account). Login is disabled until both are set.
    admin_user: str | None = None
    admin_password_hash: str | None = None
    session_ttl_h: float = 12
    session_idle_h: float = 2
    # Explicit, not derived from `environment`: secure by default;
    # disable only for plain-HTTP setups such as the local demo.
    session_cookie_secure: bool = True
    # Origins allowed to send state-changing requests (comma-separated in the environment).
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    # Proxies whose X-Forwarded-For is trusted (comma-separated IPs); empty trusts nobody.
    trusted_proxies: str = ""

    def allowed_origin_set(self) -> frozenset[str]:
        return frozenset(
            o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()
        )

    def trusted_proxy_list(self) -> list[str]:
        return [p.strip() for p in self.trusted_proxies.split(",") if p.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
