"""The trials table, with a generated full-text search column.

Revision ID: 0001
Revises:
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from trialsieve.store.tables import SEARCH_EXPRESSION

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # array_to_string is STABLE because it takes any array; for text[] it cannot vary.
    op.execute(
        "CREATE FUNCTION trialsieve_join(text[]) RETURNS text "
        "LANGUAGE sql IMMUTABLE PARALLEL SAFE RETURN array_to_string($1, ' ')"
    )
    op.create_table(
        "trials",
        sa.Column("nct_id", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("conditions", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("phase", sa.Text(), nullable=True),
        sa.Column("min_age_years", sa.Numeric(), nullable=True),
        sa.Column("max_age_years", sa.Numeric(), nullable=True),
        sa.Column("sex", sa.Text(), nullable=False),
        sa.Column("locations", postgresql.JSONB(), server_default="[]", nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("eligibility", sa.Text(), nullable=False),
        sa.Column(
            "search",
            postgresql.TSVECTOR(),
            sa.Computed(SEARCH_EXPRESSION, persisted=True),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("sex IN ('all', 'female', 'male')", name=op.f("ck_trials_sex")),
        sa.PrimaryKeyConstraint("nct_id", name=op.f("pk_trials")),
    )
    op.create_index("ix_trials_search", "trials", ["search"], postgresql_using="gin")


def downgrade() -> None:
    op.drop_index("ix_trials_search", table_name="trials")
    op.drop_table("trials")
    op.execute("DROP FUNCTION trialsieve_join(text[])")
