"""Shared fixtures. Integration tests use a throw-away PostgreSQL database per session."""

import asyncio
import os
import secrets
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import asyncpg
import httpx2 as httpx
import pytest
from alembic.config import Config
from fastapi import FastAPI
from sqlalchemy import insert, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from alembic import command
from openops.core.config import Settings
from openops.core.passwords import hash_password
from openops.db import create_engine, get_session, session_factory
from openops.main import create_app
from openops.models import AlertRule
from openops.models.alerting import DEFAULT_RULES

BACKEND_DIR = Path(__file__).resolve().parents[1]
TABLES = "servers, metric_samples, disk_samples, service_checks, sessions, alerts, events"


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if "integration" in item.path.parts:
            item.add_marker(pytest.mark.integration)


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    return "asyncio"


def _maintenance_url() -> URL:
    raw = os.environ.get("OPENOPS_TEST_DATABASE_URL")
    if not raw:
        pytest.skip("set OPENOPS_TEST_DATABASE_URL to run integration tests")
    return make_url(raw)


def _admin(url: URL, sql: str) -> None:
    async def run() -> None:
        dsn = url.set(drivername="postgresql").render_as_string(hide_password=False)
        conn = await asyncpg.connect(dsn)
        try:
            await conn.execute(sql)
        finally:
            await conn.close()

    asyncio.run(run())


def create_database() -> str:
    """Create an empty database with a random name and return its SQLAlchemy URL."""
    maintenance = _maintenance_url()
    name = f"openops_test_{secrets.token_hex(4)}"
    _admin(maintenance, f'CREATE DATABASE "{name}"')
    return maintenance.set(database=name).render_as_string(hide_password=False)


def drop_database(url: str) -> None:
    parsed = make_url(url)
    _admin(_maintenance_url(), f'DROP DATABASE IF EXISTS "{parsed.database}" WITH (FORCE)')


def alembic_config(url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return config


@pytest.fixture(scope="session")
def test_database_url() -> Iterator[str]:
    url = create_database()
    try:
        command.upgrade(alembic_config(url), "head")
        yield url
    finally:
        drop_database(url)


@pytest.fixture
def fresh_database_url() -> Iterator[str]:
    """An empty, unmigrated database for migration tests."""
    url = create_database()
    try:
        yield url
    finally:
        drop_database(url)


@pytest.fixture
async def engine(test_database_url: str) -> AsyncIterator[AsyncEngine]:
    eng = create_engine(test_database_url)
    async with eng.begin() as conn:
        await conn.execute(text(f"TRUNCATE {TABLES}, alert_rules RESTART IDENTITY CASCADE"))
        await conn.execute(insert(AlertRule), [dict(rule) for rule in DEFAULT_RULES])
    yield eng
    await eng.dispose()


@pytest.fixture
def sessions(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return session_factory(engine)


ADMIN_PASSWORD = "correct horse battery staple"


def wired_app(sessions: async_sessionmaker[AsyncSession], settings: Settings) -> FastAPI:
    application = create_app(settings)

    async def test_session() -> AsyncIterator[AsyncSession]:
        async with sessions() as session:
            yield session

    application.dependency_overrides[get_session] = test_session
    return application


@pytest.fixture
def app(sessions: async_sessionmaker[AsyncSession]) -> FastAPI:
    """The real application, wired to the per-test database, with an admin account."""
    return wired_app(
        sessions,
        Settings(
            _env_file=None,
            admin_user="admin",
            admin_password_hash=hash_password(ADMIN_PASSWORD),
        ),
    )


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


@pytest.fixture
async def key(sessions: async_sessionmaker[AsyncSession]) -> str:
    """API key of a registered server named api-01."""
    from openops.services.servers import register_server

    async with sessions() as session:
        _, api_key = await register_server(session, "api-01")
    return api_key
