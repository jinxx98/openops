from collections.abc import AsyncIterator

import httpx2 as httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from openops.core.config import Settings
from openops.services.servers import register_server

from ..conftest import wired_app
from .test_alerting import mk

pytestmark = pytest.mark.anyio


async def limited_client(
    sessions: async_sessionmaker[AsyncSession], per_min: int
) -> AsyncIterator[httpx.AsyncClient]:
    app = wired_app(sessions, Settings(_env_file=None, ingest_rate_per_min=per_min))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as http:
        yield http


@pytest.fixture
async def limited(sessions: async_sessionmaker[AsyncSession]) -> AsyncIterator[httpx.AsyncClient]:
    async for http in limited_client(sessions, 3):
        yield http


async def new_key(sessions: async_sessionmaker[AsyncSession], name: str) -> str:
    async with sessions() as s:
        _, key = await register_server(s, name)
    return key


async def post(http: httpx.AsyncClient, key: str, *samples: dict[str, object]) -> httpx.Response:
    return await http.post(
        "/api/v1/ingest",
        json={"samples": list(samples)},
        headers={"Authorization": f"Bearer {key}"},
    )


async def test_ingest_over_limit_returns_429_with_retry_after(
    limited: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    key = await new_key(sessions, "web-01")
    for i in range(3):
        assert (await post(limited, key, mk(i))).status_code == 200
    response = await post(limited, key, mk(3))
    assert response.status_code == 429
    assert response.headers["content-type"].startswith("application/problem+json")
    assert 1 <= int(response.headers["retry-after"]) <= 60


async def test_limit_is_per_key(
    limited: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    a, b = await new_key(sessions, "web-01"), await new_key(sessions, "api-01")
    for i in range(4):
        await post(limited, a, mk(i))
    assert (await post(limited, b, mk(0))).status_code == 200


async def test_invalid_key_is_401_not_counted(
    limited: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    key = await new_key(sessions, "web-01")
    for _ in range(10):
        assert (await post(limited, "not-a-key", mk(0))).status_code == 401
    assert (await post(limited, key, mk(0))).status_code == 200


async def test_backlog_flush_fits_the_limit(sessions: async_sessionmaker[AsyncSession]) -> None:
    """The default agent drains its full buffer (240 samples) in batches of 100: 3 requests.
    With the default limit (120 a minute) that and a minute of 1 s sends all pass; the
    121st request in the window is refused."""
    defaults = Settings(_env_file=None)
    assert defaults.ingest_rate_per_min == 120
    async for http in limited_client(sessions, defaults.ingest_rate_per_min):
        key = await new_key(sessions, "web-01")
        backlog = [mk(i) for i in range(240)]
        for start in range(0, 240, 100):
            assert (await post(http, key, *backlog[start : start + 100])).status_code == 200
        for i in range(117):
            assert (await post(http, key, mk(0, secs=-(i + 1)))).status_code == 200
        assert (await post(http, key, mk(0, secs=-500))).status_code == 429


async def test_limit_disabled_with_zero(sessions: async_sessionmaker[AsyncSession]) -> None:
    async for http in limited_client(sessions, 0):
        key = await new_key(sessions, "web-01")
        for i in range(5):
            assert (await post(http, key, mk(i))).status_code == 200
