"""Shared fixtures."""

import asyncio
import logging
import sys
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from trialsieve.core.settings import Settings
from trialsieve.main import create_app

if sys.platform == "win32":  # pragma: no cover - CI runs on Linux
    # psycopg's async mode refuses the Proactor loop.
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@pytest.fixture(autouse=True)
def _restore_root_logger() -> Iterator[None]:
    """``create_app`` configures logging; put the root logger back after each test."""
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    yield
    root.handlers[:] = handlers
    root.setLevel(level)


@pytest.fixture
def settings() -> Settings:
    """Test settings that ignore any developer ``.env`` file."""
    return Settings(env="test", _env_file=None)


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
