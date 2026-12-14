import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from openops.core.security import hash_api_key
from openops.models import Server
from openops.services.servers import (
    ServerExistsError,
    ServerNotFoundError,
    register_server,
    rotate_key,
)

pytestmark = pytest.mark.anyio


async def test_register_stores_only_hash(sessions: async_sessionmaker[AsyncSession]) -> None:
    async with sessions() as session:
        server, key = await register_server(session, "web-01")
    async with sessions() as session:
        stored = (await session.execute(select(Server))).scalar_one()
    assert stored.name == "web-01"
    assert stored.api_key_hash == hash_api_key(key)
    assert key not in {str(v) for v in vars(stored).values()}
    assert stored.status == "unknown"
    assert server.id == stored.id


async def test_duplicate_name_rejected(sessions: async_sessionmaker[AsyncSession]) -> None:
    async with sessions() as session:
        await register_server(session, "web-01")
    async with sessions() as session:
        with pytest.raises(ServerExistsError):
            await register_server(session, "web-01")


async def test_rotate_key_changes_hash(sessions: async_sessionmaker[AsyncSession]) -> None:
    async with sessions() as session:
        _, old_key = await register_server(session, "web-01")
    async with sessions() as session:
        new_key = await rotate_key(session, "web-01")
    async with sessions() as session:
        stored = (await session.execute(select(Server))).scalar_one()
    assert new_key != old_key
    assert stored.api_key_hash == hash_api_key(new_key)


async def test_rotate_unknown_server(sessions: async_sessionmaker[AsyncSession]) -> None:
    async with sessions() as session:
        with pytest.raises(ServerNotFoundError):
            await rotate_key(session, "missing")
