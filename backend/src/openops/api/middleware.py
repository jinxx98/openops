"""Request body size limit that also covers bodies sent without Content-Length."""

from collections.abc import Mapping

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

    def __init__(self, app: ASGIApp, *, limits: Mapping[str, int]) -> None:
        self.app = app
        self.limits = dict(limits)  # path -> maximum body size in bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        limit = self.limits.get(scope["path"]) if scope["type"] == "http" else None
        if limit is None:
            await self.app(scope, receive, send)
            return
        max_bytes = limit

        declared = dict(scope["headers"]).get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > max_bytes:
            await self._reject(scope, receive, send, max_bytes)
            return

        received = 0
        started = False

        async def counting_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > max_bytes:
                    raise BodyTooLargeError(max_bytes)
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
            await self._reject(scope, receive, send, max_bytes)

    async def _reject(self, scope: Scope, receive: Receive, send: Send, limit: int) -> None:
        response = problem_response(413, DETAIL.format(limit=limit))
        await response(scope, receive, send)
