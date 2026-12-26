"""Fixtures for tests that need PostgreSQL.

They run against ``TRIALSIEVE_TEST_DATABASE_URL`` (locally the ``trialsieve_test``
database of ``scripts/dev_db.py``; in CI a service container). The schema is built
once per session with the real Alembic migrations, and the trials table is emptied
before each test. Without the variable these tests are skipped.
"""

from collections.abc import AsyncIterator
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from trialsieve.core.db import libpq_url
from trialsieve.core.settings import Settings

API_ROOT = Path(__file__).resolve().parents[2]


def alembic_config(url: str) -> Config:
    """A config without the ini file, so migrations do not reconfigure test logging."""
    config = Config()
    config.set_main_option("script_location", str(API_ROOT / "migrations"))
    config.attributes["url"] = url
    return config


@pytest.fixture(scope="session")
def database_url() -> str:
    url = Settings(_env_file=None).test_database_url
    if url is None:
        pytest.skip("TRIALSIEVE_TEST_DATABASE_URL is not set")
    return url.get_secret_value()


@pytest.fixture(scope="session")
def migrated(database_url: str) -> str:
    command.upgrade(alembic_config(database_url), "head")
    return database_url


@pytest.fixture
def empty_db(migrated: str) -> str:
    with psycopg.connect(libpq_url(migrated)) as connection:
        connection.execute("TRUNCATE trials")
    return migrated


@pytest.fixture
async def connection(empty_db: str) -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(empty_db, poolclass=NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()
