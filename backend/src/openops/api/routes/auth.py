"""Dashboard login, logout and identity."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from openops.api.deps import AdminSession, SessionDep
from openops.api.errors import ProblemError, problem_responses
from openops.api.origin import SettingsDep, require_allowed_origin, require_csrf_header
from openops.services.auth import (
    LoginDisabledError,
    check_credentials,
    create_session,
    end_session,
)

router = APIRouter(prefix="/auth", tags=["auth"])
COOKIE = "openops_session"


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=1024)


class Me(BaseModel):
    username: str


def client_key(request: Request) -> str:
    # request.client reflects X-Forwarded-For only when the proxy is trusted.
    return request.client.host if request.client else "unknown"


@router.post(
    "/login",
    status_code=204,
    dependencies=[Depends(require_allowed_origin)],
    responses=problem_responses(401, 403, 422, 429, 503),
)
async def login(
    body: LoginIn, request: Request, response: Response, db: SessionDep, settings: SettingsDep
) -> None:
    limiter = request.app.state.login_limiter
    key = client_key(request)
    if limiter.blocked(key):
        raise ProblemError(429, "Too many failed sign-in attempts. Try again in a few minutes.")
    try:
        valid = check_credentials(settings, body.username, body.password)
    except LoginDisabledError as exc:
        raise ProblemError(503, "Sign-in is not configured on this server.") from exc
    if not valid:
        limiter.record_failure(key)
        raise ProblemError(401, "Invalid username or password.")
    limiter.reset(key)
    token = await create_session(db, settings, datetime.now(UTC))
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(settings.session_ttl_h * 3600),
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/",
    )


@router.post(
    "/logout",
    status_code=204,
    dependencies=[Depends(require_allowed_origin), Depends(require_csrf_header)],
    responses=problem_responses(403),
)
async def logout(
    response: Response,
    db: SessionDep,
    settings: SettingsDep,
    openops_session: Annotated[str | None, Cookie()] = None,
) -> None:
    """Always clears the cookie, even if the session is already gone."""
    await end_session(db, openops_session)
    response.delete_cookie(
        COOKIE, path="/", httponly=True, secure=settings.session_cookie_secure, samesite="lax"
    )


@router.get("/me", responses=problem_responses(401))
async def me(_: AdminSession, settings: SettingsDep) -> Me:
    return Me(username=settings.admin_user or "")
