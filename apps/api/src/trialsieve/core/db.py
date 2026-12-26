"""Database engines and the declarative base.

SQLAlchemy drives psycopg 3 in both modes: async for the API and the pipeline,
sync for migrations and bulk loads. On Windows psycopg's async mode needs the
selector event loop (``--loop asyncio:SelectorEventLoop`` for uvicorn).
"""

from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.orm import DeclarativeBase

NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Base class for every table."""

    metadata = MetaData(naming_convention=NAMING)


def create_engine(url: str) -> AsyncEngine:
    """An async engine for a ``postgresql+psycopg://`` URL (as settings hold it)."""
    return create_async_engine(url, pool_pre_ping=True)


def libpq_url(url: str) -> str:
    """The same URL for psycopg used directly (``postgresql://``), as bulk loads need."""
    parts = urlsplit(url)
    return urlunsplit(parts._replace(scheme="postgresql"))
