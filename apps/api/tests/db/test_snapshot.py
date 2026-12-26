from pathlib import Path

import psycopg
import pytest

from tests.builders import corpus_zip, trial_xml
from trialsieve.benchmark.corpus import iter_trials
from trialsieve.core.db import libpq_url
from trialsieve.ingest import snapshot


def _rows(url: str) -> list[tuple[object, ...]]:
    with psycopg.connect(libpq_url(url)) as connection:
        return connection.execute(
            "SELECT nct_id, conditions, min_age_years, sex, summary, search IS NOT NULL "
            "FROM trials ORDER BY nct_id"
        ).fetchall()


def test_a_snapshot_replaces_the_table_and_rebuilds_the_index(
    empty_db: str, tmp_path: Path
) -> None:
    first = corpus_zip(tmp_path / "a.zip", {"NCT99000001": trial_xml("NCT99000001", "Old")})
    second = corpus_zip(
        tmp_path / "b.zip",
        {
            "NCT99000002": trial_xml(
                "NCT99000002", "New", conditions=("Gout",), minimum_age="6 Months", gender="Male"
            ),
            "NCT99000003": trial_xml("NCT99000003", "Other", summary=""),
        },
    )

    assert snapshot.load_snapshot(iter_trials([first]), empty_db) == 1
    assert snapshot.load_snapshot(iter_trials([second]), empty_db) == 2

    assert _rows(empty_db) == [
        ("NCT99000002", ["Gout"], 0.5, "male", None, True),
        ("NCT99000003", [], 18.0, "all", None, True),
    ]
    with psycopg.connect(libpq_url(empty_db)) as connection:
        index = connection.execute(
            "SELECT indexdef FROM pg_indexes WHERE indexname = 'ix_trials_search'"
        ).fetchone()
    assert index is not None
    assert "gin (search)" in index[0]


def test_a_failed_load_keeps_the_previous_snapshot(empty_db: str, tmp_path: Path) -> None:
    good = corpus_zip(tmp_path / "a.zip", {"NCT99000001": trial_xml("NCT99000001", "Kept")})
    snapshot.load_snapshot(iter_trials([good]), empty_db)
    duplicate = trial_xml("NCT99000005", "Twice")

    with pytest.raises(psycopg.errors.UniqueViolation):
        snapshot.load_snapshot(
            [*iter_trials([corpus_zip(tmp_path / "d.zip", {"NCT99000005": duplicate})])] * 2,
            empty_db,
        )

    assert [row[0] for row in _rows(empty_db)] == ["NCT99000001"]


def test_the_command_loads_the_corpus_folder(
    empty_db: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for part in range(1, 6):
        corpus_zip(
            tmp_path / f"ClinicalTrials.2021-04-27.part{part}.zip",
            {f"NCT9900000{part}": trial_xml(f"NCT9900000{part}", f"Trial {part}")},
            part,
        )

    assert snapshot.main(["--database-url", empty_db, "--corpus-dir", str(tmp_path)]) == 0
    assert "5 trials loaded" in capsys.readouterr().out


def test_missing_corpus_parts_are_an_error_not_a_smaller_corpus(tmp_path: Path) -> None:
    from trialsieve.benchmark.paths import corpus_parts

    with pytest.raises(FileNotFoundError, match=r"download_trec\.py --corpus"):
        corpus_parts(tmp_path)
