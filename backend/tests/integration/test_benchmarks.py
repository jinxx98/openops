import statistics
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import httpx2 as httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from openops.models import Server
from openops.services.servers import register_server

from ..conftest import ADMIN_PASSWORD

pytestmark = [pytest.mark.anyio, pytest.mark.benchmark]
THRESHOLD_S = 2.0  # generous: catches a missing index, not machine noise


@pytest.fixture
async def admin(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="https://test") as client:
        await client.post(
            "/api/v1/auth/login", json={"username": "admin", "password": ADMIN_PASSWORD}
        )
        yield client


async def test_seven_days_response_time(
    admin: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    async with sessions() as s:
        server, _ = await register_server(s, "bench-01")
    async with sessions() as s:
        await s.execute(
            text(
                "INSERT INTO metric_samples (server_id, ts, received_at, scope, agent_uptime_s, cpu_pct,"
                " mem_used_bytes, mem_limit_bytes, net_rx_bytes, net_tx_bytes)"
                " SELECT :sid, now() - make_interval(secs => 15 * n), now(), 'cgroup', 1, 50, 1, 2, 0, 0"
                " FROM generate_series(0, 40319) AS n"
            ),
            {"sid": server.id},
        )
        await s.execute(update(Server).values(last_seen_at=datetime.now(UTC)))
        await s.commit()
    timings = []
    for _ in range(5):
        started = time.perf_counter()
        response = await admin.get(f"/api/v1/servers/{server.id}/metrics?range=7d")
        timings.append(time.perf_counter() - started)
        assert response.status_code == 200
    median = statistics.median(timings)
    print(f"\n7-day metrics: median {median * 1000:.0f} ms over 5 requests")
    assert median < THRESHOLD_S


async def test_server_list_response_time(
    admin: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    """The list is polled every 15 s: it must not slow down as history grows."""
    for name in ("bench-a", "bench-b", "bench-c"):
        async with sessions() as s:
            server, _ = await register_server(s, name)
        async with sessions() as s:
            await s.execute(
                text(
                    "INSERT INTO metric_samples (server_id, ts, received_at, scope, agent_uptime_s, cpu_pct,"
                    " mem_used_bytes, mem_limit_bytes, net_rx_bytes, net_tx_bytes)"
                    " SELECT :sid, now() - make_interval(secs => 15 * n), now(), 'cgroup', 1, 50, 1, 2, 0, 0"
                    " FROM generate_series(0, 40319) AS n"
                ),
                {"sid": server.id},
            )
            await s.execute(
                text(
                    "INSERT INTO service_checks (server_id, ts, name, kind, ok, latency_ms, detail)"
                    " SELECT server_id, ts, 'web', 'tcp', true, 1, 'connected' FROM metric_samples"
                    " WHERE server_id = :sid"
                ),
                {"sid": server.id},
            )
            await s.execute(
                update(Server).where(Server.id == server.id).values(last_seen_at=datetime.now(UTC))
            )
            await s.commit()
    timings = []
    for _ in range(5):
        started = time.perf_counter()
        response = await admin.get("/api/v1/servers")
        timings.append(time.perf_counter() - started)
        assert response.status_code == 200 and len(response.json()) == 3
    median = statistics.median(timings)
    print(f"\nserver list: median {median * 1000:.0f} ms over 5 requests (3 servers x 7 days)")
    assert median < 0.2


async def test_pruning_a_day_of_three_servers(sessions: async_sessionmaker[AsyncSession]) -> None:
    """Hourly retention after a missed day: one day of three servers, with disks and checks."""
    from openops.services.retention import prune

    for name in ("prune-a", "prune-b", "prune-c"):
        async with sessions() as s:
            server, _ = await register_server(s, name)
        async with sessions() as s:
            await s.execute(
                text(
                    "INSERT INTO metric_samples (server_id, ts, received_at, scope, agent_uptime_s, cpu_pct,"
                    " mem_used_bytes, mem_limit_bytes, net_rx_bytes, net_tx_bytes)"
                    " SELECT :sid, now() - make_interval(secs => 15 * n), now(), 'cgroup', 1, 50, 1, 2, 0, 0"
                    " FROM generate_series(0, 46079) AS n"  # 8 days
                ),
                {"sid": server.id},
            )
            for table, columns, values in (
                ("disk_samples", "mount, used_bytes, total_bytes", "'/', 1, 2"),
                (
                    "service_checks",
                    "name, kind, ok, latency_ms, detail",
                    "'web', 'tcp', true, 1, 'ok'",
                ),
            ):
                await s.execute(
                    text(
                        f"INSERT INTO {table} (server_id, ts, {columns})"
                        f" SELECT server_id, ts, {values} FROM metric_samples WHERE server_id = :sid"
                    ),
                    {"sid": server.id},
                )
            await s.commit()
    started = time.perf_counter()
    result = await prune(sessions, datetime.now(UTC), samples_days=7, history_days=90)
    elapsed = time.perf_counter() - started
    print(f"\nretention: {result.samples} samples (plus disks and checks) in {elapsed:.2f} s")
    assert result.samples >= 3 * 5759
    assert elapsed < THRESHOLD_S
