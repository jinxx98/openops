from typing import Any

import httpx2 as httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from openops.models import ServiceCheck

from .test_ingest import post, recent, sample

pytestmark = pytest.mark.anyio


def with_checks(ts_seconds_ago: int) -> dict[str, Any]:
    data = sample(recent(ts_seconds_ago))
    data["checks"] = [
        {"name": "web", "kind": "http", "ok": False, "latency_ms": 3.5, "detail": "status 503"},
        {"name": "nginx", "kind": "process", "ok": True, "latency_ms": None, "detail": "pid 7"},
    ]
    return data


async def stored_checks(sessions: async_sessionmaker[AsyncSession]) -> list[ServiceCheck]:
    async with sessions() as session:
        return list((await session.scalars(select(ServiceCheck).order_by(ServiceCheck.name))).all())


async def test_checks_stored_with_sample(
    client: httpx.AsyncClient,
    key: str,
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    response = await post(client, key, [with_checks(15)])
    assert response.status_code == 200
    checks = await stored_checks(sessions)
    assert [(c.name, c.kind, c.ok, c.detail) for c in checks] == [
        ("nginx", "process", True, "pid 7"),
        ("web", "http", False, "status 503"),
    ]


async def test_duplicate_sample_does_not_duplicate_checks(
    client: httpx.AsyncClient,
    key: str,
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    batch = [with_checks(15)]
    await post(client, key, batch)
    await post(client, key, batch)
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(ServiceCheck)) == 2
