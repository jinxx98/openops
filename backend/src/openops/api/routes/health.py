"""Liveness and readiness endpoints.

- /health (liveness): the process answers; it never touches the database.
- /ready (readiness): the database is reachable, so the API can serve requests.
  Container orchestration (Compose `service_healthy`) uses this one.
"""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import text

from openops.api.deps import SessionDep
from openops.api.errors import ProblemError, problem_responses

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok"]


class ReadyResponse(BaseModel):
    status: Literal["ready"]


@router.get("/health")
def get_health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get("/ready", responses=problem_responses(503))
async def get_ready(session: SessionDep) -> ReadyResponse:
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:  # any driver or network error means "not ready"
        raise ProblemError(503, "The database is not reachable.") from exc
    return ReadyResponse(status="ready")
