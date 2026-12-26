"""Lexical retrieval with BM25, in memory, over the same fields as the full-text index.

BM25 scores a trial by the patient's terms it contains, weighting each term by
how rare it is across the corpus (inverse document frequency) and damping
repeated terms and long documents (k1 and b). It is the baseline most TREC
participants started from.

The index is built from the trials table, so it searches exactly what the
PostgreSQL retriever searches. Tokens: lower-cased words, English stop words
removed, Snowball English stems (the stemmer PostgreSQL's ``english``
configuration also uses).
"""

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass

import bm25s
import numpy as np
import Stemmer

from trialsieve.pipeline.lexical import Hit


@dataclass(frozen=True, slots=True)
class Document:
    nct_id: str
    title: str
    conditions: Sequence[str]
    summary: str
    eligibility: str

    def text(self) -> str:
        return "\n".join((self.title, " ".join(self.conditions), self.summary, self.eligibility))


@dataclass(frozen=True, slots=True)
class BM25Config:
    """Anserini's defaults, the usual reference baseline (bm25s defaults to 1.5 and 0.75)."""

    k1: float = 0.9
    b: float = 0.4


class BM25Index:
    """An immutable BM25 index over a fixed list of trials."""

    def __init__(self, documents: Iterable[Document], config: BM25Config = BM25Config()) -> None:
        docs = list(documents)
        if not docs:
            raise ValueError("cannot index an empty corpus")
        self._ids = [doc.nct_id for doc in docs]
        self._position = {nct_id: i for i, nct_id in enumerate(self._ids)}
        # Each trial's place in NCT-id order, to break score ties reproducibly.
        self._id_rank = np.argsort(np.argsort(np.array(self._ids)))
        self._stemmer = Stemmer.Stemmer("english")
        self._model = bm25s.BM25(k1=config.k1, b=config.b)
        self._model.index(self._tokenize([doc.text() for doc in docs]), show_progress=False)

    def __len__(self) -> int:
        return len(self._ids)

    def _tokenize(self, texts: list[str]) -> bm25s.tokenization.Tokenized:
        return bm25s.tokenize(texts, stopwords="en", stemmer=self._stemmer, show_progress=False)

    def search(
        self, patient: str, *, limit: int, restrict_to: Collection[str] | None = None
    ) -> list[Hit]:
        """The ``limit`` best trials with a positive score, best first; ties by NCT id."""
        tokens = _tokens(self._tokenize([patient]))
        if not tokens:
            return []
        scores = np.asarray(self._model.get_scores(tokens), dtype=float)
        if restrict_to is not None:
            mask = np.zeros(len(self._ids), dtype=bool)
            for nct_id in restrict_to:
                position = self._position.get(nct_id)
                if position is not None:
                    mask[position] = True
            scores = np.where(mask, scores, 0.0)
        candidates = np.flatnonzero(scores > 0)
        order = np.lexsort((self._id_rank[candidates], -scores[candidates]))
        ranked = candidates[order[:limit]]
        return [Hit(nct_id=self._ids[i], score=float(scores[i])) for i in ranked]


def _tokens(query: bm25s.tokenization.Tokenized) -> list[str]:
    """The query's tokens as strings, which ``get_scores`` expects."""
    inverse = {index: token for token, index in query.vocab.items()}
    return [inverse[index] for index in query.ids[0] if inverse.get(index)]
