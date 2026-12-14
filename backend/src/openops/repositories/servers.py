from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from openops.models import Server


class ServerRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, server: Server) -> None:
        self._session.add(server)

    async def get_by_key_hash(self, key_hash: str) -> Server | None:
        result = await self._session.execute(select(Server).where(Server.api_key_hash == key_hash))
        return result.scalar_one_or_none()

    async def get_by_name(self, name: str) -> Server | None:
        result = await self._session.execute(select(Server).where(Server.name == name))
        return result.scalar_one_or_none()
