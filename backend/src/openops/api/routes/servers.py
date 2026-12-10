"""Dashboard read endpoints. Session cookie only; agent keys are not accepted."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends

from openops.api.deps import SessionDep, require_admin
from openops.api.errors import ProblemError, problem_responses
from openops.schemas.servers import Metrics, Range, ServerDetail, ServerSummary
from openops.services.fleet import ServerNotFoundError, get_metrics, get_server, list_servers

router = APIRouter(
    prefix="/servers",
    tags=["servers"],
    dependencies=[Depends(require_admin)],
    responses=problem_responses(401),
)


def _not_found() -> ProblemError:
    return ProblemError(404, "No server with this id.")


@router.get("")
async def servers(db: SessionDep) -> list[ServerSummary]:
    return await list_servers(db, datetime.now(UTC))


@router.get("/{server_id}", responses=problem_responses(404))
async def server(server_id: uuid.UUID, db: SessionDep) -> ServerDetail:
    try:
        return await get_server(db, server_id, datetime.now(UTC))
    except ServerNotFoundError as exc:
        raise _not_found() from exc


@router.get("/{server_id}/metrics", responses=problem_responses(404))
async def metrics(server_id: uuid.UUID, db: SessionDep, range: Range = "1h") -> Metrics:  # noqa: A002
    """At most 300 points per series; network rates are bytes per second."""
    try:
        return await get_metrics(db, server_id, range, datetime.now(UTC))
    except ServerNotFoundError as exc:
        raise _not_found() from exc
