"""Lexical retrieval with PostgreSQL full-text search.

The patient description is turned into the same lexemes the index holds
(``to_tsvector('english', ...)``: stop words dropped, words stemmed), and the
lexemes are OR-ed into one query. A plain ``plainto_tsquery`` would AND them, and
no trial contains every word of a ten-sentence patient note.

Ranking is ``ts_rank`` over the weighted vector (title and conditions A, summary B,
eligibility C). ``ts_rank`` has no inverse document frequency: a common word such
as "history" counts as much as a rare diagnosis. That is the main reason it can
trail BM25, which the evaluation measures (``trialsieve.pipeline.bm25``).
"""

from collections.abc import Collection
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncConnection

RankFunction = Literal["ts_rank", "ts_rank_cd"]


@dataclass(frozen=True, slots=True)
class Hit:
    nct_id: str
    score: float


@dataclass(frozen=True, slots=True)
class LexicalConfig:
    """``normalization`` is ts_rank's bit mask; 1 divides by 1 + log(document length)."""

    rank: RankFunction = "ts_rank"
    normalization: int = 1


_QUERY = """
WITH query AS (
  SELECT array_to_string(array_agg(quote_literal(lexeme)), ' | ')::tsquery AS q
  FROM unnest(tsvector_to_array(to_tsvector('english', :patient))) AS lexeme
)
SELECT t.nct_id, {rank}(t.search, query.q, :normalization) AS score
FROM trials AS t, query
WHERE t.search @@ query.q {restrict}
ORDER BY score DESC, t.nct_id
LIMIT :limit
"""


def _statement(config: LexicalConfig, restricted: bool) -> str:
    return _QUERY.format(
        rank=config.rank, restrict="AND t.nct_id = ANY(:restrict)" if restricted else ""
    )


async def search(
    connection: AsyncConnection,
    patient: str,
    *,
    limit: int,
    config: LexicalConfig = LexicalConfig(),
    restrict_to: Collection[str] | None = None,
) -> list[Hit]:
    """The ``limit`` best-ranked trials for a patient description, best first.

    ``restrict_to`` limits the search to those NCT ids; the evaluation uses it for
    the judged-pool scope. Ties are broken by NCT id, so a run is reproducible.
    """
    statement = text(_statement(config, restrict_to is not None))
    parameters: dict[str, object] = {
        "patient": patient,
        "normalization": config.normalization,
        "limit": limit,
    }
    if restrict_to is not None:
        statement = statement.bindparams(bindparam("restrict"))
        parameters["restrict"] = list(restrict_to)
    result = await connection.execute(statement, parameters)
    return [Hit(nct_id=row.nct_id, score=float(row.score)) for row in result]
