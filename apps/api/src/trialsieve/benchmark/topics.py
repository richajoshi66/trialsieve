"""Topics: synthetic patient descriptions, 75 for 2021 and 50 for 2022.

The file is ``<topics task="..."><topic number="1">text</topic>...</topics>``.
"""

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from trialsieve.benchmark.paths import YEARS, data_dir

EXPECTED_COUNTS = {2021: 75, 2022: 50}


@dataclass(frozen=True, slots=True)
class Topic:
    year: int
    number: str
    text: str


def parse_topics(xml: bytes, year: int) -> list[Topic]:
    """Parse a topics file. The text keeps its line breaks (some topics list lab values)."""
    root = ET.fromstring(xml)  # noqa: S314 - a pinned, hash-verified file from the track
    topics = []
    for element in root.iter("topic"):
        number = element.get("number")
        text = (element.text or "").strip()
        if not number or not text:
            raise ValueError(f"a {year} topic has no number or no text")
        topics.append(Topic(year, number, text))
    numbers = [topic.number for topic in topics]
    if len(set(numbers)) != len(numbers):
        raise ValueError(f"duplicate topic numbers in {year}")
    return topics


def load_topics(year: int, folder: Path | None = None) -> list[Topic]:
    if year not in YEARS:
        raise ValueError(f"no topics for {year}; the benchmark has {YEARS}")
    topics = parse_topics(((folder or data_dir()) / f"topics{year}.xml").read_bytes(), year)
    if len(topics) != EXPECTED_COUNTS[year]:
        raise ValueError(f"{year} has {len(topics)} topics, expected {EXPECTED_COUNTS[year]}")
    return topics
