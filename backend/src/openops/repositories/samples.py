import uuid
from collections.abc import Iterator, Sequence
from datetime import datetime
from typing import Any

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from openops.models import DiskSample, MetricSample, ServiceCheck
from openops.schemas.ingest import SampleIn

# asyncpg accepts at most 32,767 bind parameters per statement.
MAX_PARAMETERS = 30_000


def chunks(rows: list[dict[str, Any]]) -> Iterator[list[dict[str, Any]]]:
    if not rows:
        return
    size = max(1, MAX_PARAMETERS // len(rows[0]))
    for start in range(0, len(rows), size):
        yield rows[start : start + size]


class SampleRepository:
    """Writes samples idempotently. Never commits: the caller owns the transaction."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def insert_samples(
        self, server_id: uuid.UUID, samples: Sequence[SampleIn], received_at: datetime
    ) -> set[datetime]:
        rows = [
            {
                "server_id": server_id,
                "ts": s.ts,
                "received_at": received_at,
                "collector_errors": s.errors,
                **s.model_dump(exclude={"ts", "disks", "system", "errors", "checks", "interval_s"}),
            }
            for s in samples
        ]
        inserted: set[datetime] = set()
        for part in chunks(rows):
            statement = (
                insert(MetricSample)
                .values(part)
                .on_conflict_do_nothing(index_elements=["server_id", "ts"])
                .returning(MetricSample.ts)
            )
            inserted.update((await self._session.scalars(statement)).all())
        return inserted

    async def insert_disks(
        self, server_id: uuid.UUID, samples: Sequence[SampleIn], inserted: set[datetime]
    ) -> None:
        rows = [
            {"server_id": server_id, "ts": s.ts, **disk.model_dump()}
            for s in samples
            if s.ts in inserted
            for disk in s.disks
        ]
        for part in chunks(rows):
            await self._session.execute(insert(DiskSample).values(part))

    async def insert_checks(
        self, server_id: uuid.UUID, samples: Sequence[SampleIn], inserted: set[datetime]
    ) -> None:
        rows = [
            {"server_id": server_id, "ts": s.ts, **check.model_dump()}
            for s in samples
            if s.ts in inserted
            for check in s.checks
        ]
        for part in chunks(rows):
            await self._session.execute(insert(ServiceCheck).values(part))

    async def insert_batch(
        self, server_id: uuid.UUID, samples: Sequence[SampleIn], received_at: datetime
    ) -> set[datetime]:
        """Insert new samples with their disks and checks; return the timestamps stored."""
        inserted = await self.insert_samples(server_id, samples, received_at)
        await self.insert_disks(server_id, samples, inserted)
        await self.insert_checks(server_id, samples, inserted)
        return inserted
