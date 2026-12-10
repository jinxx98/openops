"""The real HTTP server layer, not just the ASGI app: uvicorn must not rewrite client addresses."""

import socket
import threading
import time

import httpx2 as httpx
import uvicorn

from openops.core.config import Settings
from openops.core.passwords import hash_password
from openops.main import create_app
from openops.server import build_config


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port: int = s.getsockname()[1]
    return port


def test_loopback_cannot_spoof_forwarded_for() -> None:
    app = create_app(
        Settings(_env_file=None, admin_user="admin", admin_password_hash=hash_password("pw"))
    )
    port = free_port()
    server = uvicorn.Server(build_config(app, host="127.0.0.1", port=port))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        while not server.started:
            time.sleep(0.05)
        url = f"http://127.0.0.1:{port}/api/v1/auth/login"
        statuses = []
        for i in range(6):
            response = httpx.post(
                url,
                json={"username": "admin", "password": "wrong"},
                headers={"X-Forwarded-For": f"203.0.113.{i}"},
            )
            statuses.append(response.status_code)
    finally:
        server.should_exit = True
        thread.join(timeout=5)
    # All attempts count against 127.0.0.1: the spoofed addresses were ignored.
    assert statuses == [401] * 5 + [429]
