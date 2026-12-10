import httpx2 as httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from openops.api.deps import AgentServer
from openops.services.servers import register_server, rotate_key

pytestmark = pytest.mark.anyio
PROBLEM = "application/problem+json"


@pytest.fixture
def whoami_app(app: FastAPI) -> FastAPI:
    @app.get("/api/v1/_whoami")
    async def whoami(server: AgentServer) -> dict[str, str]:
        return {"name": server.name}

    return app


async def call(app: FastAPI, headers: dict[str, str] | None = None) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        return await http.get("/api/v1/_whoami", headers=headers or {})


def assert_401(response: httpx.Response) -> None:
    assert response.status_code == 401
    assert response.headers["content-type"].startswith(PROBLEM)
    assert response.headers["www-authenticate"] == "Bearer"
    body = response.json()
    assert body["status"] == 401 and body["title"] == "Unauthorized"


async def test_missing_key_is_401(whoami_app: FastAPI) -> None:
    assert_401(await call(whoami_app))


async def test_wrong_scheme_is_401(whoami_app: FastAPI) -> None:
    assert_401(await call(whoami_app, {"Authorization": "Basic abc"}))


async def test_unknown_key_is_401(whoami_app: FastAPI) -> None:
    assert_401(await call(whoami_app, {"Authorization": "Bearer oo_not-a-real-key"}))


async def test_valid_key_identifies_server(
    whoami_app: FastAPI, sessions: async_sessionmaker[AsyncSession]
) -> None:
    async with sessions() as session:
        _, key = await register_server(session, "web-01")
    response = await call(whoami_app, {"Authorization": f"Bearer {key}"})
    assert response.status_code == 200
    assert response.json() == {"name": "web-01"}


async def test_rotated_key_is_rejected(
    whoami_app: FastAPI, sessions: async_sessionmaker[AsyncSession]
) -> None:
    async with sessions() as session:
        _, old_key = await register_server(session, "web-01")
    async with sessions() as session:
        await rotate_key(session, "web-01")
    assert_401(await call(whoami_app, {"Authorization": f"Bearer {old_key}"}))
