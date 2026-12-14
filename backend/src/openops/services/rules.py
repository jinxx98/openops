"""Alert rule management and the read side for alerts and events."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import ColumnElement, ScalarSelect, Select, and_, func, not_, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from openops.models import Alert, AlertRule, Event, Server
from openops.schemas.alerts import AlertOut, EventOut, EventsPage, RuleIn, RulePatch
from openops.services.alerting import AlertBook

EVENTS_PAGE = 50
ALERTS_LIMIT = 100


class RuleNotFoundError(Exception):
    pass


class RuleNameTakenError(Exception):
    pass


class UnknownServerError(Exception):
    pass


async def list_rules(db: AsyncSession) -> list[AlertRule]:
    rows = await db.scalars(
        select(AlertRule).order_by(
            AlertRule.server_id.is_not(None), AlertRule.metric, AlertRule.name
        )
    )
    return list(rows.all())


async def _check_server(db: AsyncSession, server_id: uuid.UUID | None) -> None:
    if server_id is not None and await db.get(Server, server_id) is None:
        raise UnknownServerError(server_id)


UNIQUE_VIOLATION = "23505"
FOREIGN_KEY_VIOLATION = "23503"


async def _commit(db: AsyncSession, data: RuleIn) -> None:
    """Commit, turning constraint errors into the errors the API maps to 409 and 422."""
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        code = getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)
        if code == UNIQUE_VIOLATION:
            raise RuleNameTakenError(data.name) from exc
        if code == FOREIGN_KEY_VIOLATION:  # the server was deleted meanwhile
            raise UnknownServerError(data.server_id) from exc
        raise


async def _resolve_rule_alerts(db: AsyncSession, rule_id: uuid.UUID, reason: str) -> None:
    now = datetime.now(UTC)
    firing = (
        await db.scalars(select(Alert).where(Alert.rule_id == rule_id, Alert.status == "firing"))
    ).all()
    for alert in firing:
        server = await db.get(Server, alert.server_id)
        assert server is not None
        await AlertBook(db, server, now).resolve(alert, at=now, reason=reason)


async def _locked_rule(db: AsyncSession, rule_id: uuid.UUID) -> AlertRule:
    # FOR UPDATE waits for ingests evaluating this rule (they hold it FOR SHARE).
    rule = await db.scalar(select(AlertRule).where(AlertRule.id == rule_id).with_for_update())
    if rule is None:
        raise RuleNotFoundError(rule_id)
    return rule


async def create_rule(db: AsyncSession, data: RuleIn) -> AlertRule:
    await _check_server(db, data.server_id)
    rule = AlertRule(**data.model_dump())
    db.add(rule)
    await _commit(db, data)
    await db.refresh(rule)
    return rule


async def update_rule(db: AsyncSession, rule_id: uuid.UUID, patch: RulePatch) -> AlertRule:
    rule = await _locked_rule(db, rule_id)
    current = RuleIn.model_validate(rule, from_attributes=True).model_dump()
    # The merged rule is validated as a whole (a new threshold may conflict with the old clear).
    merged = RuleIn.model_validate({**current, **patch.model_dump(exclude_unset=True)})
    await _check_server(db, merged.server_id)
    changed = {k for k, v in merged.model_dump().items() if current[k] != v}
    if changed - {"name"}:
        # Alerts opened under the old definition no longer describe the rule: close them and
        # let the next samples re-open them under the new one if it still applies.
        reason = "rule disabled" if not merged.enabled and current["enabled"] else "rule changed"
        await _resolve_rule_alerts(db, rule.id, reason)
    for name, value in merged.model_dump().items():
        setattr(rule, name, value)
    await _commit(db, merged)
    await db.refresh(rule)
    return rule


async def delete_rule(db: AsyncSession, rule_id: uuid.UUID) -> None:
    """Resolve the rule's firing alerts (with an event) before deleting it."""
    rule = await _locked_rule(db, rule_id)
    await _resolve_rule_alerts(db, rule.id, "rule removed")
    await db.delete(rule)
    await db.commit()


def _stale() -> ColumnElement[bool]:
    """A firing alert other than the offline one, on a server that is offline."""
    return and_(Alert.status == "firing", Alert.kind != "offline", Server.status == "offline")


def _stale_since() -> ScalarSelect[datetime]:
    offline = aliased(Alert)
    return (
        select(offline.started_at)
        .where(
            offline.server_id == Alert.server_id,
            offline.kind == "offline",
            offline.status == "firing",
        )
        .scalar_subquery()
    )


