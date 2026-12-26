"""The track's measures, computed with ``ir_measures`` (``trec_eval`` underneath).

From the TREC 2022 Clinical Trials overview (Evaluation section): "for NDCG, an
Eligible trial was given a score of 2, an Excluded trial was given a score of 1,
and a Not Relevant trial was given a score of 0. For all other metrics, Eligible is
treated as relevant and Excluded is combined with Not Relevant." The four primary
measures were NDCG@10, P@10, RPrec and MRR.

Three more are reported because they explain the official ones:

- ``Judged@10``: the share of the top ten that has any judgment. Pools were built
  from the 2021 and 2022 submissions (depth 40 in 2022), so a new system retrieves
  trials nobody judged, and every measure counts them as not relevant. A low
  judged share means the score is a lower bound.
- ``R(rel=2)@200`` and ``R(rel=2)@1000``: recall of eligible trials at the depth
  the reranker sees and at the depth of a run. Later stages can only reorder what
  retrieval found.

Scores are averaged over every judged topic; a topic the run returned nothing for
scores zero (``trec_eval -c``). Without that, a run that fails on hard topics
would look better than one that tries.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

import ir_measures
from ir_measures import RR, Judged, P, R, Rprec, nDCG

from trialsieve.benchmark.judgments import Judgment

OFFICIAL = {
    "ndcg@10": nDCG @ 10,
    "p@10": P(rel=2) @ 10,
    "rprec": Rprec(rel=2),
    "mrr": RR(rel=2),
}
DIAGNOSTIC = {
    "judged@10": Judged @ 10,
    "recall@200": R(rel=2) @ 200,
    "recall@1000": R(rel=2) @ 1000,
}
MEASURES = {**OFFICIAL, **DIAGNOSTIC}

Run = Mapping[str, Sequence[str]]
"""Topic number to NCT ids, best first."""


@dataclass(frozen=True)
class Scores:
    mean: dict[str, float]
    per_topic: dict[str, dict[str, float]]


def evaluate(run: Run, judgments: Iterable[Judgment]) -> Scores:
    """Score a run against the judgments, over every judged topic."""
    qrels = [ir_measures.Qrel(j.topic, j.nct_id, int(j.grade)) for j in judgments]
    topics = sorted({qrel.query_id for qrel in qrels}, key=_topic_order)
    scored = [
        ir_measures.ScoredDoc(topic, nct_id, float(len(ranked) - rank))
        for topic, ranked in run.items()
        for rank, nct_id in enumerate(ranked)
    ]
    _check_ranked(run)

    per_topic = {topic: dict.fromkeys(MEASURES, 0.0) for topic in topics}
    names = {measure: name for name, measure in MEASURES.items()}
    for metric in ir_measures.iter_calc(list(MEASURES.values()), qrels, scored):
        if metric.query_id in per_topic:
            per_topic[metric.query_id][names[metric.measure]] = float(metric.value)
    mean = {
        name: sum(scores[name] for scores in per_topic.values()) / len(per_topic)
        for name in MEASURES
    }
    return Scores(mean=mean, per_topic=per_topic)


def _check_ranked(run: Run) -> None:
    for topic, ranked in run.items():
        if len(set(ranked)) != len(ranked):
            raise ValueError(f"topic {topic} lists a trial twice")


def _topic_order(topic: str) -> tuple[int, str]:
    return (int(topic), topic) if topic.isdigit() else (1 << 30, topic)
