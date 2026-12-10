"""Agent ingestion endpoint."""

from datetime import UTC, datetime

from fastapi import APIRouter, Request
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from openops.api.deps import AgentServer, SessionDep
from openops.core.config import get_settings
from openops.schemas.ingest import IngestBatch, IngestResult
from openops.services.ingest import ingest

router = APIRouter(tags=["ingest"])

BODY_SCHEMA = {
    "requestBody": {
        "required": True,
        "content": {"application/json": {"schema": IngestBatch.model_json_schema()}},
    }
}


@router.post("/ingest", response_model=IngestResult, openapi_extra=BODY_SCHEMA)
async def ingest_samples(
    request: Request, server: AgentServer, session: SessionDep
) -> IngestResult:
    """Store a batch of samples. Retried samples are reported as duplicates, not errors.

    The body is parsed only after the API key is verified, so anonymous clients learn
    nothing about the payload format. The data is stored before the response is sent,
    so success is 200, not 202.
    """
    try:
        batch = IngestBatch.model_validate_json(await request.body())
    except ValidationError as exc:
        raise RequestValidationError(exc.errors(include_url=False)) from exc
    return await ingest(session, server, batch, now=datetime.now(UTC), settings=get_settings())
