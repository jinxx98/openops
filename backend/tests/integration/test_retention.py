import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import httpx2 as httpx
import pytest
from fastapi import FastAPI
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from openops.core.config import Settings
from openops.models import Alert, Event, Server
from openops.models.sample import DiskSample, MetricSample, ServiceCheck
from openops.services.retention import PruneResult, prune

from ..conftest import ADMIN_PASSWORD
from .test_alerting import T0, mk, send

pytestmark = pytest.mark.anyio


@pytest.fixture
async def admin(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="https://test") as http:
        response = await http.post(
            "/api/v1/auth/login", json={"username": "admin", "password": ADMIN_PASSWORD}
        )
        assert response.status_code == 204
        yield http


DAY = 86_400


async def count(sessions: async_sessionmaker[AsyncSession], model: type) -> int:
    async with sessions() as s:
        return int(await s.scalar(select(func.count()).select_from(model)) or 0)


async def server(sessions: async_sessionmaker[AsyncSession]) -> Server:
    async with sessions() as s:
        return (await s.scalars(select(Server))).one()


def at(days_ago: float, now: datetime) -> datetime:
    return now - timedelta(days=days_ago)


async def test_prunes_samples_older_than_retention(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0, secs=-8 * DAY), mk(0, secs=-6 * DAY), mk(0))
    now = T0 + timedelta(days=1)  # the cutoff is exactly 7 days before `now`
    await send(client, key, mk(0, secs=-6 * DAY - 1))  # 7 days + 1 s before now: goes
    result = await prune(sessions, now, samples_days=7, history_days=90)
    assert result.samples == 2
    async with sessions() as s:
        left = sorted(await s.scalars(select(MetricSample.ts)))
    assert left == [T0 - timedelta(days=6), T0]


async def test_sample_exactly_at_the_cutoff_stays(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0, secs=-7 * DAY))
    result = await prune(sessions, T0, samples_days=7, history_days=90)
    assert result.samples == 0
    assert await count(sessions, MetricSample) == 1


async def test_pruning_cascades_disks_and_checks(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0, secs=-8 * DAY, checks={"nginx": True}), mk(0))
    assert await count(sessions, DiskSample) == 2
    await prune(sessions, T0, samples_days=7, history_days=90)
    assert await count(sessions, MetricSample) == 1
    assert await count(sessions, DiskSample) == 1
    assert await count(sessions, ServiceCheck) == 0


async def add_history(
    sessions: async_sessionmaker[AsyncSession], now: datetime
) -> tuple[Alert, Alert, Alert]:
    s_id = (await server(sessions)).id

    def offline(status: str, started: float, resolved: float | None) -> Alert:
        return Alert(
            server_id=s_id,
            kind="offline",
            severity="critical",
            status=status,
            started_at=at(started, now),
            resolved_at=None if resolved is None else at(resolved, now),
            description="No data received",
        )

    old = offline("resolved", 120, 100)
    recent = offline("resolved", 120, 80)  # started long ago, resolved within 90 days
    firing = offline("firing", 200, None)
    async with sessions() as s:
        s.add_all([old, recent, firing])
        await s.flush()
        s.add_all(
            [
                Event(
                    server_id=s_id,
                    alert_id=a.id,
                    ts=at(days, now),
                    recorded_at=at(recorded, now),
                    type="alert_fired",
                    message="m",
                )
                for a, days, recorded in [
                    (old, 120, 120),
                    (firing, 200, 200),
                    (firing, 10, 10),
                    # Happened 95 days ago, received yesterday: the cutoff uses `ts`.
                    (recent, 95, 1),
                ]
            ]
        )
        await s.commit()
    return old, recent, firing


