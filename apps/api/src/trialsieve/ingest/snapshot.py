"""Load a whole corpus snapshot into the trials table, replacing what is there.

From ``apps/api``, for the benchmark (about 375,000 trials; needs the corpus zips)::

    uv run python -m trialsieve.ingest.snapshot --database-url postgresql://...trialsieve_bench

The load streams parsed trials into ``COPY``; the full-text index is dropped first
and built once at the end, which is several times faster than maintaining it row
by row. The live index is kept fresh by an incremental sync instead (a later
milestone); this is for the fixed evaluation snapshot.
"""

import argparse
import logging
import time
from collections.abc import Iterable
from pathlib import Path

import psycopg

from trialsieve.benchmark.corpus import Trial, iter_trials
from trialsieve.benchmark.paths import corpus_parts
from trialsieve.core.db import libpq_url
from trialsieve.core.logs import configure_logging
from trialsieve.core.settings import Settings

logger = logging.getLogger(__name__)

COLUMNS = (
    "nct_id",
    "content_hash",
    "title",
    "conditions",
    "status",
    "phase",
    "min_age_years",
    "max_age_years",
    "sex",
    "summary",
    "eligibility",
)
INDEX = "CREATE INDEX ix_trials_search ON trials USING gin (search)"


def _row(trial: Trial) -> tuple[object, ...]:
    return (
        trial.nct_id,
        trial.content_hash,
        trial.title,
        list(trial.conditions),
        trial.status,
        trial.phase,
        trial.min_age_years,
        trial.max_age_years,
        trial.sex,
        trial.summary or None,
        trial.eligibility,
    )


def load_snapshot(trials: Iterable[Trial], url: str, *, progress_every: int = 25_000) -> int:
    """Replace every trial with ``trials``. Returns how many were loaded.

    One transaction: a failed load leaves the previous snapshot in place.
    Duplicate NCT ids are an error (the primary key refuses them).
    """
    started = time.monotonic()
    count = 0
    with psycopg.connect(libpq_url(url)) as connection:
        with connection.cursor() as cursor:
            cursor.execute("DROP INDEX IF EXISTS ix_trials_search")
            cursor.execute("TRUNCATE trials")
            columns = ", ".join(COLUMNS)
            with cursor.copy(f"COPY trials ({columns}) FROM STDIN") as copy:
                for trial in trials:
                    copy.write_row(_row(trial))
                    count += 1
                    if count % progress_every == 0:
                        logger.info("trials copied", extra={"trials": count})
            logger.info("building the full-text index", extra={"trials": count})
            cursor.execute(INDEX)
        connection.commit()
    # ANALYZE outside the transaction, so the planner sees the new table at once.
    with psycopg.connect(libpq_url(url), autocommit=True) as connection:
        connection.execute("ANALYZE trials")
    logger.info(
        "snapshot loaded",
        extra={"trials": count, "seconds": round(time.monotonic() - started, 1)},
    )
    return count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load the benchmark corpus snapshot")
    parser.add_argument(
        "--database-url",
        help="target database (default: TRIALSIEVE_BENCH_DATABASE_URL)",
    )
    parser.add_argument("--corpus-dir", type=Path, default=None)
    args = parser.parse_args(argv)
    settings = Settings()
    configure_logging(settings.log_level)
    url = args.database_url or (
        settings.bench_database_url.get_secret_value() if settings.bench_database_url else None
    )
    if url is None:
        parser.error("pass --database-url or set TRIALSIEVE_BENCH_DATABASE_URL")
    count = load_snapshot(iter_trials(corpus_parts(args.corpus_dir)), url)
    print(f"{count:,} trials loaded")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
