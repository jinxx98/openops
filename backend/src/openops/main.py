"""Application factory for the OpenOps API."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from importlib.metadata import version
from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from openops.api.errors import Problem, install_problem_handlers, problem_responses
from openops.api.middleware import BodySizeLimitMiddleware
from openops.api.ratelimit import LoginRateLimiter, RequestRateLimiter
from openops.api.routes import alerts, auth, health, ingest, servers
from openops.core.config import Settings, get_settings
from openops.db import create_engine, session_factory
from openops.schemas.ingest import IngestBatch
from openops.services.liveness import check_offline
from openops.services.periodic import run_periodic
from openops.services.retention import prune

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


# Seconds a background run may take to finish once shutdown begins (Docker allows 10).
SHUTDOWN_GRACE_S = 5.0


def _lifespan(settings: Settings):  # type: ignore[no-untyped-def]
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if settings.offline_check_s <= 0 and settings.retention_interval_s <= 0:
            yield
            return
        engine = create_engine(settings.database_url)
        sessions = session_factory(engine)

        async def check() -> int:
            async with sessions() as db:
                return await check_offline(db, datetime.now(UTC))

        async def retain() -> object:
            return await prune(
                sessions,
                datetime.now(UTC),
                samples_days=settings.retention_samples_days,
                history_days=settings.retention_history_days,
            )

        stop = asyncio.Event()
        loops = []
        if settings.offline_check_s > 0:
            loops.append(
                run_periodic(
                    check, name="offline check", interval_s=settings.offline_check_s, stop=stop
                )
            )
        if settings.retention_interval_s > 0:
            loops.append(
                run_periodic(
                    retain,
                    name="retention",
                    interval_s=settings.retention_interval_s,
                    stop=stop,
                    timeout_s=600,
                )
            )
        tasks = [asyncio.create_task(loop) for loop in loops]
        try:
            yield
        finally:
            stop.set()
            # A run in progress (a retention batch waiting on a lock) gets a short grace,
            # then is cancelled; each batch commits on its own, so only that batch rolls back.
            pending = (await asyncio.wait(tasks, timeout=SHUTDOWN_GRACE_S))[1]
            for task in pending:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await engine.dispose()

    return lifespan


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    production = settings.environment == "production"
    app = FastAPI(
        title="OpenOps API",
        version=version("openops-backend"),
        docs_url=None if production else "/docs",
        redoc_url=None,
        openapi_url=None if production else "/openapi.json",
        lifespan=_lifespan(settings),
    )
    app.state.settings = settings
    app.state.login_limiter = LoginRateLimiter()
    app.state.ingest_limiter = (
        RequestRateLimiter(settings.ingest_rate_per_min) if settings.ingest_rate_per_min else None
    )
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
    app.include_router(alerts.router, prefix=API_PREFIX)
    trusted = settings.trusted_proxy_list()
    if trusted:
        # X-Forwarded-For is honoured only from these addresses (e.g. the dashboard's nginx).
        app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=trusted)
    _install_openapi(app)
    return app


app = create_app()