def _alerts_query() -> Select[Alert, str, str, str, bool, datetime]:  # rule NULL if built-in
    return (
        select(Alert, Server.name, AlertRule.name, AlertRule.metric, _stale(), _stale_since())
        .join(Server, Server.id == Alert.server_id)
        .outerjoin(AlertRule, AlertRule.id == Alert.rule_id)
    )


async def list_alerts(
    db: AsyncSession,
    status: str | None,
    server_id: uuid.UUID | None,
    stale: bool | None = None,
) -> list[AlertOut]:
    query = _alerts_query()
    if status:
        query = query.where(Alert.status == status)
    if server_id:
        query = query.where(Alert.server_id == server_id)
    if stale is not None:
        query = query.where(_stale() if stale else not_(_stale()))
    newest = Alert.resolved_at.desc() if status == "resolved" else Alert.started_at.desc()
    rows = (await db.execute(query.order_by(newest, Alert.id).limit(ALERTS_LIMIT))).all()
    return [
        AlertOut(
            **{k: getattr(alert, k) for k in AlertOut.model_fields if hasattr(alert, k)},
            server_name=server_name,
            rule_name=rule_name,
            metric=metric,
            stale=is_stale,
            stale_since=since if is_stale else None,
        )
        for alert, server_name, rule_name, metric, is_stale, since in rows
    ]


EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
MICROSECOND = timedelta(microseconds=1)


def _cursor(at: datetime, event_id: int) -> str:
    """URL-safe keyset cursor: microseconds since the epoch and the event id."""
    return f"{(at - EPOCH) // MICROSECOND}_{event_id}"


def _parse_cursor(value: str) -> tuple[datetime, int]:
    micros, _, event_id = value.partition("_")
    return EPOCH + int(micros) * MICROSECOND, int(event_id)


LATE_AFTER_INTERVALS = 3  # the same allowance as the gap rule (ADR-0009)


async def list_events(
    db: AsyncSession,
    server_id: uuid.UUID | None,
    type_: str | None,
    before: str | None,
    order: str = "occurred",
) -> EventsPage:
    """Events newest first, by when they happened (`occurred`, the history) or by when the
    backend recorded them (`recorded`: what is new, late events included)."""
    key = Event.recorded_at if order == "recorded" else Event.ts
    allowance = func.make_interval(
        0, 0, 0, 0, 0, 0, LATE_AFTER_INTERVALS * func.coalesce(Server.expected_interval_s, 15)
    )
    late = (Event.recorded_at - Event.ts) > allowance
    query = select(Event, Server.name, late).outerjoin(Server, Server.id == Event.server_id)
    if server_id:
        query = query.where(Event.server_id == server_id)
    if type_:
        query = query.where(Event.type == type_)
    if before:
        at, event_id = _parse_cursor(before)
        # Keyset pagination: pages never repeat or skip what existed when the first page was
        # read. By occurrence, events recorded later with an older ts (late samples) land
        # behind the cursor; by recording, new events always come first.
        query = query.where(tuple_(key, Event.id) < tuple_(at, event_id))
    rows = (
        await db.execute(query.order_by(key.desc(), Event.id.desc()).limit(EVENTS_PAGE + 1))
    ).all()
    page = rows[:EVENTS_PAGE]
    items = [
        EventOut(
            id=e.id,
            ts=e.ts,
            type=e.type,
            message=e.message,
            recorded_at=e.recorded_at,
            late=bool(is_late),
            server_id=e.server_id,
            server_name=name,
            alert_id=e.alert_id,
        )
        for e, name, is_late in page
    ]
    if len(rows) <= EVENTS_PAGE or not page:
        return EventsPage(items=items, next=None)
    last = page[-1][0]
    return EventsPage(
        items=items, next=_cursor(last.recorded_at if order == "recorded" else last.ts, last.id)
    )


async def alert_counts(
    db: AsyncSession, server_ids: list[uuid.UUID]
) -> dict[uuid.UUID, tuple[int, int]]:
    """Open alerts per server: (all firing, of which stale)."""
    if not server_ids:
        return {}
    rows = await db.execute(
        select(Alert.server_id, func.count(), func.count().filter(_stale()))
        .join(Server, Server.id == Alert.server_id)
        .where(Alert.status == "firing", Alert.server_id.in_(server_ids))
        .group_by(Alert.server_id)
    )
    return {sid: (firing, stale) for sid, firing, stale in rows.all()}
