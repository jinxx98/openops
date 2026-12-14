"""Alert rules (manage), alerts and events (read). Session required; changes also need
the CSRF header and an allowed Origin."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from openops.api.deps import SessionDep, require_admin
from openops.api.errors import ProblemError, problem_responses
from openops.api.origin import require_allowed_origin, require_csrf_header
from openops.schemas.alerts import AlertOut, EventsPage, EventType, RuleIn, RuleOut, RulePatch
from openops.services.rules import (
    RuleNameTakenError,
    RuleNotFoundError,
    UnknownServerError,
    create_rule,
    delete_rule,
    list_alerts,
    list_events,
    list_rules,
    update_rule,
)

router = APIRouter(
    tags=["alerts"], dependencies=[Depends(require_admin)], responses=problem_responses(401)
)
MUTATION = [Depends(require_allowed_origin), Depends(require_csrf_header)]


def _not_found() -> ProblemError:
    return ProblemError(404, "No alert rule with this id.")


def _name_taken() -> ProblemError:
    return ProblemError(409, "An alert rule with this name already exists.")


def _unknown_server() -> ProblemError:
    return ProblemError(422, "server_id: no server with this id.")


@router.get("/alert-rules")
async def rules(db: SessionDep) -> list[RuleOut]:
    return [RuleOut.model_validate(r) for r in await list_rules(db)]


@router.post(
    "/alert-rules", status_code=201, dependencies=MUTATION, responses=problem_responses(403, 409)
)
async def add_rule(body: RuleIn, db: SessionDep) -> RuleOut:
    try:
        return RuleOut.model_validate(await create_rule(db, body))
    except RuleNameTakenError as exc:
        raise _name_taken() from exc
    except UnknownServerError as exc:
        raise _unknown_server() from exc


@router.patch(
    "/alert-rules/{rule_id}", dependencies=MUTATION, responses=problem_responses(403, 404, 409)
)
async def change_rule(rule_id: uuid.UUID, body: RulePatch, db: SessionDep) -> RuleOut:
    try:
        return RuleOut.model_validate(await update_rule(db, rule_id, body))
    except ValidationError as exc:
        raise RequestValidationError(exc.errors(include_url=False)) from exc
    except RuleNotFoundError as exc:
        raise _not_found() from exc
    except RuleNameTakenError as exc:
        raise _name_taken() from exc
    except UnknownServerError as exc:
        raise _unknown_server() from exc


@router.delete(
    "/alert-rules/{rule_id}",
    status_code=204,
    dependencies=MUTATION,
    responses=problem_responses(403, 404),
)
async def remove_rule(rule_id: uuid.UUID, db: SessionDep) -> None:
    """Firing alerts of the rule are resolved ("rule removed") before it is deleted."""
    try:
        await delete_rule(db, rule_id)
    except RuleNotFoundError as exc:
        raise _not_found() from exc


@router.get("/alerts")
async def alerts(
    db: SessionDep,
    status: Literal["firing", "resolved"] | None = None,
    server_id: uuid.UUID | None = None,
    stale: bool | None = None,
) -> list[AlertOut]:
    """Newest first, at most 100. `stale=true`: only alerts of offline servers that cannot be
    verified; `stale=false`: only the others."""
    return await list_alerts(db, status, server_id, stale)


@router.get("/events")
async def events(
    db: SessionDep,
    server_id: uuid.UUID | None = None,
    type: EventType | None = None,  # noqa: A002
    before: str | None = Query(default=None, pattern=r"^\d{1,16}_\d{1,18}$"),
    order: Literal["occurred", "recorded"] = "occurred",
) -> EventsPage:
    """Newest first, 50 per page; pass `next` as `before` (with the same `order`) for older
    events. `occurred` (default) orders by when events happened; `recorded` by when the
    backend recorded them, so events from late samples appear among the newest."""
    return await list_events(db, server_id, type, before, order)
