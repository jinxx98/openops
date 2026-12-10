from datetime import datetime

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from openops.models import Session


class SessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._db = session

    def add(self, row: Session) -> None:
        self._db.add(row)

    async def get(self, id_hash: str) -> Session | None:
        return await self._db.get(Session, id_hash)

    async def delete(self, id_hash: str) -> None:
        await self._db.execute(delete(Session).where(Session.id_hash == id_hash))

    async def delete_expired(self, now: datetime) -> None:
        await self._db.execute(delete(Session).where(Session.expires_at <= now))
