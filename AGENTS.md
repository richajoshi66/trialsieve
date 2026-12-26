# Working in this repository

Rules for anyone changing this code, human or AI assistant. Every rule names the check that enforces it. A rule without a check is only a wish: add the check first, then the rule.

The design, written before the build, is in [docs/BLUEPRINT.md](docs/BLUEPRINT.md). What is measured and the protocol that governs it are in [docs/EVALS.md](docs/EVALS.md); the data and its terms in [docs/DATA.md](docs/DATA.md). Decisions that rejected a reasonable alternative are in [docs/adr/](docs/adr/).

## Layout

```text
apps/api/
├── src/trialsieve/
│   ├── benchmark/   # TREC topics, the corpus parser, the judgments (rule 7), the measures
│   ├── core/        # settings, database engines, errors, correlation ids, logs. Depends on
│   │                # nothing else here
│   ├── features/    # vertical slices (router, schemas, service); each exposes __all__
│   ├── ingest/      # snapshot.py: load a corpus snapshot into the trials table
│   ├── pipeline/    # the matching stages: lexical.py (PostgreSQL full-text), bm25.py,
│   │                # fuse.py (reciprocal rank fusion, pure: rule 17)
│   ├── store/       # the tables in code (rule 13)
│   └── main.py      # application factory
├── evals/
│   ├── trec.py      # run a configuration, score it, rescore committed runs (rule 14)
│   ├── configs/     # one TOML file per pipeline configuration
│   ├── runs/        # committed ranked lists, gzipped JSON
│   └── results/     # committed scores per configuration, year and scope; summary.json
├── migrations/      # Alembic
├── scripts/         # check_architecture.py, download_trec.py, dev_db.py, build_pgvector.py
└── tests/
    ├── unit/  api/  evals/
    ├── db/          # against real PostgreSQL; skipped without TRIALSIEVE_TEST_DATABASE_URL
    ├── data/        # against the loaded benchmark corpus; `pytest -m data`, not in CI
    └── guardrails/  # the architecture rules and their canaries
data/raw/            # downloaded by the script, never committed
docs/                # BLUEPRINT.md, EVALS.md, DATA.md, decision records (adr/)
```

## Rules

| # | Rule | Enforced by |
|---|---|---|
| 1 | Only `trialsieve.core.settings` reads the environment or defines settings classes | `check_architecture.py`: `env-only-in-settings` |
| 2 | A feature is imported only through its package root, and only names in its `__all__` | `feature-isolation`, `feature-public-api` |
| 3 | Outbound HTTP clients are imported only under `trialsieve.ai.adapters` and `trialsieve.integrations` | `http-only-in-adapters` |
| 4 | `trialsieve.core` imports nothing from `features`, `pipeline`, `ingest`, `benchmark`, `ai` or `integrations` | `layering` |
| 5 | Imports are absolute and static | `no-relative-imports`, `no-dynamic-imports`, ruff `TID252` |
| 6 | Only `trialsieve.ai` imports a provider adapter, so every model call passes the gateway | `models-through-gateway` |
| 7 | The official relevance judgments are imported only inside `trialsieve.benchmark` and by the evaluation runner: the pipeline, features and ingest never see the answers | `judgments-stay-in-evaluation` |
| 8 | Every architecture rule has a canary that must keep failing | `tests/guardrails/test_architecture_rules.py` |
| 9 | Every failure leaves the API in the standard envelope with a correlation id, and never leaks internals | `tests/api/test_error_envelope.py` |
| 10 | Code is lint-clean, formatted and passes strict type checks | ruff and mypy in CI |
| 11 | Branch coverage stays at or above 90% | `--cov-fail-under=90` in `pyproject.toml` |
| 12 | No secrets in the repository. An allowlist names a path and a rule, never a rule alone | gitleaks in pre-commit and CI |
| 13 | The tables in code match the migrations, and the migrations reverse | `tests/db/test_migrations.py`, against PostgreSQL in CI |
| 14 | Every committed result reproduces from its committed run and the official judgments; a configuration does not change after it was run; the table in `docs/EVALS.md` matches the results | `python -m evals.trec check` in CI |
| 15 | Benchmark files are used only as pinned: size and hash checked, anything else refused | `scripts/download_trec.py`, `tests/unit/test_download_trec.py` |
| 16 | Measures follow the track's definitions (NDCG gains 2 and 1; other measures count only eligible), averaged over every judged topic | `tests/unit/test_metrics.py`, worked by hand |
| 17 | The modules that turn evidence into a ranking (`pipeline.fuse`, and `pipeline.aggregate` once it exists) import no database, model, clock or HTTP | `scoring-is-pure`, with canaries; property tests in `tests/unit/test_fuse.py` |

## Commands

Run from `apps/api`:

```bash
uv sync
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/check_architecture.py
uv run pytest                                   # db tests need TRIALSIEVE_TEST_DATABASE_URL
uv run python scripts/download_trec.py          # topics and judgments, about 1.4 MB
uv run python scripts/download_trec.py --corpus # plus the corpus: 1.79 GB, after a free-space check
uv run python -m evals.trec check               # rescore every committed run, as CI does
uv run python scripts/build_pgvector.py         # once, on Windows: pgvector into .data/pgvector (decision record 3)
uv run python scripts/dev_db.py start           # a project-local PostgreSQL on port 54333; never the system service
uv run alembic -x url=postgresql://trialsieve@127.0.0.1:54333/trialsieve_bench upgrade head
uv run python -m trialsieve.ingest.snapshot --database-url postgresql://trialsieve@127.0.0.1:54333/trialsieve_bench
uv run python -m evals.trec run lexical-pg --year 2021 --scope full   # needs TRIALSIEVE_BENCH_DATABASE_URL
uv run python -m evals.trec table               # rewrite the results table in docs/EVALS.md and summary.json
uv run pytest -m data --no-cov                  # golden tests on the real corpus
uv run uvicorn trialsieve.main:create_app --factory --loop asyncio:SelectorEventLoop   # on Windows: psycopg needs a selector loop
```

## Conventions

- **Decide in code, speak with the model.** Anything with a right answer (a fused rank, an eligibility score, an age filter) is a pure function with unit tests. Models summarise patients and judge criteria; they do not rank.
- **Patient text is never stored or logged.** Log identifiers and outcomes; a match run is identified by a hash of its input. Patients are synthetic, and the interface says not to enter real patient information.
- **Decision support, not medical advice.** Every screen that shows a match carries that notice.
- **Changing a rule** means changing the checker, its canary and the table above in the same pull request.
- **Rejecting a reasonable alternative** means writing a short decision record in `docs/adr/`.
- **The README claims only** what CI enforces or the evaluations reproduce. A number that has not been measured is written as "not run yet".
- **Datasets are downloaded, never committed.** Committed runs hold NCT ids and scores only.
- **Every choice is made on 2021; 2022 is the test.** A configuration is never changed because of its 2022 score; a change after that is a new configuration ([decision record 2](docs/adr/0002-develop-on-2021-and-score-two-scopes-apart.md)).
- **Full-corpus and judged-pool scores are never put in one table.** Compare with published work only where the setup matches.
- Test names state the behaviour they protect.
