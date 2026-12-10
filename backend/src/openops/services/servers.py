"""Server registration and key rotation."""

from sqlalchemy.ext.asyncio import AsyncSession

from openops.core.security import generate_api_key, hash_api_key
from openops.models import Server
from openops.repositories.servers import ServerRepository


class ServerExistsError(Exception):
    pass


class ServerNotFoundError(Exception):
    pass


async def register_server(session: AsyncSession, name: str) -> tuple[Server, str]:
    """Create a server and return it with its API key. The key is not stored."""
    repo = ServerRepository(session)
    async with session.begin():
        if await repo.get_by_name(name) is not None:
            raise ServerExistsError(name)
        key = generate_api_key()
        server = Server(name=name, api_key_hash=hash_api_key(key))
        repo.add(server)
    return server, key


async def rotate_key(session: AsyncSession, name: str) -> str:
    """Replace a server's key; the old key stops working immediately."""
    repo = ServerRepository(session)
    async with session.begin():
        server = await repo.get_by_name(name)
        if server is None:
            raise ServerNotFoundError(name)
        key = generate_api_key()
        server.api_key_hash = hash_api_key(key)
    return key
