from pathlib import Path

import pytest

from tests.builders import qrels_text
from trialsieve.benchmark.judgments import (
    Grade,
    Judgment,
    judged_pool,
    load_judgments,
    parse_judgments,
)


def test_judgments_are_parsed_with_their_grades() -> None:
    text = qrels_text([("1", "NCT99000001", 2), ("1", "NCT99000002", 1), ("2", "NCT99000001", 0)])

    assert parse_judgments(text + "\n") == [
        Judgment("1", "NCT99000001", Grade.ELIGIBLE),
        Judgment("1", "NCT99000002", Grade.EXCLUDED),
        Judgment("2", "NCT99000001", Grade.NOT_RELEVANT),
    ]


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("1 0 NCT99000001\n", "not 'topic 0 NCT_ID grade'"),
        ("1 Q0 NCT99000001 2\n", "not 'topic 0 NCT_ID grade'"),
        ("1 0 NCT123 2\n", "not 'topic 0 NCT_ID grade'"),
        ("1 0 NCT99000001 3\n", "grades are 0, 1 and 2"),
        ("1 0 NCT99000001 2\n1 0 NCT99000001 1\n", "twice"),
    ],
)
def test_malformed_judgments_are_refused(text: str, problem: str) -> None:
    with pytest.raises(ValueError, match=problem):
        parse_judgments(text)


def test_the_judged_pool_is_every_trial_judged_for_any_topic(tmp_path: Path) -> None:
    rows = [("1", "NCT99000001", 2), ("2", "NCT99000001", 0), ("2", "NCT99000002", 0)]
    (tmp_path / "qrels2021.txt").write_text(qrels_text(rows), encoding="ascii")

    judgments = load_judgments(2021, tmp_path)

    assert judged_pool(judgments) == {"NCT99000001", "NCT99000002"}
    with pytest.raises(ValueError, match="no judgments for 2020"):
        load_judgments(2020, tmp_path)
