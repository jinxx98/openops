"""Request body size limit that also covers bodies sent without Content-Length."""

from collections.abc import Iterable

from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from openops.api.errors import problem_response

DETAIL = "The request body is larger than {limit} bytes."


class BodyTooLargeError(HTTPException):
    """Raised from `receive`; FastAPI re-raises HTTPException while reading a body,
    so the app's problem handler renders it as 413."""

    def __init__(self, limit: int) -> None:
        super().__init__(status_code=413, detail=DETAIL.format(limit=limit))


class BodySizeLimitMiddleware:
    """Pure ASGI middleware: body chunks pass through unchanged, only counted."""

    def __init__(self, app: ASGIApp, *, max_bytes: int, paths: Iterable[str]) -> None:
        self.app = app
        self.max_bytes = max_bytes
        self.paths = frozenset(paths)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] not in self.paths:
            await self.app(scope, receive, send)
            return

        declared = dict(scope["headers"]).get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > self.max_bytes:
            await self._reject(scope, receive, send)
            return

        received = 0
        started = False

        async def counting_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise BodyTooLargeError(self.max_bytes)
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, counting_receive, tracking_send)
        except BodyTooLargeError:
            if started:
                raise
            await self._reject(scope, receive, send)

    async def _reject(self, scope: Scope, receive: Receive, send: Send) -> None:
        response = problem_response(413, DETAIL.format(limit=self.max_bytes))
        await response(scope, receive, send)
