import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2 as httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from openops.models import Server
from openops.services.liveness import check_offline
from openops.services.servers import register_server

from ..conftest import ADMIN_PASSWORD

pytestmark = pytest.mark.anyio
ORIGIN = datetime(2000, 1, 1, tzinfo=UTC)


@pytest.fixture
async def admin(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="https://test") as client:
        response = await client.post(
            "/api/v1/auth/login", json={"username": "admin", "password": ADMIN_PASSWORD}
        )
        assert response.status_code == 204
        yield client


async def new_server(sessions: async_sessionmaker[AsyncSession], name: str) -> uuid.UUID:
    async with sessions() as s:
        server, _ = await register_server(s, name)
    return server.id


async def insert_samples(
    sessions: async_sessionmaker[AsyncSession], server_id: uuid.UUID, rows: list[dict[str, Any]]
) -> None:
    async with sessions() as s:
        for row in rows:
            values = {
                "cpu_pct": None,
                "mem_used_bytes": None,
                "mem_limit_bytes": None,
                "net_rx_bytes": None,
                "net_tx_bytes": None,
                "interval_s": None,
                **row,
            }
            await s.execute(
                text(
                    "INSERT INTO metric_samples (server_id, ts, received_at, scope, agent_uptime_s,"
                    " cpu_pct, mem_used_bytes, mem_limit_bytes, net_rx_bytes, net_tx_bytes,"
                    " interval_s)"
                    " VALUES (:sid, :ts, :ts, 'cgroup', 1, :cpu_pct, :mem_used_bytes,"
                    " :mem_limit_bytes, :net_rx_bytes, :net_tx_bytes, :interval_s)"
                ),
                {"sid": server_id, **values},
            )
        last = max(row["ts"] for row in rows)
        await s.execute(
            update(Server)
            .where(Server.id == server_id)
            .values(last_seen_at=last, hostname="h", status="online")
        )
        await s.commit()


def now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


async def rates(admin: httpx.AsyncClient, sid: uuid.UUID) -> list[float | None]:
    body = (await admin.get(f"/api/v1/servers/{sid}/metrics?range=1h")).json()
    assert body["step_s"] == 15
    return [p["net_rx_rate"] for p in body["points"]]


async def test_read_endpoints_require_session(
    app: FastAPI, sessions: async_sessionmaker[AsyncSession]
) -> None:
    sid = await new_server(sessions, "web-01")
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="https://test") as anonymous:
        for path in ("/api/v1/servers", f"/api/v1/servers/{sid}", f"/api/v1/servers/{sid}/metrics"):
            response = await anonymous.get(path)
            assert response.status_code == 401, path
            assert response.headers["content-type"].startswith("application/problem+json")


async def test_agent_key_cannot_read(app: FastAPI, key: str) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="https://test") as agent:
        response = await agent.get("/api/v1/servers", headers={"Authorization": f"Bearer {key}"})
    assert response.status_code == 401


