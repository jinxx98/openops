"""Retention: remove old samples, old resolved alerts and old events (ADR-0002).

Batched DELETEs, each in its own short transaction, so ingest is never blocked for long.
Samples go per server through the primary key range; their disk and check rows follow by
ON DELETE CASCADE. A firing alert is never removed, whatever its age. Events are aged by
`ts` (when they happened), not `recorded_at` (when they were received).
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import TextClause, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from openops.models import Server

log = logging.getLogger(__name__)

_SAMPLES = text(
    """
    DELETE FROM metric_samples
    WHERE server_id = :server AND ts IN (
        SELECT ts FROM metric_samples
        WHERE server_id = :server AND ts < :cutoff
        ORDER BY ts LIMIT :batch)
    """
)
_EVENTS = text(
    """
    DELETE FROM events WHERE id IN (
        SELECT id FROM events WHERE ts < :cutoff ORDER BY ts LIMIT :batch)
    """
)
_ALERTS = text(
    """
    DELETE FROM alerts WHERE id IN (
        SELECT id FROM alerts
        WHERE status = 'resolved' AND resolved_at < :cutoff
        LIMIT :batch)
    """
)


@dataclass(frozen=True)
class PruneResult:
    samples: int
    alerts: int
    events: int


async def _drain(
    sessions: async_sessionmaker[AsyncSession],
    statement: TextClause,
    *,
    batch: int,
    **params: object,
) -> int:
    """Run a batched DELETE until a batch removes fewer rows than its size."""
    total = 0
    while True:
        async with sessions() as db, db.begin():
            result = await db.execute(statement, {**params, "batch": batch})
        deleted = int(result.rowcount)  # type: ignore[attr-defined]
        total += deleted
        if deleted < batch:
            return total


async def prune(
    sessions: async_sessionmaker[AsyncSession],
    now: datetime,
    *,
    samples_days: int,
    history_days: int,
    batch: int = 5000,
) -> PruneResult:
    sample_cutoff = now - timedelta(days=samples_days)
    history_cutoff = now - timedelta(days=history_days)
    async with sessions() as db:
        servers = list(await db.scalars(select(Server.id)))
    samples = 0
    for server in servers:
        samples += await _drain(
            sessions, _SAMPLES, server=server, cutoff=sample_cutoff, batch=batch
        )
    # Events first: the alerts removed next then have fewer events to unlink.
    events = await _drain(sessions, _EVENTS, cutoff=history_cutoff, batch=batch)
    alerts = await _drain(sessions, _ALERTS, cutoff=history_cutoff, batch=batch)
    result = PruneResult(samples=samples, alerts=alerts, events=events)
    log.info(
        "retention removed %d samples, %d alerts, %d events",
        result.samples,
        result.alerts,
        result.events,
    )
    return result
