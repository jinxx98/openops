"""Data gaps, per-sample intervals, measurement vs reception time (owner decisions 2026-12-12).

Two samples A, B are contiguous when B.ts - A.ts <= 3 x interval(A); otherwise there is a gap.
Sequences (for_samples, service failures, absences) and network rates never span a gap.
"""

from datetime import UTC, datetime, timedelta

import httpx2 as httpx
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from openops.models import Alert, MetricSample

from .test_alerting import T0, add_rule, alerts, at, events, mk, send, server_id

pytestmark = pytest.mark.anyio


def sec(n: int) -> datetime:
    return T0 + timedelta(seconds=n)


async def test_interval_is_stored_per_sample(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0, interval=60), mk(1, interval=None))
    async with sessions() as s:
        stored = (await s.execute(select(MetricSample.ts, MetricSample.interval_s))).all()
    assert sorted(stored) == [(at(0), 60), (at(1), None)]


async def test_three_intervals_apart_are_contiguous(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, *(mk(0, cpu=95, secs=s) for s in (0, 45, 90)))
    [alert] = await alerts(sessions)
    assert alert.started_at == sec(90)


async def test_more_than_three_intervals_is_a_gap(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, *(mk(0, cpu=95, secs=s) for s in (0, 15, 61, 76)))
    assert await alerts(sessions) == []  # 61 - 15 = 46 s > 45 s: the run restarts at 61
    await send(client, key, mk(0, cpu=95, secs=91))
    [alert] = await alerts(sessions)
    assert alert.started_at == sec(91)


async def test_interval_increase_uses_the_earlier_interval(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    samples = [mk(0, cpu=95, secs=0, interval=15), mk(0, cpu=95, secs=15, interval=15)]
    samples += [mk(0, cpu=95, secs=s, interval=60) for s in (165, 225)]
    await send(client, key, *samples)
    assert await alerts(sessions) == []  # 150 s after a 15 s sample is a gap
    await send(client, key, mk(0, cpu=95, secs=285, interval=60))
    [alert] = await alerts(sessions)
    assert alert.started_at == sec(285)


async def test_interval_decrease_makes_no_false_gap(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    samples = [mk(0, cpu=95, secs=s, interval=60) for s in (0, 60)]
    await send(client, key, *samples, mk(0, cpu=95, secs=120, interval=15))
    [alert] = await alerts(sessions)
    assert alert.started_at == sec(120)


async def test_sample_without_interval_uses_the_server_interval(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, *(mk(0, cpu=95, secs=s, interval=None) for s in (0, 46, 61)))
    assert await alerts(sessions) == []  # server interval 15 s: 46 s is a gap


async def test_open_alert_is_not_closed_by_a_gap(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, *(mk(i, cpu=95) for i in range(3)))
    await send(client, key, mk(20, cpu=95))
    [alert] = await alerts(sessions)
    assert alert.status == "firing" and alert.last_value_at == at(20)
    await send(client, key, mk(21, cpu=70))
    [alert] = await alerts(sessions)
    assert (alert.status, alert.resolved_at) == ("resolved", at(21))


async def test_service_failures_do_not_span_a_gap(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0, checks={"web": False}), mk(5, checks={"web": False}))
    assert await alerts(sessions) == []
    await send(client, key, mk(6, checks={"web": False}))
    [alert] = await alerts(sessions)
    assert alert.started_at == at(6)


async def test_absences_do_not_span_a_gap(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0, checks={"web": False}), mk(1, checks={"web": False}))
    await send(client, key, mk(2), mk(3), mk(10), mk(11))
    assert (await alerts(sessions))[0].status == "firing"  # 2 + 2 absences, split by a gap
    await send(client, key, mk(12), mk(13))
    [alert] = await alerts(sessions)
    assert (alert.status, alert.resolved_at) == ("resolved", at(13))


async def test_mount_absences_do_not_span_a_gap(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0, disks=(("/", 10), ("/data", 95))))
    await send(client, key, mk(1), mk(2), mk(10), mk(11))
    assert (await alerts(sessions))[0].status == "firing"
    await send(client, key, mk(12), mk(13))
    [alert] = await alerts(sessions)
    assert (alert.resolved_at, alert.resolved_reason) == (
        at(13),
        "mount no longer reported by the agent",
    )


async def test_no_network_rate_across_a_gap(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await add_rule(sessions, metric="net_rx_rate", threshold=100, clear_threshold=50, name="rx")
    await send(client, key, mk(0, rx=0), mk(10, rx=150_000))  # 1000 B/s, but over a gap
    assert await alerts(sessions) == []
    await send(client, key, mk(11, rx=300_000))
    [alert] = await alerts(sessions)
    assert alert.started_at == at(11)


async def test_last_value_at_follows_the_reported_mount(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0, disks=(("/", 10), ("/data", 95))))
    await send(client, key, mk(1))  # /data not reported
    [alert] = await alerts(sessions)
    assert (alert.last_value, alert.last_value_at) == (95, at(0))
    await send(client, key, mk(2, disks=(("/", 10), ("/data", 97))))
    [alert] = await alerts(sessions)
    assert (alert.last_value, alert.last_value_at) == (97, at(2))


async def test_last_value_at_follows_the_reported_check(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0, checks={"web": False}), mk(1, checks={"web": False}))
    await send(client, key, mk(2))
    [alert] = await alerts(sessions)
    assert alert.last_value_at == at(1)
    await send(client, key, mk(3, checks={"web": False}))
    [alert] = await alerts(sessions)
    assert alert.last_value_at == at(3)


async def test_events_record_when_they_were_recorded(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    before = datetime.now(UTC) - timedelta(seconds=1)
    await send(client, key, *(mk(i, cpu=95) for i in range(3)))
    by_type = {e.type: e for e in await events(sessions)}
    fired = by_type["alert_fired"]
    assert fired.ts == at(2) and fired.recorded_at >= before  # measured an hour ago
    online = by_type["server_online"]
    assert online.ts >= before and online.recorded_at == online.ts  # reception time


@pytest.mark.parametrize(
    ("kind", "allowed"), [("threshold", False), ("service", False), ("offline", True)]
)
async def test_last_value_at_required_except_for_offline_alerts(
    client: httpx.AsyncClient,
    key: str,
    sessions: async_sessionmaker[AsyncSession],
    kind: str,
    allowed: bool,
) -> None:
    await send(client, key, mk(0))
    sid = await server_id(sessions)
    async with sessions() as s:
        s.add(
            Alert(
                server_id=sid,
                kind=kind,
                subject=None if kind == "offline" else "x",
                severity="warning",
                status="firing",
                started_at=at(0),
                description="x",
            )
        )
        if allowed:
            await s.commit()
        else:
            with pytest.raises(IntegrityError):
                await s.commit()
