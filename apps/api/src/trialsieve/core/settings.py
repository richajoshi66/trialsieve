"""Application settings.

This is the only module allowed to read the process environment. The rule is
enforced by ``scripts/check_architecture.py`` (``env-only-in-settings``).

Values are validated when the application starts. A missing or malformed value
stops start-up instead of surfacing later as a confusing runtime error.
"""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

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


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, read once."""
    return Settings()
