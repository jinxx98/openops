import socket
from collections.abc import AsyncIterator

import httpx2 as httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from openops.db import create_engine, get_session, session_factory
from openops.main import create_app

pytestmark = pytest.mark.anyio


def closed_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port: int = s.getsockname()[1]
    return port


async def test_ready_without_database_is_503() -> None:
    engine = create_engine(f"postgresql+asyncpg://x:y@127.0.0.1:{closed_port()}/none")
    app = create_app()

    async def unreachable() -> AsyncIterator[AsyncSession]:
        async with session_factory(engine)() as session:
            yield session

    app.dependency_overrides[get_session] = unreachable
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        ready = await http.get("/api/v1/ready")
        live = await http.get("/api/v1/health")
    await engine.dispose()
    assert ready.status_code == 503
    assert ready.headers["content-type"].startswith("application/problem+json")
    assert ready.json()["detail"] == "The database is not reachable."
    assert live.status_code == 200
