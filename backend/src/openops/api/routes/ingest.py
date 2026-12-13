"""Agent ingestion endpoint."""

from datetime import UTC, datetime

from fastapi import APIRouter, Request
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from openops.api.deps import AgentServer, SessionDep
from openops.api.errors import ProblemError, problem_responses
from openops.api.origin import SettingsDep
from openops.schemas.ingest import IngestBatch, IngestResult
from openops.services.ingest import ingest

router = APIRouter(tags=["ingest"])

# The body is parsed by hand (after authentication), so declare it for OpenAPI here.
# Nested models are registered under components/schemas by openops.main.
BODY_SCHEMA = {
    "requestBody": {
        "required": True,
        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/IngestBatch"}}},
    }
}


@router.post(
    "/ingest",
    response_model=IngestResult,
    openapi_extra=BODY_SCHEMA,
    responses=problem_responses(401, 413, 422, 429),
)
async def ingest_samples(
    request: Request, server: AgentServer, session: SessionDep, settings: SettingsDep
) -> IngestResult:
    """Store a batch of samples. Retried samples are reported as duplicates, not errors.

    The body is parsed only after the API key is verified, so anonymous clients learn
    nothing about the payload format. The data is stored before the response is sent,
    so success is 200, not 202. Each agent key may send a limited number of requests per
    minute; above it the answer is 429 with Retry-After, and the agent keeps its samples.
    """
    limiter = request.app.state.ingest_limiter
    # Keyed by server: each server has exactly one key, and a rotation keeps the budget.
    if limiter is not None and (wait := limiter.admit(str(server.id))) is not None:
        raise ProblemError(
            429,
            "Too many requests for this agent key. Keep the samples and retry later.",
            headers={"Retry-After": str(wait)},
        )
    try:
        batch = IngestBatch.model_validate_json(await request.body())
    except ValidationError as exc:
        raise RequestValidationError(exc.errors(include_url=False)) from exc
    return await ingest(session, server, batch, now=datetime.now(UTC), settings=settings)
