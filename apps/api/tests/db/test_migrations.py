from alembic import command

from tests.db.conftest import alembic_config


def test_the_tables_in_code_match_the_migrations(migrated: str) -> None:
    command.check(alembic_config(migrated))  # raises if autogenerate would change anything


def test_the_migrations_go_down_and_up_again(migrated: str) -> None:
    config = alembic_config(migrated)

    command.downgrade(config, "base")
    command.upgrade(config, "head")
    command.check(config)
