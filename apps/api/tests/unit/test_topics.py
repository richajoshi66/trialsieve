from pathlib import Path

import pytest

from tests.builders import topics_xml
from trialsieve.benchmark.topics import load_topics, parse_topics


def test_topics_keep_their_number_and_their_line_breaks() -> None:
    xml = topics_xml(2022, {"1": "A 32-year-old woman.", "2": "Labs:\nGlucose 95 mg/dl"})

    topics = parse_topics(xml, 2022)

    assert [(t.year, t.number) for t in topics] == [(2022, "1"), (2022, "2")]
    assert topics[1].text == "Labs:\nGlucose 95 mg/dl"


@pytest.mark.parametrize(
    "xml",
    [
        b'<topics><topic number="1">a</topic><topic number="1">b</topic></topics>',
        b'<topics><topic number="1"></topic></topics>',
        b"<topics><topic>text</topic></topics>",
    ],
)
def test_malformed_topic_files_are_refused(xml: bytes) -> None:
    with pytest.raises(ValueError, match=r"duplicate|no number"):
        parse_topics(xml, 2021)


def test_loading_checks_the_published_topic_count(tmp_path: Path) -> None:
    (tmp_path / "topics2022.xml").write_bytes(
        topics_xml(2022, {str(n): f"patient {n}" for n in range(1, 51)})
    )
    (tmp_path / "topics2021.xml").write_bytes(topics_xml(2021, {"1": "only one"}))

    assert len(load_topics(2022, tmp_path)) == 50
    with pytest.raises(ValueError, match="expected 75"):
        load_topics(2021, tmp_path)
    with pytest.raises(ValueError, match="no topics for 2023"):
        load_topics(2023, tmp_path)
