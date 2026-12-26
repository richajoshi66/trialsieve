from pathlib import Path

import pytest

from tests.builders import corpus_zip, trial_xml
from trialsieve.benchmark.corpus import iter_trials, normalise_text, parse_age, parse_trial


def test_a_record_is_parsed_into_the_fields_the_pipeline_uses() -> None:
    trial = parse_trial(
        trial_xml(
            "NCT99000001",
            "Drug A for Condition X",
            conditions=("Condition X", "Condition Y"),
            summary="A short summary.",
            criteria="Inclusion Criteria:\r\n\r\n  -  aged 40 to 80\r\n\r\nExclusion Criteria:\r\n"
            "\r\n  -  pregnancy\r\n",
            gender="Female",
            minimum_age="40 Years",
            maximum_age="80 Years",
            phase="Phase 1/Phase 2",
            status="Completed",
        )
    )

    assert trial.nct_id == "NCT99000001"
    assert trial.title == "Drug A for Condition X"
    assert trial.conditions == ("Condition X", "Condition Y")
    assert trial.status == "Completed"
    assert trial.phase == "Phase 1/Phase 2"
    assert (trial.min_age_years, trial.max_age_years) == (40.0, 80.0)
    assert trial.sex == "female"
    assert trial.summary == "A short summary."
    assert trial.eligibility == (
        "Inclusion Criteria:\n\n-  aged 40 to 80\n\nExclusion Criteria:\n\n-  pregnancy"
    )


def test_missing_optional_fields_take_safe_defaults() -> None:
    trial = parse_trial(
        trial_xml(
            "NCT99000002",
            "",
            official_title="The Official Title",
            criteria=None,
            gender=None,
            minimum_age=None,
            maximum_age="N/A",
            phase="N/A",
            status=None,
        )
    )

    assert trial.title == "The Official Title"
    assert trial.eligibility == ""
    assert trial.sex == "all"
    assert (trial.min_age_years, trial.max_age_years) == (None, None)
    assert trial.phase is None
    assert trial.status == "Unknown status"


@pytest.mark.parametrize(
    ("text", "years"),
    [
        ("18 Years", 18.0),
        ("6 Months", 0.5),
        ("1 Year", 1.0),
        ("26 Weeks", 0.4983),
        ("28 Days", 0.0767),
        ("N/A", None),
        ("", None),
        (None, None),
        ("eighteen", None),
    ],
)
def test_ages_are_converted_to_years(text: str | None, years: float | None) -> None:
    assert parse_age(text) == years


def test_hard_wrapped_text_keeps_its_paragraphs_but_not_its_indentation() -> None:
    wrapped = "\n      First line&\r\n      continues.\r\n\r\n\r\n      - a point\r\n    "

    assert normalise_text(wrapped) == "First line&\ncontinues.\n\n- a point"
    assert normalise_text(None) == ""


def test_the_content_hash_changes_only_when_a_used_field_changes() -> None:
    base = parse_trial(trial_xml("NCT99000003", "Title", summary="Same."))
    same = parse_trial(trial_xml("NCT99000003", "Title", summary="Same."))
    changed = parse_trial(trial_xml("NCT99000003", "Title", summary="Different."))

    assert base.content_hash == same.content_hash
    assert base.content_hash != changed.content_hash


@pytest.mark.parametrize(
    "body",
    [
        b"<clinical_study><id_info><nct_id>NCT123</nct_id></id_info></clinical_study>",
        b"<study><id_info><nct_id>NCT99000004</nct_id></id_info></study>",
    ],
)
def test_a_record_without_a_valid_id_or_root_is_refused(body: bytes) -> None:
    with pytest.raises(ValueError, match=r"NCT id|clinical_study"):
        parse_trial(body)


def test_trials_are_read_from_every_zip_skipping_folders(tmp_path: Path) -> None:
    first = corpus_zip(
        tmp_path / "part1.zip",
        {
            "NCT99000010": trial_xml("NCT99000010", "A"),
            "NCT99000011": trial_xml("NCT99000011", "B"),
        },
    )
    second = corpus_zip(tmp_path / "part2.zip", {"NCT99100012": trial_xml("NCT99100012", "C")}, 2)

    trials = list(iter_trials([first, second]))

    assert [trial.nct_id for trial in trials] == ["NCT99000010", "NCT99000011", "NCT99100012"]
