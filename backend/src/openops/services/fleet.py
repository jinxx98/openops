"""Read side for the dashboard: server summaries, details and aggregated metrics."""

import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from openops.models import Server
from openops.repositories.metrics import MetricsRepository
from openops.schemas.servers import (
    CheckCounts,
    CheckOut,
    DiskOut,
    DiskPoint,
    LatestSample,
    MetricPoint,
    Metrics,
    Range,
    ServerDetail,
    ServerSummary,
    Status,
)
from openops.services.rules import alert_counts

# Range → (duration, bucket step). Every range stays at or below 300 points.
RANGES: dict[str, tuple[timedelta, int]] = {
    "1h": (timedelta(hours=1), 15),
    "6h": (timedelta(hours=6), 90),
    "24h": (timedelta(hours=24), 300),
    "7d": (timedelta(days=7), 2100),
}
BUCKET_ORIGIN = datetime(2000, 1, 1, tzinfo=UTC)


class ServerNotFoundError(Exception):
    pass


def derive_status(server: Server, now: datetime) -> Status:
    """The stored status, maintained by ingest and the offline detector (M5)."""
    return cast(Status, server.status)


def _latest(row: dict[str, Any] | None) -> LatestSample | None:
    if row is None:
        return None
    return LatestSample(
        ts=row["ts"],
        cpu_pct=row["cpu_pct"],
        cpu_limit=row["cpu_limit"],
        mem_used_bytes=row["mem_used_bytes"],
        mem_limit_bytes=row["mem_limit_bytes"],
        mem_limit_source=row["mem_limit_source"],
        disk_root_pct=_float(row["disk_root_pct"]),
        net_rx_rate=_float(row["rx_rate"]),
        net_tx_rate=_float(row["tx_rate"]),
    )


def _float(value: Any) -> float | None:
    return None if value is None else float(value)


def _counts(checks: list[dict[str, Any]]) -> CheckCounts:
    passing = sum(1 for c in checks if c["ok"])
    return CheckCounts(passing=passing, failing=len(checks) - passing)


async def list_servers(db: AsyncSession, now: datetime) -> list[ServerSummary]:
    servers = list((await db.scalars(select(Server).order_by(Server.name))).all())
    ids = [s.id for s in servers]
    repo = MetricsRepository(db)
    latest = {r["server_id"]: r for r in await repo.latest(ids)} if ids else {}
    counts = await alert_counts(db, ids)
    checks: defaultdict[uuid.UUID, list[dict[str, Any]]] = defaultdict(list)
    for row in await repo.latest_checks(ids) if ids else []:
        checks[row["server_id"]].append(row)
    return [
        ServerSummary(
            id=s.id,
            name=s.name,
            hostname=s.hostname,
            os_name=s.os_name,
            status=derive_status(s, now),
            last_seen_at=s.last_seen_at,
            latest=_latest(latest.get(s.id)),
            checks=_counts(checks[s.id]),
            firing_alerts=counts.get(s.id, (0, 0))[0],
            stale_alerts=counts.get(s.id, (0, 0))[1],
        )
        for s in servers
    ]


async def get_server(db: AsyncSession, server_id: uuid.UUID, now: datetime) -> ServerDetail:
    server = await db.get(Server, server_id)
    if server is None:
        raise ServerNotFoundError(server_id)
    repo = MetricsRepository(db)
    latest_rows = await repo.latest([server_id])
    latest_row = latest_rows[0] if latest_rows else None
    checks = await repo.latest_checks([server_id])
    counts = (await alert_counts(db, [server_id])).get(server_id, (0, 0))
    return ServerDetail(
        id=server.id,
        name=server.name,
        hostname=server.hostname,
        os_name=server.os_name,
        status=derive_status(server, now),
        last_seen_at=server.last_seen_at,
        latest=_latest(latest_row),
        check_counts=_counts(checks),
        firing_alerts=counts[0],
        stale_alerts=counts[1],
        checks=[CheckOut(**{k: c[k] for k in CheckOut.model_fields}) for c in checks],
        kernel=server.kernel,
        agent_version=server.agent_version,
        scope=latest_row["scope"] if latest_row else None,
        expected_interval_s=server.expected_interval_s,
        host_uptime_s=latest_row["host_uptime_s"] if latest_row else None,
        init_uptime_s=latest_row["init_uptime_s"] if latest_row else None,
        disks=[DiskOut(**d) for d in await repo.latest_disks(server_id)],
    )


async def get_metrics(
    db: AsyncSession, server_id: uuid.UUID, range_: Range, now: datetime
) -> Metrics:
    if await db.get(Server, server_id) is None:
        raise ServerNotFoundError(server_id)
    duration, step = RANGES[range_]
    rows, disk_rows = await MetricsRepository(db).series(
        server_id, now - duration, now, step, BUCKET_ORIGIN
    )
    disks: defaultdict[str, list[DiskPoint]] = defaultdict(list)
    for row in disk_rows:
        disks[row["mount"]].append(DiskPoint(t=row["t"], used_pct=_float(row["used_pct"])))
    return Metrics(
        step_s=step,
        points=[
            MetricPoint(
                t=r["t"],
                cpu_pct=_float(r["cpu_pct"]),
                mem_pct=_float(r["mem_pct"]),
                net_rx_rate=_float(r["net_rx_rate"]),
                net_tx_rate=_float(r["net_tx_rate"]),
            )
            for r in rows
        ],
        disks=dict(disks),
    )
