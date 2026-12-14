from collections.abc import AsyncIterator

import httpx2 as httpx
import pytest
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import Receive, Scope, Send

from openops.api.middleware import BodySizeLimitMiddleware

pytestmark = pytest.mark.anyio
LIMIT = 100


async def echo_length(scope: Scope, receive: Receive, send: Send) -> None:
    body = await Request(scope, receive).body()
    await JSONResponse({"received": len(body), "head": body[:5].decode()})(scope, receive, send)


def client() -> httpx.AsyncClient:
    app = BodySizeLimitMiddleware(echo_length, limits={"/ingest": LIMIT})
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def chunks(total: int, size: int = 30) -> AsyncIterator[bytes]:
    sent = 0
    while sent < total:
        part = b"x" * min(size, total - sent)
        sent += len(part)
        yield part


async def test_content_length_over_limit_is_413() -> None:
    async with client() as http:
        response = await http.post("/ingest", content=b"x" * (LIMIT + 1))
    assert response.status_code == 413
    assert response.headers["content-type"].startswith("application/problem+json")


async def test_chunked_body_over_limit_is_413() -> None:
    async with client() as http:
        response = await http.post("/ingest", content=chunks(LIMIT + 50))
    assert "content-length" not in response.request.headers
    assert response.status_code == 413


async def test_chunked_body_under_limit_passes_through_intact() -> None:
    async with client() as http:
        response = await http.post("/ingest", content=chunks(LIMIT - 10))
    assert response.status_code == 200
    assert response.json() == {"received": LIMIT - 10, "head": "xxxxx"}


async def test_other_paths_are_not_limited() -> None:
    async with client() as http:
        response = await http.post("/other", content=b"x" * (LIMIT * 3))
    assert response.status_code == 200


async def test_per_path_limits() -> None:
    app = BodySizeLimitMiddleware(echo_length, limits={"/ingest": LIMIT, "/login": 10})
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        assert (await http.post("/login", content=b"x" * 11)).status_code == 413
        assert (await http.post("/ingest", content=b"x" * 50)).status_code == 200
