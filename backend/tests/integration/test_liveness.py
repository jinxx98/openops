import asyncio
from datetime import UTC, datetime, timedelta

import httpx2 as httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from openops.models import Alert, Event, Server
from openops.services.liveness import check_offline
from openops.services.periodic import run_periodic

from .test_alerting import T0, mk, send

pytestmark = pytest.mark.anyio


async def state(sessions: async_sessionmaker[AsyncSession]) -> tuple[str, list[Alert], list[str]]:
    async with sessions() as s:
        server = (await s.scalars(select(Server))).one()
        alerts = list((await s.scalars(select(Alert).where(Alert.kind == "offline"))).all())
        events = [e.type for e in (await s.scalars(select(Event).order_by(Event.id))).all()]
    return server.status, alerts, events


async def age(
    sessions: async_sessionmaker[AsyncSession], seconds: float, interval: int = 15
) -> None:
    async with sessions() as s:
        await s.execute(
            update(Server).values(
                last_seen_at=datetime.now(UTC) - timedelta(seconds=seconds),
                expected_interval_s=interval,
            )
        )
        await s.commit()


async def check(sessions: async_sessionmaker[AsyncSession]) -> int:
    async with sessions() as s:
        return await check_offline(s, datetime.now(UTC))


async def test_server_goes_offline_after_three_intervals(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0))
    assert (await state(sessions))[0] == "online"
    await age(sessions, 44)
    assert await check(sessions) == 0
    await age(sessions, 46)
    assert await check(sessions) == 1
    status, alerts, events = await state(sessions)
    assert status == "offline"
    assert [(a.status, a.severity) for a in alerts] == [("firing", "critical")]
    assert events == ["server_online", "server_offline"]


async def test_offline_alert_opened_once(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0))
    await age(sessions, 120)
    await check(sessions)
    await check(sessions)
    _, alerts, events = await state(sessions)
    assert len(alerts) == 1 and events == ["server_online", "server_offline"]


async def test_offline_resolves_on_next_ingest(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0))
    await age(sessions, 120)
    await check(sessions)
    before = datetime.now(UTC)
    await send(client, key, mk(1))
    status, [alert], events = await state(sessions)
    assert status == "online"
    assert (alert.status, alert.resolved_reason) == ("resolved", "recovered")
    assert alert.resolved_at is not None and alert.resolved_at >= before - timedelta(seconds=1)
    assert events == ["server_online", "server_offline", "server_online"]


async def test_interval_respected(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0))
    await age(sessions, 50, interval=60)
    assert await check(sessions) == 0
    await age(sessions, 181, interval=60)
    assert await check(sessions) == 1


async def test_offline_check_never_overrides_concurrent_ingest(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0))
    await age(sessions, 120)  # stale: the detector would mark it offline
    async with sessions() as ingest:
        # An ingest in progress: it holds the server row lock and has refreshed it.
        server = (await ingest.scalars(select(Server).with_for_update())).one()
        server.last_seen_at = datetime.now(UTC)
        server.status = "online"
        await ingest.flush()
        assert await asyncio.wait_for(check(sessions), timeout=5) == 0  # skipped, not blocked
        await ingest.commit()
    assert await check(sessions) == 0
    status, alerts, _ = await state(sessions)
    assert status == "online" and alerts == []


async def test_loop_runs_until_stopped() -> None:
    calls = 0

    async def fake_check() -> int:
        nonlocal calls
        calls += 1
        return 0

    stop = asyncio.Event()
    task = asyncio.create_task(run_periodic(fake_check, name="check", interval_s=0.01, stop=stop))
    await asyncio.sleep(0.1)
    stop.set()
    await asyncio.wait_for(task, timeout=1)
    assert calls >= 3


async def test_loop_survives_a_hung_check() -> None:
    calls = 0

    async def hung_check() -> int:
        nonlocal calls
        calls += 1
        await asyncio.Event().wait()  # never returns, like a query stuck on a lock
        return 0

    stop = asyncio.Event()
    task = asyncio.create_task(
        run_periodic(hung_check, name="check", interval_s=0.01, stop=stop, timeout_s=0.02)
    )
    await asyncio.sleep(0.2)
    stop.set()
    await asyncio.wait_for(task, timeout=1)
    assert calls >= 2


async def test_buffered_samples_resolve_at_measurement_time(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, *(mk(i, cpu=95) for i in range(3)))
    await age(sessions, 100)
    await check(sessions)
    before = datetime.now(UTC) - timedelta(seconds=1)
    await send(client, key, mk(3, cpu=70), mk(4, cpu=70))  # the agent's buffer, sent late
    async with sessions() as s:
        found = {a.kind: a for a in (await s.scalars(select(Alert))).all()}
        log = list((await s.scalars(select(Event).order_by(Event.id))).all())
    assert found["threshold"].resolved_at == T0 + timedelta(seconds=45)  # measured
    offline = found["offline"]
    assert offline.resolved_at is not None and offline.resolved_at >= before  # received
    resolved = next(e for e in log if e.type == "alert_resolved")
    assert resolved.ts == T0 + timedelta(seconds=45) and resolved.recorded_at >= before
    online = log[-1]
    assert online.type == "server_online" and online.ts >= before


async def test_buffered_sample_can_resolve_inside_the_offline_period(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    now = datetime.now(UTC).replace(microsecond=0)
    base = int((now - T0).total_seconds())  # mk(secs=base) is measured now
    await send(client, key, *(mk(0, cpu=95, secs=base - 600 + 15 * i) for i in range(3)))
    await age(sessions, 100)
    await check(sessions)
    async with sessions() as s:  # as if the server had been declared offline 5 minutes ago
        declared = now - timedelta(minutes=5)
        await s.execute(update(Alert).where(Alert.kind == "offline").values(started_at=declared))
        await s.execute(update(Event).values(ts=declared, recorded_at=declared))
        await s.commit()
    await send(client, key, mk(0, cpu=70, secs=base - 240))  # measured during the outage
    async with sessions() as s:
        found = {a.kind: a for a in (await s.scalars(select(Alert))).all()}
        order = [
            e.type
            for e in (await s.scalars(select(Event).order_by(Event.ts, Event.id))).all()
            if e.type != "alert_fired"
        ]
    offline, cpu = found["offline"], found["threshold"]
    assert offline.resolved_at is not None and cpu.resolved_at is not None
    assert offline.started_at < cpu.resolved_at < offline.resolved_at
    assert order[-3:] == ["server_offline", "alert_resolved", "server_online"]
