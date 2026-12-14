"""Start the API server. Every launcher (Makefile, Docker entrypoint) goes through here.

uvicorn rewrites the client address from X-Forwarded-For for requests coming from
127.0.0.1 by default. That would let any local client dodge the login rate limit, so the
server layer never trusts forwarded headers; the app's own middleware does it, and only
for OPENOPS_TRUSTED_PROXIES.
"""

import argparse
from collections.abc import Sequence

import uvicorn
from fastapi import FastAPI


def build_config(
    app: FastAPI | str, *, host: str, port: int, reload: bool = False
) -> uvicorn.Config:
    return uvicorn.Config(app, host=host, port=port, reload=reload, proxy_headers=False)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="openops-serve")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args(argv)
    config = build_config("openops.main:app", host=args.host, port=args.port, reload=args.reload)
    uvicorn.Server(config).run()


if __name__ == "__main__":
    main()
