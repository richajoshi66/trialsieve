"""Reciprocal rank fusion: one ranking from several, using positions only.

    score(trial) = sum over rankings r of  weight_r / (k + rank_r(trial))

with ranks counted from 1, and a ranking that does not contain the trial adding
nothing. Lexical and dense scores live on different scales (a BM25 score of 14
and a cosine of 0.8 cannot be added), so fusion ignores them and uses where each
retriever put the trial. A trial both retrievers rank well beats one that only
one retriever ranks first. ``k`` sets how much the very top positions dominate:
60 in the original paper (Cormack, Clarke and Buettcher, 2009), 20 in TrialGPT;
this project chooses it on the 2021 topics.

A pure function: no database, no model, no clock (``check_architecture.py``:
``scoring-is-pure``).
"""

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Fused:
    nct_id: str
    score: float
    ranks: tuple[int | None, ...]
    """The trial's 1-based rank in each input ranking, ``None`` where it was absent."""


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[str]],
    *,
    k: float = 60.0,
    weights: Sequence[float] | None = None,
    limit: int | None = None,
) -> list[Fused]:
    """Fuse rankings (NCT ids, best first) into one, best first.

    Ties are broken by the best rank the trial reached in any input, then by NCT
    id, so the result never depends on dictionary order.
    """
    if k <= 0:
        raise ValueError("k must be positive")
    weights = [1.0] * len(rankings) if weights is None else list(weights)
    if len(weights) != len(rankings):
        raise ValueError("one weight per ranking")
    if any(weight < 0 for weight in weights):
        raise ValueError("weights cannot be negative")

    positions: dict[str, list[int | None]] = {}
    for index, ranking in enumerate(rankings):
        if len(set(ranking)) != len(ranking):
            raise ValueError(f"ranking {index} lists a trial twice")
        for rank, nct_id in enumerate(ranking, start=1):
            positions.setdefault(nct_id, [None] * len(rankings))[index] = rank

    fused = [
        Fused(
            nct_id=nct_id,
            score=sum(
                weight / (k + rank)
                for weight, rank in zip(weights, ranks, strict=True)
                if rank is not None
            ),
            ranks=tuple(ranks),
        )
        for nct_id, ranks in positions.items()
    ]
    fused.sort(key=lambda f: (-f.score, min(r for r in f.ranks if r is not None), f.nct_id))
    return fused if limit is None else fused[:limit]
