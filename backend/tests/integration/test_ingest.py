from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2 as httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from openops.api.deps import authenticated_server
from openops.core.config import Settings
from openops.models import DiskSample, MetricSample, Server
from openops.repositories.samples import SampleRepository
from openops.schemas.ingest import IngestBatch, IngestResult
from openops.services.ingest import ingest
from openops.services.servers import register_server

from ..test_ingest_schema import documented_example

pytestmark = pytest.mark.anyio
URL = "/api/v1/ingest"


def sample(ts: datetime, hostname: str = "api-01") -> dict[str, Any]:
    data = documented_example()
    data["ts"] = ts.strftime("%Y-%m-%dT%H:%M:%SZ")
    data["system"] = {**data["system"], "hostname": hostname}
    return data


def recent(seconds_ago: int) -> datetime:
    return (datetime.now(UTC) - timedelta(seconds=seconds_ago)).replace(microsecond=0)


def distinct_timestamps(count: int) -> list[datetime]:
    """One clock reading, then fixed offsets: calling recent() in a loop can repeat a second."""
    base = recent(0)
    return [base - timedelta(seconds=i + 1) for i in range(count)]


async def post(
    client: httpx.AsyncClient, key: str, samples: list[dict[str, Any]]
) -> httpx.Response:
    return await client.post(
        URL, json={"samples": samples}, headers={"Authorization": f"Bearer {key}"}
    )


async def counts(sessions: async_sessionmaker[AsyncSession]) -> tuple[int, int]:
    async with sessions() as session:
        samples = await session.scalar(select(func.count()).select_from(MetricSample))
        disks = await session.scalar(select(func.count()).select_from(DiskSample))
    return samples or 0, disks or 0


async def stored_server(sessions: async_sessionmaker[AsyncSession]) -> Server:
    async with sessions() as session:
        return (await session.execute(select(Server))).scalar_one()