async def test_new_server_has_unknown_status_and_no_metrics(
    admin: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    sid = await new_server(sessions, "web-01")
    listing = (await admin.get("/api/v1/servers")).json()
    assert listing[0]["status"] == "unknown" and listing[0]["latest"] is None
    detail = (await admin.get(f"/api/v1/servers/{sid}")).json()
    assert detail["status"] == "unknown" and detail["disks"] == [] and detail["checks"] == []
    metrics = (await admin.get(f"/api/v1/servers/{sid}/metrics?range=24h")).json()
    assert metrics == {"step_s": 300, "points": [], "disks": {}}


async def test_summary_values(
    admin: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    sid = await new_server(sessions, "api-01")
    t = now() - timedelta(seconds=5)
    await insert_samples(
        sessions,
        sid,
        [
            {
                "ts": t - timedelta(seconds=15),
                "cpu_pct": 10,
                "mem_used_bytes": 100,
                "mem_limit_bytes": 400,
                "net_rx_bytes": 1000,
                "net_tx_bytes": 500,
            },
            {
                "ts": t,
                "cpu_pct": 30,
                "mem_used_bytes": 200,
                "mem_limit_bytes": 400,
                "net_rx_bytes": 2500,
                "net_tx_bytes": 800,
            },
        ],
    )
    async with sessions() as s:
        await s.execute(
            text(
                "INSERT INTO disk_samples VALUES (:sid, :ts, '/', 25, 100), (:sid, :ts, '/data', 1, 100)"
            ),
            {"sid": sid, "ts": t},
        )
        await s.execute(
            text(
                "INSERT INTO service_checks VALUES (:sid, :ts, 'a', 'tcp', true, 1, 'ok'),"
                " (:sid, :ts, 'b', 'http', false, null, 'status 503')"
            ),
            {"sid": sid, "ts": t},
        )
        await s.commit()
    [summary] = (await admin.get("/api/v1/servers")).json()
    assert summary["name"] == "api-01" and summary["status"] == "online"
    latest = summary["latest"]
    assert latest["cpu_pct"] == 30 and latest["mem_used_bytes"] == 200
    assert latest["disk_root_pct"] == 25
    assert latest["net_rx_rate"] == pytest.approx(100) and latest["net_tx_rate"] == pytest.approx(
        20
    )
    assert summary["checks"] == {"passing": 1, "failing": 1}
    detail = (await admin.get(f"/api/v1/servers/{sid}")).json()
    assert [d["mount"] for d in detail["disks"]] == ["/", "/data"]
    assert {c["name"]: c["ok"] for c in detail["checks"]} == {"a": True, "b": False}


async def test_server_goes_offline_after_three_intervals(
    admin: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    sid = await new_server(sessions, "db-01")
    await insert_samples(sessions, sid, [{"ts": now() - timedelta(seconds=44), "cpu_pct": 1}])
    assert (await admin.get(f"/api/v1/servers/{sid}")).json()["status"] == "online"
    async with sessions() as s:
        await s.execute(update(Server).values(last_seen_at=now() - timedelta(seconds=46)))
        await s.commit()
    # From M5 the status is the stored column, maintained by the offline detector.
    async with sessions() as s:
        await check_offline(s, datetime.now(UTC))
    assert (await admin.get(f"/api/v1/servers/{sid}")).json()["status"] == "offline"


async def test_unknown_server_is_404(admin: httpx.AsyncClient) -> None:
    response = await admin.get(f"/api/v1/servers/{uuid.uuid4()}")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")


async def test_metrics_buckets_average(
    admin: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    sid = await new_server(sessions, "web-01")
    step = 90
    elapsed = int((now() - ORIGIN).total_seconds())
    bucket = ORIGIN + timedelta(seconds=(elapsed // step - 2) * step)
    await insert_samples(
        sessions,
        sid,
        [
            {
                "ts": bucket + timedelta(seconds=15 * i),
                "cpu_pct": 10 * (i + 1),
                "mem_used_bytes": 100 * (i + 1),
                "mem_limit_bytes": 1000,
            }
            for i in range(6)
        ],
    )
    body = (await admin.get(f"/api/v1/servers/{sid}/metrics?range=6h")).json()
    assert body["step_s"] == step
    [point] = body["points"]
    assert point["t"].startswith(bucket.strftime("%Y-%m-%dT%H:%M:%S"))
    assert point["cpu_pct"] == pytest.approx(35)
    assert point["mem_pct"] == pytest.approx(35)


async def test_rate_with_one_sample_per_bucket(
    admin: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    sid = await new_server(sessions, "web-01")
    end = now() - timedelta(seconds=5)
    await insert_samples(
        sessions,
        sid,
        [
            {
                "ts": end - timedelta(seconds=15 * (19 - i)),
                "net_rx_bytes": 1500 * i,
                "net_tx_bytes": 0,
            }
            for i in range(20)
        ],
    )
    values = [r for r in await rates(admin, sid) if r is not None]
    assert len(values) == 19
    assert values == pytest.approx([100.0] * 19)


async def test_rate_uses_elapsed_time(
    admin: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    sid = await new_server(sessions, "web-01")
    t0 = now() - timedelta(minutes=10)
    await insert_samples(
        sessions,
        sid,
        [
            {"ts": t0, "net_rx_bytes": 0, "net_tx_bytes": 0},
            {"ts": t0 + timedelta(seconds=15), "net_rx_bytes": 1500, "net_tx_bytes": 0},
            {"ts": t0 + timedelta(seconds=60), "net_rx_bytes": 4500, "net_tx_bytes": 0},
        ],
    )
    values = [r for r in await rates(admin, sid) if r is not None]
    assert values == pytest.approx([100.0, 3000 / 45])


async def test_rate_skips_counter_reset(
    admin: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    sid = await new_server(sessions, "web-01")
    t0 = now() - timedelta(minutes=10)
    await insert_samples(
        sessions,
        sid,
        [
            {"ts": t0, "net_rx_bytes": 10_000, "net_tx_bytes": 0},
            {"ts": t0 + timedelta(seconds=15), "net_rx_bytes": 500, "net_tx_bytes": 0},
            {"ts": t0 + timedelta(seconds=30), "net_rx_bytes": 2000, "net_tx_bytes": 0},
        ],
    )
    assert [r for r in await rates(admin, sid) if r is not None] == pytest.approx([100.0])
    assert all(r is None or r >= 0 for r in await rates(admin, sid))


async def test_first_point_uses_sample_before_range(
    admin: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    sid = await new_server(sessions, "web-01")
    start = now() - timedelta(hours=1)
    await insert_samples(
        sessions,
        sid,
        [
            {"ts": start - timedelta(seconds=10), "net_rx_bytes": 0, "net_tx_bytes": 0},
            {"ts": start + timedelta(seconds=5), "net_rx_bytes": 1500, "net_tx_bytes": 0},
        ],
    )
    assert await rates(admin, sid) == pytest.approx([100.0])


async def test_seven_days_is_bounded(
    admin: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    sid = await new_server(sessions, "web-01")
    async with sessions() as s:
        await s.execute(
            text(
                "INSERT INTO metric_samples (server_id, ts, received_at, scope, agent_uptime_s, cpu_pct,"
                " mem_used_bytes, mem_limit_bytes, net_rx_bytes, net_tx_bytes)"
                " SELECT :sid, t, t, 'cgroup', 1, 50, 256, 1024, n * 1500, 0"
                " FROM generate_series(1, 40320) AS n,"
                " LATERAL (SELECT now() - make_interval(secs => 15 * (40320 - n) + 5)) AS g(t)"
            ),
            {"sid": sid},
        )
        await s.execute(update(Server).values(last_seen_at=datetime.now(UTC)))
        await s.commit()
    body = (await admin.get(f"/api/v1/servers/{sid}/metrics?range=7d")).json()
    assert body["step_s"] == 2100
    assert 280 <= len(body["points"]) <= 300
    assert all(p["cpu_pct"] == pytest.approx(50) for p in body["points"])
    assert all(p["mem_pct"] == pytest.approx(25) for p in body["points"])
    assert all(p["net_rx_rate"] == pytest.approx(100) for p in body["points"][1:])


async def test_invalid_range_is_422(
    admin: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    sid = await new_server(sessions, "web-01")
    assert (await admin.get(f"/api/v1/servers/{sid}/metrics?range=1y")).status_code == 422


async def test_rate_not_computed_across_a_gap(
    admin: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    sid = await new_server(sessions, "web-01")
    t0 = now() - timedelta(minutes=10)
    await insert_samples(
        sessions,
        sid,
        [
            {"ts": t0, "net_rx_bytes": 0, "net_tx_bytes": 0},
            {"ts": t0 + timedelta(seconds=46), "net_rx_bytes": 4600, "net_tx_bytes": 0},
        ],
    )
    assert [r for r in await rates(admin, sid) if r is not None] == []
    [summary] = (await admin.get("/api/v1/servers")).json()
    assert summary["latest"]["net_rx_rate"] is None


async def test_rate_uses_the_interval_of_the_earlier_sample(
    admin: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    sid = await new_server(sessions, "web-01")
    t0 = now() - timedelta(minutes=10)
    await insert_samples(
        sessions,
        sid,
        [
            {"ts": t0, "net_rx_bytes": 0, "net_tx_bytes": 0, "interval_s": 60},
            {"ts": t0 + timedelta(seconds=60), "net_rx_bytes": 6000, "net_tx_bytes": 0},
        ],
    )
    assert [r for r in await rates(admin, sid) if r is not None] == pytest.approx([100.0])
    [summary] = (await admin.get("/api/v1/servers")).json()
    assert summary["latest"]["net_rx_rate"] == pytest.approx(100.0)


async def test_rate_at_exactly_three_intervals(
    admin: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    sid = await new_server(sessions, "web-01")
    t0 = now() - timedelta(minutes=10)
    await insert_samples(
        sessions,
        sid,
        [
            {"ts": t0, "net_rx_bytes": 0, "net_tx_bytes": 0},
            {"ts": t0 + timedelta(seconds=45), "net_rx_bytes": 4500, "net_tx_bytes": 0},
        ],
    )
    assert [r for r in await rates(admin, sid) if r is not None] == pytest.approx([100.0])
    [summary] = (await admin.get("/api/v1/servers")).json()
    assert summary["latest"]["net_rx_rate"] == pytest.approx(100.0)


async def test_sample_before_the_range_decides_the_first_rate(
    admin: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    sid = await new_server(sessions, "web-01")
    edge = now() - timedelta(hours=1)
    await insert_samples(
        sessions,
        sid,
        [
            {
                "ts": edge - timedelta(seconds=30),
                "net_rx_bytes": 0,
                "net_tx_bytes": 0,
                "interval_s": 60,
            },
            {"ts": edge + timedelta(seconds=30), "net_rx_bytes": 6000, "net_tx_bytes": 0},
        ],
    )
    assert [r for r in await rates(admin, sid) if r is not None] == pytest.approx([100.0])
