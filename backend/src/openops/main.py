"""Application factory for the OpenOps API."""

from importlib.metadata import version

from fastapi import FastAPI

from openops.api.errors import install_problem_handlers
from openops.api.middleware import BodySizeLimitMiddleware
from openops.api.routes import health, ingest
from openops.core.config import get_settings

API_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    app = FastAPI(title="OpenOps API", version=version("openops-backend"))
    install_problem_handlers(app)
    app.add_middleware(
        BodySizeLimitMiddleware,
        max_bytes=get_settings().max_ingest_bytes,
        paths={f"{API_PREFIX}/ingest"},
    )
    app.include_router(health.router, prefix=API_PREFIX)
    app.include_router(ingest.router, prefix=API_PREFIX)
    return app


app = create_app()