async def test_ingest_stores_samples_and_disks(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    response = await post(client, key, [sample(recent(30)), sample(recent(15))])
    assert response.status_code == 200
    assert response.json() == {"accepted": 2, "duplicates": 0}
    assert await counts(sessions) == (2, 2)


async def test_retried_batch_stores_no_duplicates(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    batch = [sample(recent(30)), sample(recent(15))]
    await post(client, key, batch)
    response = await post(client, key, batch)
    assert response.status_code == 200
    assert response.json() == {"accepted": 0, "duplicates": 2}
    assert await counts(sessions) == (2, 2)


async def test_mixed_batch_stores_only_new_samples(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    old = sample(recent(30))
    await post(client, key, [old])
    response = await post(client, key, [old, sample(recent(15))])
    assert response.json() == {"accepted": 1, "duplicates": 1}
    assert await counts(sessions) == (2, 2)


async def test_duplicate_ts_in_batch_is_422(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    ts = recent(30)
    response = await post(client, key, [sample(ts), sample(ts), sample(recent(15))])
    assert response.status_code == 422
    assert ts.strftime("%Y-%m-%dT%H:%M:%SZ") in response.json()["detail"]
    assert await counts(sessions) == (0, 0)


async def test_ingest_updates_server_status(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    newest = recent(15)
    await post(client, key, [sample(recent(30), "older-name"), sample(newest, "api-01")])
    server = await stored_server(sessions)
    assert server.status == "online"
    assert server.last_seen_at is not None
    assert server.last_sample_at == newest
    assert server.hostname == "api-01"
    assert server.os_name == "Ubuntu 24.04.1 LTS"


async def test_older_batch_does_not_overwrite_metadata(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    newer = recent(10)
    await post(client, key, [sample(newer, "new")])
    first_seen = (await stored_server(sessions)).last_seen_at
    await post(client, key, [sample(recent(60), "old")])
    server = await stored_server(sessions)
    assert server.hostname == "new"
    assert server.last_sample_at == newer
    assert first_seen is not None and server.last_seen_at is not None
    assert server.last_seen_at > first_seen


async def test_failure_rolls_back_whole_batch(
    app: FastAPI,
    key: str,
    sessions: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def failing_disks(self: SampleRepository, *args: object) -> None:
        raise RuntimeError("disk insert failed")

    monkeypatch.setattr(SampleRepository, "insert_disks", failing_disks)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        response = await post(http, key, [sample(recent(30))])
    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/problem+json")
    assert await counts(sessions) == (0, 0)
    server = await stored_server(sessions)
    assert server.last_seen_at is None and server.status == "unknown"


async def test_future_sample_rejected(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    future = datetime.now(UTC) + timedelta(minutes=10)
    response = await post(client, key, [sample(recent(15)), sample(future)])
    assert response.status_code == 422
    assert await counts(sessions) == (0, 0)


async def test_received_at_recorded(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    old = datetime.now(UTC) - timedelta(days=1)
    before = datetime.now(UTC)
    await post(client, key, [sample(old)])
    async with sessions() as session:
        row = (await session.execute(select(MetricSample))).scalar_one()
    assert row.ts == old.replace(microsecond=0)
    assert row.received_at >= before - timedelta(seconds=1)


async def test_too_many_samples_is_422(client: httpx.AsyncClient, key: str) -> None:
    batch = [sample(ts) for ts in distinct_timestamps(501)]
    response = await post(client, key, batch)
    assert response.status_code == 422
    assert "at most 500 samples" in response.json()["detail"]


async def test_non_json_body_is_422(client: httpx.AsyncClient, key: str) -> None:
    response = await client.post(
        URL,
        content=b"not json",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")


async def test_oversized_body_is_413(client: httpx.AsyncClient, key: str) -> None:
    response = await client.post(
        URL,
        content=b"{" + b" " * 2_000_000 + b"}",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    assert response.status_code == 413


async def test_ingest_requires_key(client: httpx.AsyncClient) -> None:
    response = await client.post(URL, json={"samples": [sample(recent(15))]})
    assert response.status_code == 401


async def test_auth_checked_before_body_validation(client: httpx.AsyncClient) -> None:
    response = await client.post(
        URL, content=b"not json", headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 401


async def test_largest_allowed_batch_is_stored(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    """500 samples x 32 disks exceeds a single statement's parameter limit if sent at once."""
    async with sessions() as session:
        server, _ = await register_server(session, "big-01")
    disks = [{"mount": f"/m{i:02}", "used_bytes": 1, "total_bytes": 2} for i in range(32)]
    batch = IngestBatch.model_validate(
        {"samples": [{**sample(ts), "disks": disks} for ts in distinct_timestamps(500)]}
    )
    async with sessions() as session:
        loaded = await session.get(Server, server.id)
        assert loaded is not None
        result = await ingest(
            session, loaded, batch, now=datetime.now(UTC), settings=Settings(_env_file=None)
        )
    assert result == IngestResult(accepted=500, duplicates=0)
    assert await counts(sessions) == (500, 16_000)


async def test_no_transaction_left_open_after_authentication(
    sessions: async_sessionmaker[AsyncSession], key: str
) -> None:
    async with sessions() as session:
        server = await authenticated_server(session, f"Bearer {key}")
        assert server.name == "api-01"
        assert not session.in_transaction()


async def test_agent_interval_is_stored(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await post(client, key, [{**sample(recent(30)), "interval_s": 60}])
    assert (await stored_server(sessions)).expected_interval_s == 60
    older_agent = sample(recent(15))
    del older_agent["interval_s"]  # agents before M5 do not send the field
    await post(client, key, [older_agent])
    assert (await stored_server(sessions)).expected_interval_s == 60


@pytest.mark.parametrize("value", [0, 3601, 1.5])
async def test_invalid_interval_rejected(
    client: httpx.AsyncClient, key: str, value: object
) -> None:
    response = await post(client, key, [{**sample(recent(15)), "interval_s": value}])
    assert response.status_code == 422
