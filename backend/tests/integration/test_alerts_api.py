from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2 as httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from openops.models import Alert, Event, Server
from openops.services.servers import register_server

from ..conftest import ADMIN_PASSWORD
from .test_alerting import at, mk, send
from .test_liveness import age, check

pytestmark = pytest.mark.anyio
CSRF = {"X-OpenOps-CSRF": "1"}
RULES = "/api/v1/alert-rules"
NEW_RULE = {
    "name": "Busy CPU",
    "metric": "cpu_pct",
    "operator": ">",
    "threshold": 70,
    "clear_threshold": 60,
    "for_samples": 2,
    "severity": "warning",
}


@pytest.fixture
async def admin(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="https://test") as client:
        response = await client.post(
            "/api/v1/auth/login", json={"username": "admin", "password": ADMIN_PASSWORD}
        )
        assert response.status_code == 204
        yield client


async def test_rules_crud(admin: httpx.AsyncClient) -> None:
    listing = (await admin.get(RULES)).json()
    assert {r["name"] for r in listing} == {"High CPU", "High memory", "Disk almost full"}
    created = await admin.post(RULES, json=NEW_RULE, headers=CSRF)
    assert created.status_code == 201
    rule = created.json()
    assert rule["enabled"] is True and rule["server_id"] is None
    patched = await admin.patch(
        f"{RULES}/{rule['id']}", json={"enabled": False, "threshold": 75}, headers=CSRF
    )
    assert patched.status_code == 200
    assert (patched.json()["enabled"], patched.json()["threshold"]) == (False, 75)
    assert (await admin.delete(f"{RULES}/{rule['id']}", headers=CSRF)).status_code == 204
    assert len((await admin.get(RULES)).json()) == 3


async def test_rule_changes_need_csrf_header(admin: httpx.AsyncClient) -> None:
    assert (await admin.post(RULES, json=NEW_RULE)).status_code == 403


async def test_rules_need_session(app: FastAPI) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="https://test") as anonymous:
        assert (await anonymous.get(RULES)).status_code == 401
        assert (await anonymous.get("/api/v1/alerts")).status_code == 401
        assert (await anonymous.get("/api/v1/events")).status_code == 401


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"clear_threshold": 80}, "clear_threshold"),  # wrong side for ">"
        ({"metric": "cpu_pct", "mount": "/"}, "mount"),
        ({"for_samples": 0}, "for_samples"),
        ({"metric": "load"}, "metric"),
        ({"threshold": "NaN"}, "threshold"),
    ],
)
async def test_rule_validation(
    admin: httpx.AsyncClient, change: dict[str, Any], field: str
) -> None:
    response = await admin.post(RULES, json={**NEW_RULE, **change}, headers=CSRF)
    assert response.status_code == 422
    assert field in response.text


async def test_patch_is_validated_against_the_whole_rule(admin: httpx.AsyncClient) -> None:
    rule = (await admin.post(RULES, json=NEW_RULE, headers=CSRF)).json()
    response = await admin.patch(f"{RULES}/{rule['id']}", json={"threshold": 50}, headers=CSRF)
    assert response.status_code == 422  # clear 60 would now be above a ">" threshold of 50


async def test_duplicate_rule_name_is_409(admin: httpx.AsyncClient) -> None:
    await admin.post(RULES, json=NEW_RULE, headers=CSRF)
    assert (await admin.post(RULES, json=NEW_RULE, headers=CSRF)).status_code == 409


