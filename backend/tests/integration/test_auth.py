from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import httpx2 as httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from openops.core.config import Settings
from openops.core.passwords import hash_password
from openops.models import Session

from ..conftest import ADMIN_PASSWORD, wired_app

pytestmark = pytest.mark.anyio
LOGIN = "/api/v1/auth/login"
LOGOUT = "/api/v1/auth/logout"
ME = "/api/v1/auth/me"
CSRF = {"X-OpenOps-CSRF": "1"}
GOOD = {"username": "admin", "password": ADMIN_PASSWORD}


async def client_for(app: FastAPI, ip: str = "10.0.0.5") -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=app, client=(ip, 50000))
    # https: the session cookie is Secure by default and is not sent over plain http.
    return httpx.AsyncClient(transport=transport, base_url="https://test")


@pytest.fixture
async def http(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    async with await client_for(app) as client:
        yield client


async def login(http: httpx.AsyncClient) -> httpx.Response:
    response = await http.post(LOGIN, json=GOOD)
    assert response.status_code == 204
    return response


async def stored(sessions: async_sessionmaker[AsyncSession]) -> list[Session]:
    async with sessions() as s:
        return list((await s.scalars(select(Session))).all())


async def test_login_sets_httponly_cookie(http: httpx.AsyncClient) -> None:
    cookie = (await login(http)).headers["set-cookie"].lower()
    assert cookie.startswith("openops_session=")
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/" in cookie
    me = await http.get(ME)
    assert me.status_code == 200 and me.json() == {"username": "admin"}


async def test_only_hash_of_token_is_stored(
    http: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    response = await login(http)
    token = response.cookies["openops_session"]
    rows = await stored(sessions)
    assert len(rows) == 1 and token not in rows[0].id_hash and len(rows[0].id_hash) == 64


async def test_wrong_password_is_401_without_detail_leak(http: httpx.AsyncClient) -> None:
    wrong_password = await http.post(LOGIN, json={"username": "admin", "password": "nope"})
    wrong_user = await http.post(LOGIN, json={"username": "root", "password": ADMIN_PASSWORD})
    assert wrong_password.status_code == wrong_user.status_code == 401
    assert wrong_password.json()["detail"] == wrong_user.json()["detail"]
    assert "set-cookie" not in wrong_password.headers


async def test_login_rate_limited_after_five_failures(http: httpx.AsyncClient) -> None:
    for _ in range(5):
        assert (
            await http.post(LOGIN, json={"username": "admin", "password": "x"})
        ).status_code == 401
    blocked = await http.post(LOGIN, json=GOOD)
    assert blocked.status_code == 429
    assert blocked.headers["content-type"].startswith("application/problem+json")


async def test_rate_limit_ignores_forwarded_for_from_untrusted_client(app: FastAPI) -> None:
    async with await client_for(app, ip="10.0.0.5") as client:
        for i in range(5):
            await client.post(
                LOGIN,
                json={"username": "admin", "password": "x"},
                headers={"X-Forwarded-For": f"192.0.2.{i}"},
            )
        # Spoofed addresses were ignored: all failures counted against 10.0.0.5.
        assert (await client.post(LOGIN, json=GOOD)).status_code == 429


async def test_rate_limit_uses_forwarded_for_from_trusted_proxy(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    settings = Settings(
        _env_file=None,
        admin_user="admin",
        admin_password_hash=hash_password(ADMIN_PASSWORD),
        trusted_proxies="172.30.0.10",
    )
    app = wired_app(sessions, settings)
    async with await client_for(app, ip="172.30.0.10") as proxy:
        for _ in range(5):
            await proxy.post(
                LOGIN,
                json={"username": "admin", "password": "x"},
                headers={"X-Forwarded-For": "198.51.100.7"},
            )
        blocked = await proxy.post(LOGIN, json=GOOD, headers={"X-Forwarded-For": "198.51.100.7"})
        other = await proxy.post(LOGIN, json=GOOD, headers={"X-Forwarded-For": "198.51.100.8"})
    assert blocked.status_code == 429
    assert other.status_code == 204


async def test_logout_revokes_session(
    http: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    token = (await login(http)).cookies["openops_session"]
    response = await http.post(LOGOUT, headers=CSRF)
    assert response.status_code == 204
    assert "max-age=0" in response.headers["set-cookie"].lower()
    assert await stored(sessions) == []
    http.cookies.set("openops_session", token)
    replay = await http.get(ME)
    assert replay.status_code == 401


async def test_logout_without_valid_session_still_clears_cookie(http: httpx.AsyncClient) -> None:
    http.cookies.set("openops_session", "unknown")
    response = await http.post(LOGOUT, headers=CSRF)
    assert response.status_code == 204
    assert "openops_session=" in response.headers["set-cookie"]
    http.cookies.clear()
    bare = await http.post(LOGOUT, headers=CSRF)
    assert bare.status_code == 204


async def age_session(sessions: async_sessionmaker[AsyncSession], **changes: datetime) -> None:
    async with sessions() as s:
        await s.execute(update(Session).values(**changes))
        await s.commit()


async def test_expires_at_never_extended(
    http: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await login(http)
    original = (await stored(sessions))[0]
    old_use = datetime.now(UTC) - timedelta(minutes=10)
    await age_session(sessions, last_used_at=old_use)
    assert (await http.get(ME)).status_code == 200
    after = (await stored(sessions))[0]
    assert after.expires_at == original.expires_at
    assert after.last_used_at > old_use


async def test_expired_session_is_401(
    http: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await login(http)
    await age_session(sessions, expires_at=datetime.now(UTC) - timedelta(seconds=1))
    response = await http.get(ME)
    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/problem+json")


async def test_idle_timeout(
    http: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> None:
    await login(http)
    await age_session(sessions, last_used_at=datetime.now(UTC) - timedelta(hours=2, seconds=1))
    assert (await http.get(ME)).status_code == 401


async def test_logout_without_csrf_header_is_403(http: httpx.AsyncClient) -> None:
    await login(http)
    response = await http.post(LOGOUT)
    assert response.status_code == 403
    assert (await http.get(ME)).status_code == 200


async def test_login_from_foreign_origin_is_403(http: httpx.AsyncClient) -> None:
    response = await http.post(LOGIN, json=GOOD, headers={"Origin": "https://evil.example"})
    assert response.status_code == 403
    allowed = await http.post(LOGIN, json=GOOD, headers={"Origin": "http://localhost:5173"})
    assert allowed.status_code == 204


async def test_no_cors_headers_for_other_origins(http: httpx.AsyncClient) -> None:
    response = await http.options(
        LOGIN,
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert not any(h.lower().startswith("access-control-allow") for h in response.headers)


async def test_cookie_secure_by_default(http: httpx.AsyncClient) -> None:
    assert "secure" in (await login(http)).headers["set-cookie"].lower()


async def test_cookie_not_secure_when_explicitly_disabled(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    settings = Settings(
        _env_file=None,
        admin_user="admin",
        admin_password_hash=hash_password(ADMIN_PASSWORD),
        session_cookie_secure=False,
    )
    async with await client_for(wired_app(sessions, settings)) as client:
        cookie = (await client.post(LOGIN, json=GOOD)).headers["set-cookie"].lower()
    assert "secure" not in cookie


async def test_login_disabled_when_admin_not_configured(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with await client_for(wired_app(sessions, Settings(_env_file=None))) as client:
        response = await client.post(LOGIN, json=GOOD)
    assert response.status_code == 503
    assert response.headers["content-type"].startswith("application/problem+json")


async def test_me_without_cookie_is_401(http: httpx.AsyncClient) -> None:
    assert (await http.get(ME)).status_code == 401
