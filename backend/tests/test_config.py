import pytest

from openops.core.config import Settings


def test_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENOPS_DATABASE_URL", raising=False)
    settings = Settings(_env_file=None)
    assert settings.database_url == "postgresql+asyncpg://openops:openops@localhost:5433/openops"
    assert settings.environment == "development"
    assert settings.max_ingest_bytes == 1_048_576
    assert settings.max_batch_samples == 500
    assert settings.max_future_skew_s == 300


def test_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENOPS_MAX_BATCH_SAMPLES", "10")
    assert Settings().max_batch_samples == 10
