"""Ingest a batch of samples from an authenticated agent."""

from collections import Counter
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from openops.api.errors import ProblemError
from openops.core.config import Settings
from openops.models import Server
from openops.repositories.samples import SampleRepository
from openops.schemas.ingest import IngestBatch, IngestResult
from openops.services.alerting import evaluate
from openops.services.liveness import mark_online, record_first_contact


def _iso(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%dT%H:%M:%SZ")


def validate_batch(batch: IngestBatch, now: datetime, settings: Settings) -> None:
    """Reject the whole batch before touching the database."""
    if len(batch.samples) > settings.max_batch_samples:
        raise ProblemError(
            422, f"A batch may contain at most {settings.max_batch_samples} samples."
        )
    repeated = sorted(ts for ts, n in Counter(s.ts for s in batch.samples).items() if n > 1)
    if repeated:
        listed = ", ".join(_iso(ts) for ts in repeated)
        raise ProblemError(422, f"Duplicate sample timestamps in the batch: {listed}.")
    limit = now + timedelta(seconds=settings.max_future_skew_s)
    future = sorted(s.ts for s in batch.samples if s.ts > limit)
    if future:
        listed = ", ".join(_iso(ts) for ts in future)
        raise ProblemError(
            422,
            f"Samples are more than {settings.max_future_skew_s} s in the future: {listed}. "
            "Check the agent's clock.",
        )


async def ingest(
    session: AsyncSession,
    server: Server,
    batch: IngestBatch,
    *,
    now: datetime,
    settings: Settings,
) -> IngestResult:
    validate_batch(batch, now, settings)
    try:
        # Lock the server row so concurrent batches update metadata one at a time.
        await session.refresh(server, with_for_update=True)
        # The frontier is last_sample_at as it was before this batch (read under the lock).
        frontier = server.last_sample_at
        inserted = await SampleRepository(session).insert_batch(server.id, batch.samples, now)
        accepted = len(inserted)
        record_first_contact(session, server, min(s.ts for s in batch.samples))
        await evaluate(session, server, sorted(inserted), frontier)
        server.last_seen_at = now
        await mark_online(session, server, now)
        newest = max(batch.samples, key=lambda s: s.ts)
        if server.last_sample_at is None or newest.ts > server.last_sample_at:
            server.last_sample_at = newest.ts
            server.hostname = newest.system.hostname
            server.os_name = newest.system.os_name
            server.kernel = newest.system.kernel
            server.agent_version = newest.system.agent_version
            if newest.interval_s is not None:
                server.expected_interval_s = newest.interval_s
        await session.commit()
    except BaseException:
        await session.rollback()
        raise
    return IngestResult(accepted=accepted, duplicates=len(batch.samples) - accepted)
