"""The trials table.

``search`` is a generated ``tsvector``: title and conditions weigh most (A), the
summary next (B), the eligibility text least (C). PostgreSQL refuses
``array_to_string`` in a generated column because it is only STABLE (it accepts any
array type, and some element types print differently under different settings).
For ``text[]`` the result cannot change, so the migration wraps it in an
IMMUTABLE SQL function, ``trialsieve_join``.
"""

from datetime import datetime

from sqlalchemy import CheckConstraint, Computed, DateTime, Index, Numeric, Text, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from trialsieve.core.db import Base

SEARCH_EXPRESSION = (
    "setweight(to_tsvector('english'::regconfig, title), 'A'::\"char\") || "
    "setweight(to_tsvector('english'::regconfig, trialsieve_join(conditions)), 'A'::\"char\") || "
    "setweight(to_tsvector('english'::regconfig, COALESCE(summary, ''::text)), 'B'::\"char\") || "
    "setweight(to_tsvector('english'::regconfig, eligibility), 'C'::\"char\")"
)


class TrialRow(Base):
    __tablename__ = "trials"
    __table_args__ = (
        CheckConstraint("sex IN ('all', 'female', 'male')", name="sex"),
        Index("ix_trials_search", "search", postgresql_using="gin"),
    )

    nct_id: Mapped[str] = mapped_column(Text, primary_key=True)
    content_hash: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    conditions: Mapped[list[str]] = mapped_column(ARRAY(Text))
    status: Mapped[str] = mapped_column(Text)
    phase: Mapped[str | None] = mapped_column(Text)
    min_age_years: Mapped[float | None] = mapped_column(Numeric(asdecimal=False))
    max_age_years: Mapped[float | None] = mapped_column(Numeric(asdecimal=False))
    sex: Mapped[str] = mapped_column(Text)
    locations: Mapped[list[object]] = mapped_column(JSONB, server_default="[]")
    summary: Mapped[str | None] = mapped_column(Text)
    eligibility: Mapped[str] = mapped_column(Text)
    search: Mapped[str] = mapped_column(TSVECTOR, Computed(SEARCH_EXPRESSION, persisted=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
