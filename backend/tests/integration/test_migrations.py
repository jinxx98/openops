import asyncio
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine

from alembic import command
from openops.db import create_engine

from ..conftest import alembic_config

EXPECTED = {
    "servers",
    "metric_samples",
    "disk_samples",
    "service_checks",
    "sessions",
    "alert_rules",
    "alerts",
    "events",
}


async def table_names(url: str) -> set[str]:
    eng = create_engine(url)
    try:
        async with eng.connect() as conn:
            names = await conn.run_sync(lambda c: set(inspect(c).get_table_names()))
    finally:
        await eng.dispose()
    return names - {"alembic_version"}


def test_upgrade_and_downgrade(fresh_database_url: str) -> None:
    # Synchronous on purpose: Alembic's async env starts its own event loop.
    config = alembic_config(fresh_database_url)
    command.upgrade(config, "head")
    assert asyncio.run(table_names(fresh_database_url)) == EXPECTED
    command.downgrade(config, "base")
    assert asyncio.run(table_names(fresh_database_url)) == set()


@pytest.mark.anyio
async def test_sample_requires_existing_server(engine: AsyncEngine) -> None:
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO metric_samples (server_id, ts, received_at, scope, agent_uptime_s)"
                    " VALUES (:id, :ts, :ts, 'host', 1)"
                ),
                {"id": uuid.uuid4(), "ts": datetime.now(UTC)},
            )


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("cpu_pct", "'NaN'::float8"),
        ("cpu_pct", "101"),
        ("host_uptime_s", "'Infinity'::float8"),
        ("host_uptime_s", "'NaN'::float8"),
        ("mem_used_bytes", "-1"),
        ("cpu_limit", "0"),
        ("scope", "'vm'"),
    ],
)
async def test_database_rejects_invalid_values(
    engine: AsyncEngine, column: str, value: str
) -> None:
    server_id = uuid.uuid4()
    async with engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO servers (id, name, api_key_hash) VALUES (:id, 'web-01', :h)"),
            {"id": server_id, "h": "0" * 64},
        )
    columns = "server_id, ts, received_at, scope, agent_uptime_s"
    values = ":id, :ts, :ts, 'host', 1"
    if column == "scope":
        columns, values = (
            "server_id, ts, received_at, agent_uptime_s, scope",
            ":id, :ts, :ts, 1, 'vm'",
        )
    else:
        columns, values = f"{columns}, {column}", f"{values}, {value}"
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                text(f"INSERT INTO metric_samples ({columns}) VALUES ({values})"),
                {"id": server_id, "ts": datetime.now(UTC)},
            )


def test_migration_seeds_default_rules(fresh_database_url: str) -> None:
    command.upgrade(alembic_config(fresh_database_url), "head")

    async def names() -> list[str]:
        eng = create_engine(fresh_database_url)
        try:
            async with eng.connect() as conn:
                rows = await conn.execute(text("SELECT name FROM alert_rules ORDER BY name"))
                return [r[0] for r in rows]
        finally:
            await eng.dispose()

    assert asyncio.run(names()) == ["Disk almost full", "High CPU", "High memory"]
