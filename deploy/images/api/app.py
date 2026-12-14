"""Demo API: /health for checks, /payload?size=N to generate real network traffic."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

CHUNK = b"x" * 65536
MAX_PAYLOAD = 100 * 1024 * 1024


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        url = urlsplit(self.path)
        if url.path == "/health":
            self._send(200, b'{"status": "ok"}\n')
        elif url.path == "/payload":
            size = min(int(parse_qs(url.query).get("size", ["1048576"])[0]), MAX_PAYLOAD)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(size))
            self.end_headers()
            while size > 0:
                part = CHUNK[: min(size, len(CHUNK))]
                self.wfile.write(part)
                size -= len(part)
        else:
            self._send(404, b'{"detail": "not found"}\n')

    def _send(self, status: int, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        pass


ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
