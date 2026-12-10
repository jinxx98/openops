"""CSRF defences for cookie-authenticated, state-changing requests."""

from typing import Annotated

from fastapi import Depends, Header, Request

from openops.api.errors import ProblemError
from openops.core.config import Settings


def app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


SettingsDep = Annotated[Settings, Depends(app_settings)]


def require_allowed_origin(
    settings: SettingsDep, origin: Annotated[str | None, Header()] = None
) -> None:
    """Browsers send Origin on cross-site POSTs; when present it must be one of ours."""
    if origin is not None and origin.rstrip("/") not in settings.allowed_origin_set():
        raise ProblemError(403, "Requests from this origin are not allowed.")


def require_csrf_header(
    x_openops_csrf: Annotated[str | None, Header()] = None,
) -> None:
    """A custom header cannot be set by a cross-site form, and CORS is not enabled."""
    if x_openops_csrf != "1":
        raise ProblemError(403, "Missing X-OpenOps-CSRF header.")
