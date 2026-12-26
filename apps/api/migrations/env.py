"""Alembic environment. The database URL comes from application settings.

Migrations run synchronously through psycopg. ``TRIALSIEVE_DATABASE_URL`` is the
default target; pass another with ``-x url=...`` (for example the benchmark
database), or set ``config.attributes["url"]`` from code.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from trialsieve.core.db import Base
from trialsieve.core.settings import Settings, sqlalchemy_url
from trialsieve.store import tables  # noqa: F401 - registers the tables

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _url() -> str:
    explicit = config.attributes.get("url") or context.get_x_argument(as_dictionary=True).get("url")
    if explicit:
        return sqlalchemy_url(str(explicit))
    url = Settings().database_url
    if url is None:
        raise SystemExit("TRIALSIEVE_DATABASE_URL is not set (or pass -x url=...)")
    return url.get_secret_value()


if context.is_offline_mode():
    context.configure(url=_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(_url())
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
