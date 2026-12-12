"""Offline detection (spec §5.4, ADR-0009).

A server is offline when nothing has been ingested for three of its intervals. The detector
and ingest both lock the server row; the detector skips rows already locked by an ingest and
re-checks the condition under its own lock, so it never overrides a fresh `online` status.
"""

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from openops.models import Event, Server
from openops.services.alerting import AlertBook

OFFLINE_AFTER_INTERVALS = 3
log = logging.getLogger("openops")


async def check_offline(db: AsyncSession, now: datetime) -> int:
    """Mark stale servers offline and open their offline alert. Returns how many changed."""
    limit = now - func.make_interval(
        0, 0, 0, 0, 0, 0, Server.expected_interval_s * OFFLINE_AFTER_INTERVALS
    )
    stale = (
        await db.scalars(
            select(Server)
            .where(
                Server.status != "offline",
                Server.last_seen_at.is_not(None),
                Server.last_seen_at < limit,
            )
            # Rows locked by an ingest are skipped; FOR UPDATE re-checks the WHERE clause on
            # the latest committed version of each row it does lock.
            .with_for_update(skip_locked=True)
        )
    ).all()
    for server in stale:
        silent = int((now - server.last_seen_at).total_seconds()) if server.last_seen_at else 0
        server.status = "offline"
        book = AlertBook(db, server, now)
        await book.load()
        await book.open(
            kind="offline",
            rule_id=None,
            subject=None,
            severity="critical",
            at=now,
            value=None,
            value_at=None,
            description=f"No data received for {silent} s",
            # The status change and the alert are one fact: one event, linked to the alert.
            event_type="server_offline",
            event_message=f"{server.name} stopped reporting",
        )
    await db.commit()
    return len(stale)


def record_first_contact(db: AsyncSession, server: Server, now: datetime) -> None:
    """Called by ingest: a new server's first data becomes an event, dated at reception
    like every other reachability event."""
    if server.status == "unknown":
        db.add(
            Event(
                server_id=server.id,
                ts=now,
                recorded_at=now,
                type="server_online",
                message=f"{server.name} started reporting",
            )
        )


async def mark_online(db: AsyncSession, server: Server, now: datetime) -> None:
    """Called by ingest under the row lock: back online, offline alert resolved."""
    was_offline = server.status == "offline"
    server.status = "online"
    if not was_offline:
        return
    book = AlertBook(db, server, now)
    await book.load()
    alert = book.firing.get(("offline", None, None))
    if alert is not None:
        await book.resolve(
            alert,
            at=now,
            reason="recovered",
            event_type="server_online",
            event_message=f"{server.name} is reporting again",
        )
    else:
        db.add(
            Event(
                server_id=server.id,
                ts=now,
                recorded_at=now,
                type="server_online",
                message=f"{server.name} is reporting again",
            )
        )


async def run_offline_loop(
    check: Callable[[], Awaitable[int]],
    *,
    interval_s: float,
    stop: asyncio.Event,
    timeout_s: float = 60.0,
) -> None:
    """Run `check` every `interval_s` until `stop` is set.

    Errors are logged, not fatal; a check that hangs (a stuck connection or lock) is
    cancelled after `timeout_s` so detection resumes on the next round.
    """
    while not stop.is_set():
        try:
            await asyncio.wait_for(check(), timeout=timeout_s)
        except Exception:
            log.exception("offline check failed")
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=interval_s)
