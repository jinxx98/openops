"""Request dependencies shared by routes."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Cookie, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from openops.api.errors import ProblemError
from openops.api.origin import SettingsDep
from openops.core.security import hash_api_key
from openops.db import get_session
from openops.models import Server, Session
from openops.repositories.servers import ServerRepository
from openops.services.auth import resolve_session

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


async def require_admin(
    session: SessionDep,
    settings: SettingsDep,
    openops_session: Annotated[str | None, Cookie()] = None,
) -> Session:
    """Dashboard requests authenticate only with the session cookie (never an agent key)."""
    row = None
    if openops_session:
        row = await resolve_session(session, settings, openops_session, datetime.now(UTC))
    if row is None:
        raise ProblemError(401, "Sign in to continue.")
    return row


AdminSession = Annotated[Session, Depends(require_admin)]
