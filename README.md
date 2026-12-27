# TrialSieve

Clinical trial matching that explains itself criterion by criterion, scored against the official relevance judgments of the TREC Clinical Trials tracks.

> Decision support for professionals, not medical advice. Synthetic patients only: never enter real patient information.

**Status: milestone 1, lexical baseline measured.** The benchmark loader, the measures, two lexical retrievers and the evaluation harness are built, tested and run on both years; CI rescores every committed run against the official judgments. Dense retrieval, reranking and the criterion-by-criterion verdicts are not built yet.

| Headline metric | Result | How it is measured |
|---|---|---|
| NDCG@10, TREC CT 2022, full corpus | 0.2809 (BM25 alone, the lexical baseline) | `python -m evals.trec run lexical-bm25 --year 2022 --scope full`, protocol in [docs/EVALS.md](docs/EVALS.md) |

The headline is the held-out year: the choice of BM25 over PostgreSQL full-text search was made on 2021 alone ([decision record 4](docs/adr/0004-bm25-is-the-lexical-half.md)). It is a first stage only, below the sixth-best team at TREC 2022 (0.4530) and the best run (0.6125); the comparison and every other score are in [docs/EVALS.md](docs/EVALS.md).

## How it is evaluated

Every configuration is a file in `apps/api/evals/configs/`. A run writes its ranked lists and its scores, both committed, and CI rescores every committed run against the official judgments on each pull request. Choices are made on the 2021 topics only; 2022 is the held-out test. Full-corpus results (comparable with the track's participants) and judged-pool results (TrialGPT's setting) are reported apart. Details in [docs/EVALS.md](docs/EVALS.md); data sources and terms in [docs/DATA.md](docs/DATA.md).

## Run it locally

From `apps/api`, with [uv](https://docs.astral.sh/uv/):

```bash
uv sync
uv run pytest
uv run python scripts/download_trec.py && uv run python -m evals.trec check
```

The full set of commands, and the rules every change must pass, are in [AGENTS.md](AGENTS.md).
