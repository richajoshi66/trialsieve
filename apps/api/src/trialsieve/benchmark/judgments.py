"""The official relevance judgments ("qrels"): the answers the evaluation scores against.

Each line is ``topic 0 NCT_ID grade``. Grades, from the track pages: 0 is not
relevant, 1 is excluded (the patient has the targeted condition but an exclusion
criterion rules them out), 2 is eligible.

Only ``trialsieve.benchmark`` and the evaluation runner may import this module
(``judgments-stay-in-evaluation``).
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path

from trialsieve.benchmark.paths import YEARS, data_dir

_NCT_ID = re.compile(r"NCT\d{8}")


class Grade(IntEnum):
    NOT_RELEVANT = 0
    EXCLUDED = 1
    ELIGIBLE = 2


@dataclass(frozen=True, slots=True)
class Judgment:
    topic: str
    nct_id: str
    grade: Grade


def parse_judgments(text: str) -> list[Judgment]:
    """Parse a qrels file strictly: four fields, a known grade, one judgment per pair."""
    judgments = []
    seen: set[tuple[str, str]] = set()
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        fields = line.split()
        if len(fields) != 4 or fields[1] != "0" or not _NCT_ID.fullmatch(fields[2]):
            raise ValueError(f"line {number} is not 'topic 0 NCT_ID grade'")
        topic, _, nct_id, grade = fields
        if grade not in {"0", "1", "2"}:
            raise ValueError(f"line {number} has grade {grade!r}; grades are 0, 1 and 2")
        if (topic, nct_id) in seen:
            raise ValueError(f"line {number} judges {nct_id} for topic {topic} twice")
        seen.add((topic, nct_id))
        judgments.append(Judgment(topic, nct_id, Grade(int(grade))))
    return judgments


def load_judgments(year: int, folder: Path | None = None) -> list[Judgment]:
    if year not in YEARS:
        raise ValueError(f"no judgments for {year}; the benchmark has {YEARS}")
    path = (folder or data_dir()) / f"qrels{year}.txt"
    return parse_judgments(path.read_text(encoding="ascii"))


def judged_pool(judgments: Iterable[Judgment]) -> frozenset[str]:
    """Every trial judged for any topic of the year: the candidate set TrialGPT searched.

    Searching only these inflates scores (everything retrieved has a judgment), so
    results on this scope are reported apart from full-corpus results.
    """
    return frozenset(judgment.nct_id for judgment in judgments)