async def test_prunes_old_resolved_alerts_and_events(
    key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    now = datetime.now(UTC)
    old, recent, firing = await add_history(sessions, now)
    result = await prune(sessions, now, samples_days=7, history_days=90)
    assert result == PruneResult(samples=0, alerts=1, events=3)
    async with sessions() as s:
        ids = set(await s.scalars(select(Alert.id)))
        events = list(await s.scalars(select(Event)))
    assert ids == {recent.id, firing.id}
    assert [(e.alert_id, e.ts) for e in events] == [(firing.id, at(10, now))]


async def test_firing_alert_is_never_pruned(
    key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    now = datetime.now(UTC)
    _, _, firing = await add_history(sessions, now)
    await prune(sessions, now, samples_days=1, history_days=1)
    async with sessions() as s:
        kept = (await s.scalars(select(Alert).where(Alert.status == "firing"))).one()
    assert kept.id == firing.id


async def test_server_with_expired_samples_still_listed(
    client: httpx.AsyncClient,
    admin: httpx.AsyncClient,
    key: str,
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    await send(client, key, mk(0, secs=-9 * DAY))
    await prune(sessions, T0, samples_days=7, history_days=90)
    assert await count(sessions, MetricSample) == 0
    client = admin
    listed = await client.get("/api/v1/servers")
    assert listed.status_code == 200, listed.text
    assert [s["name"] for s in listed.json()] == ["api-01"]
    detail = await client.get(f"/api/v1/servers/{listed.json()[0]['id']}")
    assert detail.status_code == 200, detail.text
    metrics = await client.get(f"/api/v1/servers/{listed.json()[0]['id']}/metrics?range=7d")
    assert metrics.status_code == 200, metrics.text


async def test_pruning_works_in_batches(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, *[mk(i, secs=-8 * DAY + 15 * i) for i in range(35)])
    result = await prune(sessions, T0, samples_days=7, history_days=90, batch=10)
    assert result.samples == 35
    assert await count(sessions, MetricSample) == 0


async def test_pruning_concurrent_with_ingest(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, *[mk(i, secs=-8 * DAY + 15 * i) for i in range(50)])
    now = datetime.now(UTC)
    fresh = [mk(i, secs=15 * i) for i in range(20)]
    pruned, *_ = await asyncio.gather(
        prune(sessions, now, samples_days=7, history_days=90, batch=5),
        *[send(client, key, sample) for sample in fresh],
    )
    assert isinstance(pruned, PruneResult)
    assert pruned.samples == 50
    assert await count(sessions, MetricSample) == 20


async def test_settings_reject_zero_retention() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, retention_samples_days=0)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, retention_history_days=0)
    defaults = Settings(_env_file=None)
    assert (defaults.retention_samples_days, defaults.retention_history_days) == (7, 90)
    assert defaults.retention_interval_s == 3600


async def test_lifespan_starts_and_stops_both_loops(
    client: httpx.AsyncClient,
    key: str,
    sessions: async_sessionmaker[AsyncSession],
    test_database_url: str,
) -> None:
    from sqlalchemy import update

    from openops.main import create_app

    await send(client, key, mk(0, secs=-9 * DAY))
    async with sessions() as s:
        await s.execute(update(Server).values(last_seen_at=datetime.now(UTC) - timedelta(hours=1)))
        await s.commit()
    app = create_app(
        Settings(
            _env_file=None,
            database_url=test_database_url,
            offline_check_s=0.05,
            retention_interval_s=0.05,
        )
    )
    async with app.router.lifespan_context(app):
        for _ in range(100):
            if (await server(sessions)).status == "offline" and not await count(
                sessions, MetricSample
            ):
                break
            await asyncio.sleep(0.05)
        else:
            pytest.fail("the offline and retention loops did not both run")
        started = asyncio.get_running_loop().time()
    assert asyncio.get_running_loop().time() - started < 1


async def test_lifespan_with_loops_disabled(
    client: httpx.AsyncClient,
    key: str,
    sessions: async_sessionmaker[AsyncSession],
    test_database_url: str,
) -> None:
    from openops.main import create_app

    await send(client, key, mk(0, secs=-9 * DAY))
    app = create_app(
        Settings(
            _env_file=None,
            database_url=test_database_url,
            offline_check_s=0,
            retention_interval_s=0,
        )
    )
    async with app.router.lifespan_context(app):
        await asyncio.sleep(0.1)
    assert await count(sessions, MetricSample) == 1


async def test_shutdown_does_not_wait_for_a_hung_loop(
    monkeypatch: pytest.MonkeyPatch, test_database_url: str
) -> None:
    """A retention run stuck on a lock must not hold the process past its stop grace."""
    import openops.main
    from openops.main import create_app

    started = asyncio.Event()

    async def hung_prune(*_: object, **__: object) -> PruneResult:
        started.set()
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    monkeypatch.setattr(openops.main, "prune", hung_prune)
    monkeypatch.setattr(openops.main, "SHUTDOWN_GRACE_S", 0.1)
    app = create_app(
        Settings(
            _env_file=None,
            database_url=test_database_url,
            offline_check_s=0,
            retention_interval_s=3600,
        )
    )
    loop = asyncio.get_running_loop()
    async with app.router.lifespan_context(app):
        await asyncio.wait_for(started.wait(), timeout=1)
        stopping = loop.time()
    assert loop.time() - stopping < 1
