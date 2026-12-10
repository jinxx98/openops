"""Application factory for the OpenOps API."""

from importlib.metadata import version

from fastapi import FastAPI

from openops.api.routes import health

API_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    app = FastAPI(title="OpenOps API", version=version("openops-backend"))
    app.include_router(health.router, prefix=API_PREFIX)
    return app


app = create_app()
