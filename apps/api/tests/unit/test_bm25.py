import pytest

from trialsieve.pipeline.bm25 import BM25Index, Document


def _doc(nct_id: str, title: str, eligibility: str = "") -> Document:
    return Document(nct_id, title, (), "", eligibility)


def test_rare_terms_outweigh_common_ones() -> None:
    index = BM25Index(
        [
            _doc("NCT99000001", "Patient history study", "patient history patient history"),
            _doc("NCT99000002", "Astrocytoma radiation", "patient"),
            _doc("NCT99000003", "Patient registry", "history"),
        ]
    )

    hits = index.search("patient with a history of astrocytoma", limit=3)

    assert hits[0].nct_id == "NCT99000002"


def test_only_trials_sharing_a_term_are_returned_best_first_up_to_the_limit() -> None:
    index = BM25Index(
        [_doc(f"NCT9900000{i}", t) for i, t in enumerate(["knee", "knee pain", "eye"])]
    )

    hits = index.search("knee pain", limit=5)

    assert [hit.nct_id for hit in hits] == ["NCT99000001", "NCT99000000"]
    assert hits[0].score > hits[1].score
    assert len(index.search("knee", limit=1)) == 1


def test_equal_scores_are_ordered_by_nct_id() -> None:
    index = BM25Index([_doc("NCT99000009", "gout"), _doc("NCT99000001", "gout")])

    assert [hit.nct_id for hit in index.search("gout", limit=2)] == ["NCT99000001", "NCT99000009"]


def test_the_search_can_be_restricted_to_a_candidate_set() -> None:
    index = BM25Index([_doc("NCT99000001", "gout"), _doc("NCT99000002", "gout flare")])

    hits = index.search("gout", limit=5, restrict_to={"NCT99000001", "NCT00000000"})

    assert [hit.nct_id for hit in hits] == ["NCT99000001"]


def test_a_query_of_stop_words_finds_nothing_and_an_empty_corpus_is_refused() -> None:
    assert BM25Index([_doc("NCT99000001", "gout")]).search("the of and", limit=5) == []
    assert len(BM25Index([_doc("NCT99000001", "gout")])) == 1
    with pytest.raises(ValueError, match="empty"):
        BM25Index([])
