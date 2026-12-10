"""Request dependencies shared by routes."""

from typing import Annotated

from fastapi import Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from openops.api.errors import ProblemError
from openops.core.security import hash_api_key
from openops.db import get_session
from openops.models import Server
from openops.repositories.servers import ServerRepository

UNAUTHORIZED = {"WWW-Authenticate": "Bearer"}


async def authenticated_server(
    session: Annotated[AsyncSession, Depends(get_session)],
    authorization: Annotated[str | None, Header()] = None,
) -> Server:
    """Resolve the agent's server from `Authorization: Bearer <key>` or fail with 401."""
    scheme, _, key = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not key.strip():
        raise ProblemError(401, "A bearer API key is required.", headers=UNAUTHORIZED)
    server = await ServerRepository(session).get_by_key_hash(hash_api_key(key.strip()))
    # End the read-only transaction now, so no pooled connection stays "idle in
    # transaction" while the request body is uploaded.
    await session.commit()
    if server is None:
        raise ProblemError(401, "The API key is not valid.", headers=UNAUTHORIZED)
    return server


SessionDep = Annotated[AsyncSession, Depends(get_session)]
AgentServer = Annotated[Server, Depends(authenticated_server)]
