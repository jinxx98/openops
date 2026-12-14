"""Alert evaluation through the real ingest endpoint (spec §5.4 and the owner's M5 rules)."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2 as httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from openops.models import Alert, AlertRule, Event, Server
from openops.services.servers import register_server

from ..test_ingest_schema import documented_example

pytestmark = pytest.mark.anyio
T0 = datetime.now(UTC).replace(microsecond=0) - timedelta(hours=1)


def mk(
    i: int,
    cpu: float = 10.0,
    disks: tuple[tuple[str, int], ...] = (("/", 10),),
    checks: dict[str, bool] | None = None,
    rx: int = 0,
    mem_pct: float = 10.0,
    secs: int | None = None,
    interval: int | None = 15,
) -> dict[str, Any]:
    """Sample number i, 15 s apart from T0 (or `secs` after T0), with the given values."""
    data = documented_example()
    if interval is None:
        del data["interval_s"]  # an agent older than the interval field
    else:
        data["interval_s"] = interval
    data.update(
        ts=(T0 + timedelta(seconds=15 * i if secs is None else secs)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        cpu_pct=cpu,
        mem_used_bytes=int(mem_pct * 10),
        mem_limit_bytes=1000,
        net_rx_bytes=rx,
        net_tx_bytes=0,
        disks=[{"mount": m, "used_bytes": pct, "total_bytes": 100} for m, pct in disks],
        checks=[
            {
                "name": n,
                "kind": "http",
                "ok": ok,
                "latency_ms": 1.0,
                "detail": "ok" if ok else "status 503",
            }
            for n, ok in (checks or {}).items()
        ],
    )
    return data


async def send(client: httpx.AsyncClient, key: str, *samples: dict[str, Any]) -> None:
    response = await client.post(
        "/api/v1/ingest",
        json={"samples": list(samples)},
        headers={"Authorization": f"Bearer {key}"},
    )
    assert response.status_code == 200, response.text


async def alerts(sessions: async_sessionmaker[AsyncSession]) -> list[Alert]:
    async with sessions() as s:
        return list(
            (await s.scalars(select(Alert).order_by(Alert.started_at, Alert.subject))).all()
        )


async def events(sessions: async_sessionmaker[AsyncSession]) -> list[Event]:
    async with sessions() as s:
        return list((await s.scalars(select(Event).order_by(Event.ts, Event.id))).all())


async def add_rule(sessions: async_sessionmaker[AsyncSession], **fields: Any) -> uuid.UUID:
    rule = AlertRule(
        name=fields.pop("name", f"rule-{uuid.uuid4().hex[:6]}"),
        **{"operator": ">", "for_samples": 1, "severity": "warning", "enabled": True, **fields},
    )
    async with sessions() as s:
        s.add(rule)
        await s.commit()
    return rule.id


async def server_id(sessions: async_sessionmaker[AsyncSession], name: str = "api-01") -> uuid.UUID:
    async with sessions() as s:
        return (await s.scalars(select(Server.id).where(Server.name == name))).one()


def at(i: int) -> datetime:
    return T0 + timedelta(seconds=15 * i)


async def test_fires_only_after_for_samples(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0, cpu=95), mk(1, cpu=95))
    assert await alerts(sessions) == []
    await send(client, key, mk(2, cpu=95))
    [alert] = await alerts(sessions)
    assert (alert.kind, alert.status, alert.started_at, alert.last_value) == (
        "threshold",
        "firing",
        at(2),
        95,
    )
    # Alerts are dated at measurement (an hour ago here), first contact at reception (now).
    assert [e.type for e in await events(sessions)] == ["alert_fired", "server_online"]


async def test_hysteresis_prevents_flapping(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, *(mk(i, cpu=95) for i in range(3)))
    await send(client, key, *(mk(3 + i, cpu=89 if i % 2 else 91) for i in range(6)))
    [alert] = await alerts(sessions)
    assert alert.status == "firing"
    await send(client, key, mk(9, cpu=70))
    [alert] = await alerts(sessions)
    assert (alert.status, alert.resolved_at, alert.resolved_reason) == (
        "resolved",
        at(9),
        "recovered",
    )
    assert [e.type for e in await events(sessions)] == [
        "alert_fired",
        "alert_resolved",
        "server_online",
    ]


async def test_batch_samples_evaluated_only_on_their_past(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, *(mk(i, cpu=95 if i < 3 else 70) for i in range(6)))
    [alert] = await alerts(sessions)
    assert (alert.started_at, alert.resolved_at) == (at(2), at(3))


async def test_late_old_sample_does_not_change_alerts(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(10), mk(11))
    await send(client, key, mk(5, disks=(("/", 95),)))  # older than anything evaluated
    assert await alerts(sessions) == []


async def test_last_sample_at_never_moves_back(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(10))
    await send(client, key, mk(3))
    async with sessions() as s:
        server = await s.get(Server, await server_id(sessions))
    assert server is not None and server.last_sample_at == at(10)


async def test_server_rule_overrides_global_rule(
    app: FastAPI, client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    sid = await server_id(sessions)
    await add_rule(sessions, metric="cpu_pct", threshold=99, clear_threshold=90, server_id=sid)
    async with sessions() as s:
        _, other_key = await register_server(s, "web-01")
    await send(client, key, *(mk(i, cpu=95) for i in range(3)))
    await send(client, other_key, *(mk(i, cpu=95) for i in range(3)))
    [alert] = await alerts(sessions)
    assert alert.server_id == await server_id(sessions, "web-01")


async def test_disabled_server_rule_lets_global_rule_apply(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    sid = await server_id(sessions)
    await add_rule(
        sessions, metric="cpu_pct", threshold=99, clear_threshold=90, server_id=sid, enabled=False
    )
    await send(client, key, *(mk(i, cpu=95) for i in range(3)))
    [alert] = await alerts(sessions)
    async with sessions() as s:
        rule = await s.get(AlertRule, alert.rule_id)
    assert rule is not None and rule.name == "High CPU"


async def test_disk_alerts_per_mount(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0, disks=(("/", 95), ("/data", 96), ("/srv", 20))))
    assert [(a.subject, a.last_value) for a in await alerts(sessions)] == [("/", 95), ("/data", 96)]


async def test_low_side_rule(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await add_rule(sessions, metric="mem_pct", operator="<", threshold=5, clear_threshold=10)
    await send(client, key, mk(0, mem_pct=2))
    [alert] = await alerts(sessions)
    assert alert.last_value == pytest.approx(2)


async def test_network_rate_rule(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await add_rule(sessions, metric="net_rx_rate", threshold=1000, clear_threshold=500)
    await send(client, key, mk(0, rx=0))
    assert await alerts(sessions) == []  # no rate without a previous sample
    await send(client, key, mk(1, rx=30_000))
    [alert] = await alerts(sessions)
    assert alert.last_value == pytest.approx(2000)
    await send(client, key, mk(2, rx=500))  # counter reset: no rate, no change
    assert (await alerts(sessions))[0].status == "firing"


async def test_service_down_after_two_failures_and_recovery(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0, checks={"web": False}))
    assert await alerts(sessions) == []
    await send(client, key, mk(1, checks={"web": False}))
    [alert] = await alerts(sessions)
    assert (alert.kind, alert.subject, alert.severity, alert.started_at) == (
        "service",
        "web",
        "warning",
        at(1),
    )
    await send(client, key, mk(2, checks={"web": True}))
    [alert] = await alerts(sessions)
    assert (alert.status, alert.resolved_reason) == ("resolved", "recovered")


async def test_missing_check_neither_passes_nor_fails(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0, checks={"web": False}), mk(1), mk(2, checks={"web": False}))
    [alert] = await alerts(sessions)
    assert alert.started_at == at(2)  # the absence did not reset the failure streak
    await send(client, key, mk(3, checks={"db": True}), mk(4, checks={"db": True}))
    assert (await alerts(sessions))[0].status == "firing"  # nor count as a pass


async def test_check_removed_from_config_resolves_with_distinct_reason(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0, checks={"web": False}), mk(1, checks={"web": False}))
    await send(client, key, *(mk(2 + i) for i in range(3)))
    assert (await alerts(sessions))[0].status == "firing"
    await send(client, key, mk(5))
    [alert] = await alerts(sessions)
    assert (alert.status, alert.resolved_at) == ("resolved", at(5))
    assert alert.resolved_reason == "check no longer reported by the agent"
    assert [e.type for e in await events(sessions)] == [
        "alert_fired",
        "check_missing",
        "server_online",
    ]


async def test_reappearing_check_interrupts_absence_count(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0, checks={"web": False}), mk(1, checks={"web": False}))
    await send(client, key, mk(2), mk(3), mk(4), mk(5, checks={"web": False}), mk(6), mk(7), mk(8))
    [alert] = await alerts(sessions)
    assert alert.status == "firing"


async def test_concurrent_ingest_opens_one_alert(
    app: FastAPI, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    async def batch(start: int) -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
            await send(http, key, *(mk(start + i, cpu=95) for i in range(3)))

    await asyncio.gather(batch(0), batch(3))
    assert len([a for a in await alerts(sessions) if a.status == "firing"]) == 1


async def test_replayed_backlog_produces_historical_alert(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    backlog = [mk(i, cpu=95 if 2 <= i <= 6 else 20) for i in range(10)]
    await send(client, key, *backlog)
    [alert] = await alerts(sessions)
    assert (alert.status, alert.started_at, alert.resolved_at) == ("resolved", at(4), at(7))
    assert [e.ts for e in await events(sessions) if e.type != "server_online"] == [at(4), at(7)]


async def test_disabled_rule_never_fires(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    async with sessions() as s:
        await s.execute(
            update(AlertRule).where(AlertRule.metric == "cpu_pct").values(enabled=False)
        )
        await s.commit()
    await send(client, key, *(mk(i, cpu=95) for i in range(3)))
    assert await alerts(sessions) == []


async def test_alert_resolves_when_its_rule_no_longer_applies(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, *(mk(i, cpu=95) for i in range(3)))
    async with sessions() as s:
        await s.execute(
            update(AlertRule).where(AlertRule.metric == "cpu_pct").values(enabled=False)
        )
        await s.commit()
    await send(client, key, mk(3, cpu=95))
    [alert] = await alerts(sessions)
    assert (alert.status, alert.resolved_reason) == ("resolved", "rule no longer applies")


async def test_alert_resolves_when_its_mount_disappears(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0, disks=(("/", 10), ("/mnt/usb", 95))))
    await send(client, key, *(mk(1 + i) for i in range(3)))  # /mnt/usb no longer reported
    assert (await alerts(sessions))[0].status == "firing"
    await send(client, key, mk(4))
    [alert] = await alerts(sessions)
    assert (alert.status, alert.resolved_reason) == (
        "resolved",
        "mount no longer reported by the agent",
    )


async def test_server_mount_rule_overrides_global_all_mounts_rule(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    sid = await server_id(sessions)
    await add_rule(
        sessions, metric="disk_pct", threshold=99, clear_threshold=95, server_id=sid, mount="/data"
    )
    await send(client, key, mk(0, disks=(("/", 95), ("/data", 96))))
    # "/" is covered only by the global rule; "/data" only by the server rule (not breached).
    assert [(a.subject,) for a in await alerts(sessions)] == [("/",)]


async def test_server_all_mounts_rule_overrides_global_mount_rule(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    sid = await server_id(sessions)
    await add_rule(
        sessions,
        metric="disk_pct",
        threshold=80,
        clear_threshold=70,
        mount="/data",
        name="global data",
    )
    await add_rule(sessions, metric="disk_pct", threshold=99, clear_threshold=95, server_id=sid)
    await send(client, key, mk(0, disks=(("/", 95), ("/data", 96))))
    assert await alerts(sessions) == []


async def test_first_contact_writes_an_event(
    client: httpx.AsyncClient, key: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await send(client, key, mk(0))
    assert [e.type for e in await events(sessions)] == ["server_online"]
