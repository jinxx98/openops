import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from openops.models import AlertRule

pytestmark = pytest.mark.anyio


async def server(engine: AsyncEngine) -> uuid.UUID:
    sid = uuid.uuid4()
    async with engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO servers (id, name, api_key_hash) VALUES (:id, :n, :h)"),
            {"id": sid, "n": f"s-{sid.hex[:6]}", "h": sid.hex + sid.hex},
        )
    return sid


async def firing(
    engine: AsyncEngine, sid: uuid.UUID, kind: str = "offline", subject: str | None = None
) -> None:
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO alerts (id, server_id, kind, subject, severity, status, started_at,"
                " last_value_at, description)"
                " VALUES (:id, :sid, :kind, :subject, 'critical', 'firing', :ts, :ts, 'x')"
            ),
            {
                "id": uuid.uuid4(),
                "sid": sid,
                "kind": kind,
                "subject": subject,
                "ts": datetime.now(UTC),
            },
        )


async def test_partial_index_blocks_second_firing_offline_alert(engine: AsyncEngine) -> None:
    sid = await server(engine)
    await firing(engine, sid)  # rule_id and subject are both NULL
    with pytest.raises(IntegrityError):
        await firing(engine, sid)


async def test_different_subjects_may_fire_together(engine: AsyncEngine) -> None:
    sid = await server(engine)
    await firing(engine, sid, kind="service", subject="web")
    await firing(engine, sid, kind="service", subject="db")


async def test_resolved_alerts_may_repeat(engine: AsyncEngine) -> None:
    sid = await server(engine)
    await firing(engine, sid)
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE alerts SET status = 'resolved', resolved_at = now()"))
    await firing(engine, sid)


async def test_default_rules_are_seeded(sessions: async_sessionmaker[AsyncSession]) -> None:
    async with sessions() as s:
        rules = {r.metric: r for r in (await s.scalars(select(AlertRule))).all()}
    assert set(rules) == {"cpu_pct", "mem_pct", "disk_pct"}
    cpu = rules["cpu_pct"]
    assert (cpu.operator, cpu.threshold, cpu.clear_threshold, cpu.for_samples) == (">", 90, 80, 3)
    assert rules["disk_pct"].severity == "critical" and rules["disk_pct"].server_id is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"operator": "'>'", "threshold": "90", "clear_threshold": "95"},  # clear on the wrong side
        {"operator": "'<'", "threshold": "10", "clear_threshold": "5"},
        {"metric": "'cpu_pct'", "mount": "'/'"},  # a mount only makes sense for disk rules
        {"for_samples": "0"},
        {"threshold": "'NaN'::float8"},
        {"metric": "'load'"},
        {"severity": "'info'"},
    ],
)
async def test_rule_checks(engine: AsyncEngine, overrides: dict[str, str]) -> None:
    row = {
        "name": "'r'",
        "metric": "'cpu_pct'",
        "operator": "'>'",
        "threshold": "50",
        "clear_threshold": "40",
        "for_samples": "1",
        "severity": "'warning'",
        **overrides,
    }
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    f"INSERT INTO alert_rules (id, {', '.join(row)})"
                    f" VALUES (gen_random_uuid(), {', '.join(row.values())})"
                )
            )
