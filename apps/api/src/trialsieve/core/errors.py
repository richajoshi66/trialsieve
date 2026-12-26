"""One error shape for every failure, always carrying the correlation id.

    {"error": {"code": "not_found", "message": "...", "correlation_id": "..."}}

Unhandled exceptions are logged with their traceback and answered with a
generic message. Internal details never reach the client.
"""

import logging
from collections.abc import Sequence
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from trialsieve.core.correlation import current_correlation_id

logger = logging.getLogger(__name__)


class AppError(Exception):
    """A failure the API reports on purpose. Subclass it for each case."""

    status_code: int = 500
    code: str = "internal_error"

    def __init__(self, message: str, extra: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        # Machine-readable context added to the envelope, such as the current
        # state after a conflict. Never internals.
        self.extra = extra or {}


def error_body(
    code: str, message: str, details: Sequence[dict[str, str]] | None = None
) -> dict[str, Any]:
    """Build the standard error envelope."""
    error: dict[str, Any] = {
        "code": code,
        "message": message,
        "correlation_id": current_correlation_id(),
    }
    if details:
        error["details"] = list(details)
    return {"error": error}


def _code_for(status_code: int) -> str:
    try:
        phrase = HTTPStatus(status_code).phrase
    except ValueError:
        return "error"
    return phrase.lower().replace(" ", "_").replace("-", "_")


def register_error_handlers(app: FastAPI) -> None:
    """Route every expected failure through the standard envelope."""

    @app.exception_handler(AppError)
    async def app_error(_: Request, exc: AppError) -> JSONResponse:
        body = error_body(exc.code, exc.message)
        body["error"].update(exc.extra)
        return JSONResponse(body, status_code=exc.status_code)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(
            error_body(_code_for(exc.status_code), str(exc.detail)),
            status_code=exc.status_code,
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Report where and why, never the submitted value.
        details = [
            {"field": ".".join(str(part) for part in err["loc"]), "issue": str(err["msg"])}
            for err in exc.errors()
        ]
        return JSONResponse(
            error_body("validation_error", "The request is not valid.", details),
            status_code=422,
        )


class UnhandledErrorMiddleware:
    """Turn any uncaught exception into the standard envelope."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def tracking_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception:
            logger.exception("unhandled error")
            if response_started:
                # Headers are already on the wire; the status cannot be changed.
                raise
            response = JSONResponse(
                error_body("internal_error", "Something went wrong on our side."),
                status_code=500,
            )
            await response(scope, receive, send)
