"""Application factory.

Run locally from ``apps/api``::

    uv run uvicorn trialsieve.main:create_app --factory --reload --loop asyncio:SelectorEventLoop

The ``--loop`` option matters on Windows only: psycopg's async mode does not run
on Windows' default event loop.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from trialsieve import __version__
from trialsieve.core.correlation import CorrelationIdMiddleware
from trialsieve.core.errors import UnhandledErrorMiddleware, register_error_handlers
from trialsieve.core.logs import configure_logging
from trialsieve.core.settings import Settings, get_settings
from trialsieve.features.health import router as health_router


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the API. Tests pass their own settings; production reads the environment."""
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(title="TrialSieve API", version=__version__, redoc_url=None)
    app.state.settings = settings

    register_error_handlers(app)
    # The last middleware added is the outermost, so the correlation id is set
    # before the error boundary runs and is present on every error response.
    app.add_middleware(UnhandledErrorMiddleware)
    app.add_middleware(CorrelationIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Correlation-Id", "X-CSRF-Token"],
        expose_headers=["X-Correlation-Id"],
    )

    app.include_router(health_router)
    return app
