"""Application factory for the OpenOps API."""

from importlib.metadata import version
from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from openops.api.errors import Problem, install_problem_handlers, problem_responses
from openops.api.middleware import BodySizeLimitMiddleware
from openops.api.ratelimit import LoginRateLimiter
from openops.api.routes import auth, health, ingest, servers
from openops.core.config import Settings, get_settings
from openops.schemas.ingest import IngestBatch

API_PREFIX = "/api/v1"
LOGIN_MAX_BYTES = 16 * 1024  # a username and password, with room to spare
REF_TEMPLATE = "#/components/schemas/{model}"


def _install_openapi(app: FastAPI) -> None:
    """Add models referenced by hand-written schema entries to components/schemas."""

    def openapi() -> dict[str, Any]:
        if app.openapi_schema is None:
            document = get_openapi(title=app.title, version=app.version, routes=app.routes)
            schemas = document.setdefault("components", {}).setdefault("schemas", {})
            for model in (IngestBatch, Problem):
                schema = model.model_json_schema(ref_template=REF_TEMPLATE)
                schemas.update(schema.pop("$defs", {}))
                schemas[model.__name__] = schema
            # Validation errors are rendered as problem details (see api/errors.py), not
            # FastAPI's default body: document them that way on every operation.
            problem_422 = problem_responses(422)[422]
            for operations in document.get("paths", {}).values():
                for operation in operations.values():
                    if "422" in operation.get("responses", {}):
                        operation["responses"]["422"] = problem_422
            schemas.pop("HTTPValidationError", None)
            schemas.pop("ValidationError", None)
            app.openapi_schema = document
        return app.openapi_schema

    app.openapi = openapi  # type: ignore[method-assign]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    production = settings.environment == "production"
    app = FastAPI(
        title="OpenOps API",
        version=version("openops-backend"),
        docs_url=None if production else "/docs",
        redoc_url=None,
        openapi_url=None if production else "/openapi.json",
    )
    app.state.settings = settings
    app.state.login_limiter = LoginRateLimiter()
    install_problem_handlers(app)
    # No CORS middleware on purpose: the dashboard is served from the same origin.
    app.add_middleware(
        BodySizeLimitMiddleware,
        limits={
            f"{API_PREFIX}/ingest": settings.max_ingest_bytes,
            f"{API_PREFIX}/auth/login": LOGIN_MAX_BYTES,
        },
    )
    app.include_router(health.router, prefix=API_PREFIX)
    app.include_router(ingest.router, prefix=API_PREFIX)
    app.include_router(auth.router, prefix=API_PREFIX)
    app.include_router(servers.router, prefix=API_PREFIX)
    trusted = settings.trusted_proxy_list()
    if trusted:
        # X-Forwarded-For is honoured only from these addresses (e.g. the dashboard's nginx).
        app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=trusted)
    _install_openapi(app)
    return app


app = create_app()
