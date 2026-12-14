"""A real local HTTP server for tests, replying from a scripted list of statuses."""

import json
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


@dataclass
class Recorder:
    statuses: list[int] = field(default_factory=lambda: [200])
    requests: list[dict[str, Any]] = field(default_factory=list)
    max_samples: int | None = None  # answer 413 when a batch is larger than this
    too_large: Callable[[list[dict[str, Any]]], bool] | None = None  # custom 413 rule

    def next_status(self, body: bytes) -> int:
        samples = json.loads(body).get("samples", []) if body else []
        if self.max_samples is not None and len(samples) > self.max_samples:
            return 413
        if self.too_large is not None and self.too_large(samples):
            return 413
        return self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]


@contextmanager
def http_server(recorder: Recorder) -> Iterator[str]:
    class Handler(BaseHTTPRequestHandler):
        def _reply(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            status = recorder.next_status(body)
            recorder.requests.append(
                {"path": self.path, "headers": dict(self.headers), "body": body, "status": status}
            )
            payload = b'{"accepted": 0, "duplicates": 0}' if status < 300 else b'{"detail": "no"}'
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        do_GET = _reply
        do_POST = _reply

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
