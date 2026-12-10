import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from openops.models import DiskSample, MetricSample
from openops.schemas.ingest import SampleIn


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
                **s.model_dump(exclude={"ts", "disks", "system", "errors"}),
            }
            for s in samples
        ]
        statement = (
            insert(MetricSample)
            .values(rows)
            .on_conflict_do_nothing(index_elements=["server_id", "ts"])
            .returning(MetricSample.ts)
        )
        return set((await self._session.scalars(statement)).all())

    async def insert_disks(
        self, server_id: uuid.UUID, samples: Sequence[SampleIn], inserted: set[datetime]
    ) -> None:
        rows = [
            {"server_id": server_id, "ts": s.ts, **disk.model_dump()}
            for s in samples
            if s.ts in inserted
            for disk in s.disks
        ]
        if rows:
            await self._session.execute(insert(DiskSample).values(rows))

    async def insert_batch(
        self, server_id: uuid.UUID, samples: Sequence[SampleIn], received_at: datetime
    ) -> int:
        """Insert new samples and their disks; return how many samples were new."""
        inserted = await self.insert_samples(server_id, samples, received_at)
        await self.insert_disks(server_id, samples, inserted)
        return len(inserted)
