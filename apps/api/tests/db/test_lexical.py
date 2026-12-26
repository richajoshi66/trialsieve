"""Full-text retrieval against real PostgreSQL, on a small synthetic corpus."""

from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncConnection

from tests.builders import corpus_zip, trial_xml
from trialsieve.benchmark.corpus import iter_trials
from trialsieve.ingest.snapshot import load_snapshot
from trialsieve.pipeline.lexical import LexicalConfig, search

RECORDS = {
    "NCT99000001": trial_xml(
        "NCT99000001",
        "Radiation for Anaplastic Astrocytoma",
        conditions=("Anaplastic Astrocytoma",),
        summary="Radiotherapy for spinal astrocytoma.",
        criteria="Inclusion Criteria:\r\n  -  astrocytoma of the spine\r\n",
    ),
    "NCT99000002": trial_xml(
        "NCT99000002",
        "Chronic Pain Registry",
        conditions=("Chronic Pain",),
        summary="Patients with a history of chronic pain.",
        criteria="Inclusion Criteria:\r\n  -  history of chronic pain\r\n",
    ),
    "NCT99000003": trial_xml(
        "NCT99000003",
        "Knee Osteoarthritis",
        conditions=("Osteoarthritis, Knee",),
        summary="Injections for knee osteoarthritis.",
        criteria="Inclusion Criteria:\r\n  -  knee pain\r\n",
    ),
}
PATIENT = "A 45-year-old man with an anaplastic astrocytoma of the spine and chronic pain."


@pytest.fixture
def loaded(empty_db: str, tmp_path: Path) -> str:
    load_snapshot(iter_trials([corpus_zip(tmp_path / "part1.zip", RECORDS)]), empty_db)
    return empty_db


@pytest.mark.usefixtures("loaded")
async def test_the_trial_matching_the_patients_diagnosis_ranks_first(
    connection: AsyncConnection,
) -> None:
    hits = await search(connection, PATIENT, limit=10)

    assert [hit.nct_id for hit in hits][:2] == ["NCT99000001", "NCT99000002"]
    assert hits[0].score > hits[1].score > 0


@pytest.mark.usefixtures("loaded")
async def test_any_shared_word_is_enough_to_be_retrieved(connection: AsyncConnection) -> None:
    hits = await search(connection, "knee", limit=10)

    assert [hit.nct_id for hit in hits] == ["NCT99000003"]


@pytest.mark.usefixtures("loaded")
async def test_a_query_of_stop_words_retrieves_nothing(connection: AsyncConnection) -> None:
    assert await search(connection, "the of and with", limit=10) == []


@pytest.mark.usefixtures("loaded")
async def test_the_search_can_be_restricted_to_a_candidate_set(connection: AsyncConnection) -> None:
    hits = await search(connection, PATIENT, limit=10, restrict_to={"NCT99000002", "NCT00000000"})

    assert [hit.nct_id for hit in hits] == ["NCT99000002"]


@pytest.mark.usefixtures("loaded")
async def test_cover_density_ranking_is_available_and_the_limit_holds(
    connection: AsyncConnection,
) -> None:
    # Which trial wins differs between the two ranking functions (here cover density
    # prefers the chronic-pain trial); the choice is made on 2021, not assumed.
    hits = await search(connection, PATIENT, limit=1, config=LexicalConfig(rank="ts_rank_cd"))

    assert len(hits) == 1
    assert hits[0].nct_id in RECORDS
    assert hits[0].score > 0


@pytest.mark.usefixtures("loaded")
async def test_quotes_and_symbols_in_a_patient_description_are_safe(
    connection: AsyncConnection,
) -> None:
    hits = await search(connection, "O'Brien's knee & 'pain' | !(x) s/p 9.1%", limit=10)

    assert "NCT99000003" in [hit.nct_id for hit in hits]
