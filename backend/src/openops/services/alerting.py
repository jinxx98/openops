"""Stateless, chronological alert evaluation (spec §5.4, ADR-0009).

Runs inside the ingest transaction, after the batch is stored and while the server row is
locked. Each new sample is evaluated against stored samples with ts <= its own ts only.
Samples not newer than the frontier (the server's last_sample_at before this batch) are
stored for charts but never change alert state.

Two samples are contiguous when the second follows within three intervals of the first (the
first one's interval, or the server's when the sample has none). Sequences — `for_samples`,
service failures, absences — and network rates never span a gap.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from openops.models import Alert, AlertRule, DiskSample, Event, MetricSample, Server, ServiceCheck

SERVICE_FAILURES_TO_FIRE = 2
MISSING_SAMPLES_TO_RESOLVE = 4
EXTRA_HISTORY = 20  # samples of look-back beyond the longest rule, for checks and rates
GAP_AFTER_INTERVALS = 3  # the same allowance as offline detection

LABELS = {
    "cpu_pct": "CPU",
    "mem_pct": "Memory",
    "disk_pct": "Disk",
    "net_rx_rate": "Received traffic",
    "net_tx_rate": "Sent traffic",
}
UNITS = {
    "cpu_pct": "%",
    "mem_pct": "%",
    "disk_pct": "%",
    "net_rx_rate": " B/s",
    "net_tx_rate": " B/s",
}


@dataclass
class Point:
    """One stored sample with what the rules need."""

    ts: datetime
    cpu_pct: float | None
    mem_pct: float | None
    rx: int | None
    tx: int | None
    disks: dict[str, float] = field(default_factory=dict)
    checks: dict[str, bool] = field(default_factory=dict)
    rx_rate: float | None = None
    tx_rate: float | None = None
    interval_s: int | None = None
    gap_before: bool = False  # more than three intervals after the previous stored sample


def _rate(current: int | None, previous: int | None, seconds: float) -> float | None:
    if current is None or previous is None or seconds <= 0 or current < previous:
        return None  # no predecessor, invalid interval or counter reset
    return (current - previous) / seconds


async def _history(
    db: AsyncSession, server_id: uuid.UUID, until: datetime, limit: int, fallback_interval: int
) -> list[Point]:
    rows = (
        await db.scalars(
            select(MetricSample)
            .where(MetricSample.server_id == server_id, MetricSample.ts <= until)
            .order_by(MetricSample.ts.desc())
            .limit(limit)
        )
    ).all()
    points = [
        Point(
            ts=r.ts,
            cpu_pct=r.cpu_pct,
            mem_pct=(100.0 * r.mem_used_bytes / r.mem_limit_bytes)
            if r.mem_used_bytes is not None and r.mem_limit_bytes
            else None,
            rx=r.net_rx_bytes,
            tx=r.net_tx_bytes,
            interval_s=r.interval_s,
        )
        for r in reversed(rows)
    ]
    if not points:
        return points
    by_ts = {p.ts: p for p in points}
    window = and_(
        DiskSample.server_id == server_id, DiskSample.ts >= points[0].ts, DiskSample.ts <= until
    )
    for disk in (await db.scalars(select(DiskSample).where(window))).all():
        if disk.ts in by_ts and disk.total_bytes:
            by_ts[disk.ts].disks[disk.mount] = 100.0 * disk.used_bytes / disk.total_bytes
    check_window = and_(
        ServiceCheck.server_id == server_id,
        ServiceCheck.ts >= points[0].ts,
        ServiceCheck.ts <= until,
    )
    for check in (await db.scalars(select(ServiceCheck).where(check_window))).all():
        if check.ts in by_ts:
            by_ts[check.ts].checks[check.name] = check.ok
    for previous, point in zip(points, points[1:], strict=False):
        seconds = (point.ts - previous.ts).total_seconds()
        allowed = GAP_AFTER_INTERVALS * (previous.interval_s or fallback_interval)
        point.gap_before = seconds > allowed
        if not point.gap_before:  # a rate over a gap would average unknown traffic
            point.rx_rate = _rate(point.rx, previous.rx, seconds)
            point.tx_rate = _rate(point.tx, previous.tx, seconds)
    return points


def _run(past: list[Point]) -> list[Point]:
    """The most recent contiguous samples: everything after the last gap."""
    start = len(past) - 1
    while start > 0 and not past[start].gap_before:
        start -= 1
    return past[start:] if past[start].gap_before else past


def _value(point: Point, metric: str, mount: str | None) -> float | None:
    if metric == "disk_pct":
        return point.disks.get(mount or "")
    return {
        "cpu_pct": point.cpu_pct,
        "mem_pct": point.mem_pct,
        "net_rx_rate": point.rx_rate,
        "net_tx_rate": point.tx_rate,
    }[metric]


def effective_rules(rules: list[AlertRule], server_id: uuid.UUID) -> list[AlertRule]:
    """Enabled rules that may apply to the server (global or its own)."""
    return [r for r in rules if r.enabled and r.server_id in (None, server_id)]


def _covers(rule: AlertRule, mount: str | None) -> bool:
    return rule.mount is None or rule.mount == mount


def rules_for(
    rules: list[AlertRule], server_id: uuid.UUID, metric: str, mount: str | None
) -> list[AlertRule]:
    """The rules that decide one metric (and, for disks, one mount) on one server.

    Server-specific rules replace global rules: if any enabled rule of this server covers
    the metric (and mount), only those apply; otherwise the global ones do. So a server rule
    and a global rule never both fire for the same thing, whichever of them names a mount.
    A disabled server rule overrides nothing.
    """
    covering = [r for r in rules if r.metric == metric and _covers(r, mount)]
    own = [r for r in covering if r.server_id == server_id]
    return own or [r for r in covering if r.server_id is None]


def _targets(
    rules: list[AlertRule], server_id: uuid.UUID, point: Point
) -> list[tuple[AlertRule, str | None]]:
    pairs: list[tuple[AlertRule, str | None]] = []
    for metric in sorted({r.metric for r in rules}):
        if metric == "disk_pct":
            for mount in sorted(point.disks):
                pairs += [(rule, mount) for rule in rules_for(rules, server_id, metric, mount)]
        else:
            pairs += [(rule, None) for rule in rules_for(rules, server_id, metric, None)]
    return pairs


def _absent_for(past: list[Point], reported: Callable[[Point], dict[str, Any]], name: str) -> int:
    """Consecutive most recent contiguous samples in which a mount or check was not reported."""
    count = 0
    for p in reversed(_run(past)):
        if name in reported(p):
            break
        count += 1
    return count


def _disks(point: Point) -> dict[str, float]:
    return point.disks


def _checks(point: Point) -> dict[str, bool]:
    return point.checks


def _breaches(rule: AlertRule, value: float) -> bool:
    return value > rule.threshold if rule.operator == ">" else value < rule.threshold


def _cleared(rule: AlertRule, value: float) -> bool:
    return value <= rule.clear_threshold if rule.operator == ">" else value >= rule.clear_threshold


def _describe(rule: AlertRule, subject: str | None) -> str:
    where = f" on {subject}" if subject else ""
    word = "above" if rule.operator == ">" else "below"
    return (
        f"{LABELS[rule.metric]}{where} {word} {rule.threshold:g}{UNITS[rule.metric]} ({rule.name})"
    )


class AlertBook:
    """Firing alerts of one server, kept in step with the database during evaluation."""

    def __init__(self, db: AsyncSession, server: Server, recorded_at: datetime) -> None:
        """`recorded_at`: when the backend learned of what it writes (reception time)."""
        self.db = db
        self.server = server
        self.recorded_at = recorded_at
        self.firing: dict[tuple[str, uuid.UUID | None, str | None], Alert] = {}

    async def load(self) -> None:
        rows = await self.db.scalars(
            select(Alert).where(Alert.server_id == self.server.id, Alert.status == "firing")
        )
        self.firing = {(a.kind, a.rule_id, a.subject): a for a in rows.all()}

    async def open(
        self,
        *,
        kind: str,
        rule_id: uuid.UUID | None,
        subject: str | None,
        severity: str,
        at: datetime,
        value: float | None,
        value_at: datetime | None,
        description: str,
        event_type: str = "alert_fired",
        event_message: str | None = None,
    ) -> None:
        key = (kind, rule_id, subject)
        if key in self.firing:
            return
        alert_id = uuid.uuid4()
        statement = (
            insert(Alert)
            .values(
                id=alert_id,
                rule_id=rule_id,
                server_id=self.server.id,
                kind=kind,
                subject=subject,
                severity=severity,
                status="firing",
                started_at=at,
                last_value=value,
                last_value_at=value_at,
                description=description,
            )
            # The partial unique index allows one firing alert per problem: a conflict means
            # another writer already opened it, which is not an error.
            .on_conflict_do_nothing()
            .returning(Alert.id)
        )
        if (await self.db.execute(statement)).scalar_one_or_none() is None:
            await self.load()
            return
        alert = await self.db.get(Alert, alert_id)
        assert alert is not None
        self.firing[key] = alert
        self.db.add(
            Event(
                server_id=self.server.id,
                alert_id=alert_id,
                ts=at,
                recorded_at=self.recorded_at,
                type=event_type,
                message=event_message or f"{self.server.name}: {description}",
            )
        )

    async def resolve(
        self,
        alert: Alert,
        *,
        at: datetime,
        reason: str,
        event_type: str = "alert_resolved",
        event_message: str | None = None,
    ) -> None:
        alert.status = "resolved"
        alert.resolved_at = at
        alert.resolved_reason = reason
        self.firing.pop((alert.kind, alert.rule_id, alert.subject), None)
        await self.db.flush()
        self.db.add(
            Event(
                server_id=self.server.id,
                alert_id=alert.id,
                ts=at,
                recorded_at=self.recorded_at,
                type=event_type,
                message=event_message or f"{self.server.name}: {alert.description} — {reason}",
            )
        )


async def evaluate(
    db: AsyncSession,
    server: Server,
    new_timestamps: list[datetime],
    frontier: datetime | None,
    received_at: datetime,
) -> None:
    """Evaluate the batch's new samples newer than `frontier`, oldest first."""
    pending = sorted(ts for ts in new_timestamps if frontier is None or ts > frontier)
    if not pending:
        return
    rules = list(
        (
            await db.scalars(
                select(AlertRule)
                .where(
                    AlertRule.enabled,
                    or_(AlertRule.server_id.is_(None), AlertRule.server_id == server.id),
                )
                # FOR SHARE: a rule being changed or deleted waits for this ingest and vice versa.
                .with_for_update(read=True)
            )
        ).all()
    )
    applicable = effective_rules(rules, server.id)
    longest = max([r.for_samples for r in applicable], default=1)
    history = await _history(
        db,
        server.id,
        pending[-1],
        len(pending) + longest + EXTRA_HISTORY,
        server.expected_interval_s,
    )
    position = {p.ts: i for i, p in enumerate(history)}
    book = AlertBook(db, server, received_at)
    await book.load()

    for ts in pending:
        index = position[ts]
        past = history[: index + 1]  # never look at samples after this one
        point = past[-1]

        targets = _targets(applicable, server.id, point)
        current = {(rule.id, subject) for rule, subject in targets}

        for stale in [a for a in book.firing.values() if a.kind == "threshold"]:
            if (stale.rule_id, stale.subject) in current:
                continue
            mount = stale.subject
            if mount is not None and mount not in point.disks:
                # A mount missing from the sample is neither good nor bad, like a missing
                # check, until it has been absent long enough to count as removed.
                if _absent_for(past, _disks, mount) >= MISSING_SAMPLES_TO_RESOLVE:
                    await book.resolve(stale, at=ts, reason="mount no longer reported by the agent")
                continue
            await book.resolve(stale, at=ts, reason="rule no longer applies")

        for rule, subject in targets:
            values = [_value(p, rule.metric, subject) for p in _run(past)[-rule.for_samples :]]
            key = ("threshold", rule.id, subject)
            alert = book.firing.get(key)
            latest = values[-1] if values else None
            if alert is not None:
                if latest is not None:
                    alert.last_value = latest
                    alert.last_value_at = ts
                    if _cleared(rule, latest):
                        await book.resolve(alert, at=ts, reason="recovered")
            elif len(values) == rule.for_samples and all(
                v is not None and _breaches(rule, v) for v in values
            ):
                await book.open(
                    kind="threshold",
                    rule_id=rule.id,
                    subject=subject,
                    severity=rule.severity,
                    at=ts,
                    value=latest,
                    value_at=ts,
                    description=_describe(rule, subject),
                )

        await _evaluate_checks(book, past, ts)


