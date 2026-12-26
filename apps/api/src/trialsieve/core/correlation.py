"""Correlation ids: one id per request, on every log line, error and response.

A caller may supply ``X-Correlation-ID``. It is accepted only if it looks like an
id (8 to 64 characters from a small safe alphabet), so a request cannot inject
arbitrary text into logs or response headers.
"""

import re
import uuid
from contextvars import ContextVar

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

HEADER = "x-correlation-id"
_VALID = re.compile(r"[A-Za-z0-9._-]{8,64}")
_current: ContextVar[str | None] = ContextVar("correlation_id", default=None)


def current_correlation_id() -> str | None:
    """The id of the request being handled, or ``None`` outside a request."""
    return _current.get()


def _supplied_id(scope: Scope) -> str | None:
    for name, value in scope["headers"]:
        if name == HEADER.encode():
            candidate: str = value.decode("latin-1")
            return candidate if _VALID.fullmatch(candidate) else None
    return None


class CorrelationIdMiddleware:
    """Pure ASGI middleware, so streamed responses are never buffered."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        correlation_id = _supplied_id(scope) or uuid.uuid4().hex
        token = _current.set(correlation_id)

        async def send_with_header(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[HEADER] = correlation_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_header)
        finally:
            _current.reset(token)
