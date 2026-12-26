"""Reciprocal rank fusion, worked by hand and checked for its invariants."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from trialsieve.pipeline.fuse import reciprocal_rank_fusion

IDS = st.sampled_from([f"NCT9900000{i}" for i in range(8)])
RANKING = st.lists(IDS, unique=True, max_size=8)


def test_scores_are_the_sum_of_reciprocal_ranks() -> None:
    lexical = ["A", "B", "C"]
    dense = ["C", "A"]

    fused = reciprocal_rank_fusion([lexical, dense], k=60)

    by_id = {f.nct_id: f for f in fused}
    assert by_id["A"].score == pytest.approx(1 / 61 + 1 / 62)
    assert by_id["C"].score == pytest.approx(1 / 63 + 1 / 61)
    assert by_id["B"].score == pytest.approx(1 / 62)
    assert by_id["B"].ranks == (2, None)
    assert [f.nct_id for f in fused] == ["A", "C", "B"]


def test_agreement_beats_a_single_first_place() -> None:
    # X is first for one retriever only; Y is second for both.
    fused = reciprocal_rank_fusion([["X", "Y"], ["Z", "Y", "W", "X"]], k=60)

    assert [f.nct_id for f in fused][:1] == ["Y"]


def test_a_smaller_k_lets_the_top_positions_dominate() -> None:
    rankings = [["X", "Y"], ["Z", "Y", "W", "X"]]

    assert reciprocal_rank_fusion(rankings, k=60)[0].nct_id == "Y"
    assert reciprocal_rank_fusion(rankings, k=0.5)[0].nct_id == "X"


def test_weights_scale_a_rankings_say_and_limit_truncates() -> None:
    rankings = [["A", "B"], ["B", "A"]]

    assert reciprocal_rank_fusion(rankings, weights=[2.0, 1.0])[0].nct_id == "A"
    assert reciprocal_rank_fusion(rankings, weights=[1.0, 2.0])[0].nct_id == "B"
    assert len(reciprocal_rank_fusion(rankings, limit=1)) == 1


def test_ties_go_to_the_better_single_rank_then_the_id() -> None:
    fused = reciprocal_rank_fusion([["B", "A"], ["A", "B"]])

    assert [f.nct_id for f in fused] == ["A", "B"]


@pytest.mark.parametrize(
    ("kwargs", "problem"),
    [
        ({"k": 0}, "k must be positive"),
        ({"weights": [1.0]}, "one weight per ranking"),
        ({"weights": [1.0, -1.0]}, "cannot be negative"),
    ],
)
def test_invalid_arguments_are_refused(kwargs: dict[str, object], problem: str) -> None:
    with pytest.raises(ValueError, match=problem):
        reciprocal_rank_fusion([["A"], ["B"]], **kwargs)  # type: ignore[arg-type]


def test_a_ranking_that_lists_a_trial_twice_is_refused() -> None:
    with pytest.raises(ValueError, match="twice"):
        reciprocal_rank_fusion([["A", "A"]])


@given(st.lists(RANKING, min_size=1, max_size=4))
def test_the_result_is_the_union_and_ignores_the_order_of_the_inputs(
    rankings: list[list[str]],
) -> None:
    forward = reciprocal_rank_fusion(rankings)
    backward = reciprocal_rank_fusion(list(reversed(rankings)))

    assert {f.nct_id for f in forward} == {i for ranking in rankings for i in ranking}
    assert [f.nct_id for f in forward] == [f.nct_id for f in backward]


@given(RANKING)
def test_one_ranking_comes_back_unchanged(ranking: list[str]) -> None:
    assert [f.nct_id for f in reciprocal_rank_fusion([ranking])] == ranking


@given(RANKING, RANKING)
def test_a_trial_ahead_in_every_ranking_stays_ahead(first: list[str], second: list[str]) -> None:
    fused = [f.nct_id for f in reciprocal_rank_fusion([first, second])]
    for a in fused:
        for b in fused:
            ahead_everywhere = all(
                a in ranking and (b not in ranking or ranking.index(a) < ranking.index(b))
                for ranking in (first, second)
                if a in ranking or b in ranking
            )
            if a != b and ahead_everywhere:
                assert fused.index(a) < fused.index(b)