async def _evaluate_checks(book: AlertBook, past: list[Point], ts: datetime) -> None:
    names = {name for p in past for name in p.checks} | {
        a.subject for a in book.firing.values() if a.kind == "service" and a.subject
    }
    point = past[-1]
    for name in sorted(names):
        reported = [p.checks[name] for p in _run(past) if name in p.checks]
        alert = book.firing.get(("service", None, name))
        if name in point.checks:
            if alert is not None:
                alert.last_value_at = ts
            if alert is not None and point.checks[name]:
                await book.resolve(alert, at=ts, reason="recovered")
            elif (
                alert is None
                and len(reported) >= SERVICE_FAILURES_TO_FIRE
                and not any(reported[-SERVICE_FAILURES_TO_FIRE:])
            ):
                await book.open(
                    kind="service",
                    rule_id=None,
                    subject=name,
                    severity="warning",
                    at=ts,
                    value=None,
                    value_at=ts,
                    description=f"Service check {name} failing",
                )
        elif (
            # Absent: neither a pass nor a failure. Count consecutive absences only.
            alert is not None and _absent_for(past, _checks, name) >= MISSING_SAMPLES_TO_RESOLVE
        ):
            await book.resolve(
                alert,
                at=ts,
                reason="check no longer reported by the agent",
                event_type="check_missing",
            )
