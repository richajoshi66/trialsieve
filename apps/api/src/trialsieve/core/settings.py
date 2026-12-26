"""Application settings.

This is the only module allowed to read the process environment. The rule is
enforced by ``scripts/check_architecture.py`` (``env-only-in-settings``).

Values are validated when the application starts. A missing or malformed value
stops start-up instead of surfacing later as a confusing runtime error.
"""

from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def sqlalchemy_url(url: str) -> str:
    """Accept a PostgreSQL URL as hosting providers print it; return one SQLAlchemy takes.

    Providers such as Neon hand out ``postgres://`` or ``postgresql://`` URLs with
    libpq options (``sslmode``, ``channel_binding``). psycopg understands those
    options, so only the scheme changes: SQLAlchemy needs to be told the driver.
    """
    parts = urlsplit(url)
    if parts.scheme in {"postgres", "postgresql"}:
        parts = parts._replace(scheme="postgresql+psycopg")
    return urlunsplit(parts)


Environment = Literal["local", "test", "preview", "production"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]


class Settings(BaseSettings):
    """Typed configuration, read from ``TRIALSIEVE_*`` variables and a local ``.env``."""

    model_config = SettingsConfigDict(
        env_prefix="TRIALSIEVE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    env: Environment = "local"
    log_level: LogLevel = "INFO"

    # Model access. The key is optional so the service, the tests and the
    # recorded evaluations run without one; anything that calls a model live
    # fails with a clear error when it is missing.
    gemini_api_key: SecretStr | None = None

    # Browser origins allowed to call the API (the web app in development).
    cors_origins: tuple[str, ...] = ("http://localhost:3000", "http://127.0.0.1:3000")

    # PostgreSQL. ``database_url`` holds the live index; ``bench_database_url`` the
    # 2021 benchmark snapshot, used only by the evaluation; tests that need a
    # database read ``test_database_url`` and are skipped without it. A provider's
    # URL is accepted as printed (``sqlalchemy_url``).
    database_url: SecretStr | None = None
    bench_database_url: SecretStr | None = None
    test_database_url: SecretStr | None = None

    @field_validator("database_url", "bench_database_url", "test_database_url", mode="after")
    @classmethod
    def _for_sqlalchemy(cls, url: SecretStr | None) -> SecretStr | None:
        return None if url is None else SecretStr(sqlalchemy_url(url.get_secret_value()))


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, read once."""
    return Settings()
