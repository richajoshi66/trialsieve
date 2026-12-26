"""The measures match the track's definitions, worked by hand."""

import math

import pytest

from trialsieve.benchmark.judgments import Grade, Judgment
from trialsieve.benchmark.metrics import evaluate

E, X, N = Grade.ELIGIBLE, Grade.EXCLUDED, Grade.NOT_RELEVANT


def _judgments(topic: str, grades: dict[str, Grade]) -> list[Judgment]:
    return [Judgment(topic, nct_id, grade) for nct_id, grade in grades.items()]


def test_ndcg_uses_linear_gains_two_for_eligible_and_one_for_excluded() -> None:
    # Judged: a and d eligible (gain 2), b excluded (gain 1), c not relevant.
    judgments = _judgments("1", {"a": E, "b": X, "c": N, "d": E})
    run = {"1": ["b", "unjudged", "a"]}

    # DCG = sum of gain / log2(rank + 1) over the ranking we returned.
    dcg = 1 / math.log2(2) + 0 / math.log2(3) + 2 / math.log2(4)
    # The ideal ranking puts both eligible trials first, then the excluded one.
    ideal = 2 / math.log2(2) + 2 / math.log2(3) + 1 / math.log2(4)

    assert evaluate(run, judgments).mean["ndcg@10"] == pytest.approx(dcg / ideal)


def test_precision_rprec_and_mrr_count_only_eligible_trials() -> None:
    judgments = _judgments("1", {"a": E, "b": X, "c": N, "d": E})
    run = {"1": ["b", "c", "a", "d"]}

    scores = evaluate(run, judgments).mean

    assert scores["p@10"] == pytest.approx(2 / 10)  # excluded b does not count
    assert scores["rprec"] == pytest.approx(0.0)  # R = 2; the top two hold no eligible trial
    assert scores["mrr"] == pytest.approx(1 / 3)  # first eligible trial at rank 3


def test_judged_share_counts_any_judgment_and_recall_counts_eligible_found() -> None:
    judgments = _judgments("1", {"a": E, "b": X, "c": N, "d": E})
    run = {"1": ["a", "x1", "x2", "x3", "b"]}

    scores = evaluate(run, judgments).mean

    assert scores["judged@10"] == pytest.approx(2 / 5)
    assert scores["recall@1000"] == pytest.approx(1 / 2)


def test_a_topic_the_run_did_not_answer_scores_zero_in_the_average() -> None:
    judgments = _judgments("1", {"a": E}) + _judgments("2", {"b": E})
    run = {"1": ["a"]}

    scores = evaluate(run, judgments)

    assert scores.per_topic["1"]["ndcg@10"] == pytest.approx(1.0)
    assert scores.per_topic["2"]["ndcg@10"] == 0.0
    assert scores.mean["ndcg@10"] == pytest.approx(0.5)


def test_topics_outside_the_judgments_are_ignored_and_order_is_numeric() -> None:
    judgments = _judgments("10", {"a": E}) + _judgments("9", {"b": E})
    run = {"9": ["b"], "10": ["a"], "99": ["z"]}

    scores = evaluate(run, judgments)

    assert list(scores.per_topic) == ["9", "10"]


def test_a_run_that_lists_a_trial_twice_is_refused() -> None:
    with pytest.raises(ValueError, match="twice"):
        evaluate({"1": ["a", "a"]}, _judgments("1", {"a": E}))