async def test_deleting_rule_resolves_its_alert(
    admin: httpx.AsyncClient,
    client: httpx.AsyncClient,
    key: str,
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    rule = (await admin.post(RULES, json=NEW_RULE, headers=CSRF)).json()
    await send(client, key, mk(0, cpu=75), mk(1, cpu=75))
    [firing] = (await admin.get("/api/v1/alerts?status=firing")).json()
    assert firing["rule_name"] == "Busy CPU" and firing["server_name"] == "api-01"
    await admin.delete(f"{RULES}/{rule['id']}", headers=CSRF)
    assert (await admin.get("/api/v1/alerts?status=firing")).json() == []
    [resolved] = (await admin.get("/api/v1/alerts?status=resolved")).json()
    assert resolved["resolved_reason"] == "rule removed"
    types = [e["type"] for e in (await admin.get("/api/v1/events")).json()["items"]]
    # Newest first: deletion and first contact happen now, the alert an hour ago.
    assert types == ["alert_resolved", "server_online", "alert_fired"]


async def test_alerts_filtered_by_server(
    admin: httpx.AsyncClient,
    client: httpx.AsyncClient,
    key: str,
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    await send(client, key, mk(0, disks=(("/", 95),)))
    async with sessions() as s:
        sid = (await s.scalars(select(Server.id))).one()
    assert len((await admin.get(f"/api/v1/alerts?server_id={sid}")).json()) == 1
    other = "00000000-0000-0000-0000-000000000000"
    assert (await admin.get(f"/api/v1/alerts?server_id={other}")).json() == []


async def test_server_summary_counts_firing_alerts(
    admin: httpx.AsyncClient, client: httpx.AsyncClient, key: str
) -> None:
    await send(client, key, mk(0, disks=(("/", 95), ("/data", 99))))
    [server] = (await admin.get("/api/v1/servers")).json()
    assert server["firing_alerts"] == 2
    detail = (await admin.get(f"/api/v1/servers/{server['id']}")).json()
    assert detail["firing_alerts"] == 2


async def test_alerts_of_deleted_server_disappear(
    admin: httpx.AsyncClient,
    client: httpx.AsyncClient,
    key: str,
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    await send(client, key, mk(0, disks=(("/", 95),)))
    async with sessions() as s:
        await s.execute(delete(Server))
        await s.commit()
    assert (await admin.get("/api/v1/alerts")).json() == []
    assert (await admin.get("/api/v1/events")).json()["items"] == []
    async with sessions() as s:
        assert (await s.scalars(select(Alert))).all() == []


async def test_events_pagination_is_stable(
    admin: httpx.AsyncClient, client: httpx.AsyncClient, key: str
) -> None:
    # 60 alternating disk alerts → 60 events (30 fired, 30 resolved).
    await send(client, key, *(mk(i, disks=(("/", 95 if i % 2 == 0 else 10),)) for i in range(60)))
    seen: list[tuple[str, int]] = []
    url = "/api/v1/events"
    while url:
        page = (await admin.get(url)).json()
        seen.extend((e["ts"], e["id"]) for e in page["items"])
        url = f"/api/v1/events?before={page['next']}" if page["next"] else ""
    assert len(seen) == 61 and len(set(seen)) == 61  # 60 alert events + first contact
    order = [(datetime.fromisoformat(ts), i) for ts, i in seen]
    assert order == sorted(order, reverse=True)


async def test_events_filtered_by_type(
    admin: httpx.AsyncClient, client: httpx.AsyncClient, key: str
) -> None:
    await send(client, key, mk(0, disks=(("/", 95),)), mk(1))
    items = (await admin.get("/api/v1/events?type=alert_resolved")).json()["items"]
    assert [e["type"] for e in items] == ["alert_resolved"]


async def test_patching_a_rule_resolves_its_firing_alerts(
    admin: httpx.AsyncClient, client: httpx.AsyncClient, key: str
) -> None:
    rule = (await admin.post(RULES, json=NEW_RULE, headers=CSRF)).json()
    await send(client, key, mk(0, cpu=75), mk(1, cpu=75))
    await admin.patch(f"{RULES}/{rule['id']}", json={"threshold": 72}, headers=CSRF)
    assert (await admin.get("/api/v1/alerts?status=firing")).json() == []
    [resolved] = (await admin.get("/api/v1/alerts?status=resolved")).json()
    assert resolved["resolved_reason"] == "rule changed"


async def test_rule_changes_check_origin(admin: httpx.AsyncClient) -> None:
    response = await admin.post(
        RULES, json=NEW_RULE, headers={**CSRF, "Origin": "https://evil.example"}
    )
    assert response.status_code == 403


@pytest.mark.parametrize("cursor", ["99999999999999999999_1", "1_99999999999999999999", "abc"])
async def test_bad_cursor_is_422(admin: httpx.AsyncClient, cursor: str) -> None:
    assert (await admin.get(f"/api/v1/events?before={cursor}")).status_code == 422


async def test_blank_rule_name_rejected(admin: httpx.AsyncClient) -> None:
    response = await admin.post(RULES, json={**NEW_RULE, "name": "   "}, headers=CSRF)
    assert response.status_code == 422


async def test_renaming_a_rule_keeps_its_alerts_firing(
    admin: httpx.AsyncClient, client: httpx.AsyncClient, key: str
) -> None:
    rule = (await admin.post(RULES, json=NEW_RULE, headers=CSRF)).json()
    await send(client, key, mk(0, cpu=75), mk(1, cpu=75))
    await admin.patch(f"{RULES}/{rule['id']}", json={"name": "Renamed"}, headers=CSRF)
    assert len((await admin.get("/api/v1/alerts?status=firing")).json()) == 1


def when(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)


async def test_alerts_are_stale_while_their_server_is_offline(
    admin: httpx.AsyncClient,
    client: httpx.AsyncClient,
    key: str,
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    await send(client, key, *(mk(i, cpu=95) for i in range(3)))
    await age(sessions, 100)
    await check(sessions)
    firing = {a["kind"]: a for a in (await admin.get("/api/v1/alerts?status=firing")).json()}
    cpu, offline = firing["threshold"], firing["offline"]
    assert cpu["stale"] is True and when(cpu["stale_since"]) == when(offline["started_at"])
    assert when(cpu["last_value_at"]) == at(2)
    assert (offline["stale"], offline["stale_since"], offline["last_value_at"]) == (
        False,
        None,
        None,
    )
    stale = (await admin.get("/api/v1/alerts?status=firing&stale=true")).json()
    assert [a["kind"] for a in stale] == ["threshold"]
    fresh = (await admin.get("/api/v1/alerts?status=firing&stale=false")).json()
    assert [a["kind"] for a in fresh] == ["offline"]
    [server] = (await admin.get("/api/v1/servers")).json()
    assert (server["firing_alerts"], server["stale_alerts"]) == (2, 1)


async def test_returning_online_does_not_resolve_stale_alerts(
    admin: httpx.AsyncClient,
    client: httpx.AsyncClient,
    key: str,
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    await send(client, key, *(mk(i, cpu=95) for i in range(3)))
    await age(sessions, 100)
    await check(sessions)
    await send(client, key, mk(3, cpu=95))
    [cpu] = (await admin.get("/api/v1/alerts?status=firing")).json()
    assert (cpu["kind"], cpu["stale"], cpu["stale_since"]) == ("threshold", False, None)
    [server] = (await admin.get("/api/v1/servers")).json()
    assert (server["firing_alerts"], server["stale_alerts"]) == (1, 0)


async def test_events_expose_recording_time(
    admin: httpx.AsyncClient, client: httpx.AsyncClient, key: str
) -> None:
    await send(client, key, *(mk(i, cpu=95) for i in range(3)))
    items = (await admin.get("/api/v1/events")).json()["items"]
    fired = next(e for e in items if e["type"] == "alert_fired")
    assert when(fired["ts"]) == at(2) and datetime.fromisoformat(fired["recorded_at"]) > at(2)


async def test_return_after_a_gap_keeps_an_unrecovered_alert_firing(
    admin: httpx.AsyncClient,
    client: httpx.AsyncClient,
    key: str,
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    await send(client, key, *(mk(i, cpu=95) for i in range(3)))
    await age(sessions, 100)
    await check(sessions)
    await send(client, key, mk(20, cpu=85))  # below the threshold, above clear (80)
    [cpu] = (await admin.get("/api/v1/alerts?status=firing")).json()
    assert (cpu["kind"], cpu["stale"], cpu["last_value"]) == ("threshold", False, 85)
    assert when(cpu["last_value_at"]) == at(20)


async def test_recorded_order_shows_a_late_event_on_the_first_page(
    admin: httpx.AsyncClient,
    client: httpx.AsyncClient,
    key: str,
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as s:
        _, other = await register_server(s, "web-02")
    # 60 events on web-02, measured 20 to 5 minutes ago...
    samples = (
        mk(0, disks=(("/", 95 if i % 2 == 0 else 10),), secs=2400 + 15 * i) for i in range(60)
    )
    await send(client, other, *samples)
    # ...then api-01 delivers a buffered backlog measured an hour ago.
    await send(client, key, *(mk(i, cpu=95) for i in range(3)))
    occurred = (await admin.get("/api/v1/events")).json()["items"]
    assert not any(e["type"] == "alert_fired" and e["server_name"] == "api-01" for e in occurred)
    recorded = (await admin.get("/api/v1/events?order=recorded")).json()["items"]
    late = [e for e in recorded[:3] if e["type"] == "alert_fired"]
    assert [e["server_name"] for e in late] == ["api-01"] and late[0]["late"] is True


async def test_recorded_order_pagination_is_stable(
    admin: httpx.AsyncClient, client: httpx.AsyncClient, key: str
) -> None:
    for batch in range(3):  # three receptions, so recorded_at differs between batches
        start = 20 * batch
        await send(
            client,
            key,
            *(mk(start + i, disks=(("/", 95 if i % 2 == 0 else 10),)) for i in range(20)),
        )
    seen: list[tuple[str, int]] = []
    url = "/api/v1/events?order=recorded"
    while url:
        page = (await admin.get(url)).json()
        seen.extend((e["recorded_at"], e["id"]) for e in page["items"])
        url = f"/api/v1/events?order=recorded&before={page['next']}" if page["next"] else ""
    assert len(seen) == 61 and len(set(seen)) == 61
    order = [(datetime.fromisoformat(r), i) for r, i in seen]
    assert order == sorted(order, reverse=True)


@pytest.mark.parametrize(("delay", "late"), [(0, False), (45, False), (46, True)])
async def test_late_flag_uses_three_intervals(
    admin: httpx.AsyncClient,
    sessions: async_sessionmaker[AsyncSession],
    delay: int,
    late: bool,
) -> None:
    async with sessions() as s:
        server, _ = await register_server(s, "web-03")  # interval 15 s
        when_ = datetime.now(UTC).replace(microsecond=0) - timedelta(minutes=5)
        s.add(
            Event(
                server_id=server.id,
                ts=when_,
                recorded_at=when_ + timedelta(seconds=delay),
                type="alert_fired",
                message="x",
            )
        )
        await s.commit()
    [event] = (await admin.get("/api/v1/events")).json()["items"]
    assert event["late"] is late


async def test_unknown_event_order_is_422(admin: httpx.AsyncClient) -> None:
    assert (await admin.get("/api/v1/events?order=random")).status_code == 422


async def test_alerts_carry_their_rule_metric(
    admin: httpx.AsyncClient,
    client: httpx.AsyncClient,
    key: str,
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    await send(client, key, *(mk(i, cpu=95) for i in range(3)))
    await age(sessions, 100)
    await check(sessions)
    found = {a["kind"]: a["metric"] for a in (await admin.get("/api/v1/alerts")).json()}
    assert found == {"threshold": "cpu_pct", "offline": None}


async def test_turning_a_rule_off_resolves_its_alerts_as_disabled(
    admin: httpx.AsyncClient, client: httpx.AsyncClient, key: str
) -> None:
    rule = (await admin.post(RULES, json=NEW_RULE, headers=CSRF)).json()
    await send(client, key, mk(0, cpu=75), mk(1, cpu=75))
    await admin.patch(f"{RULES}/{rule['id']}", json={"enabled": False}, headers=CSRF)
    [resolved] = (await admin.get("/api/v1/alerts?status=resolved")).json()
    assert resolved["resolved_reason"] == "rule disabled"
