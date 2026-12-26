# Working in this repository

Rules for anyone changing this code, human or AI assistant. Every rule names the check that enforces it. A rule without a check is only a wish: add the check first, then the rule.

The design, written before the build, is in [docs/BLUEPRINT.md](docs/BLUEPRINT.md). Decisions that rejected a reasonable alternative are in [docs/adr/](docs/adr/).

## Layout

```text
apps/api/
├── src/trialsieve/
│   ├── core/        # settings, errors, correlation ids, logs. Depends on nothing else here
│   ├── features/    # vertical slices (router, schemas, service); each exposes __all__
│   └── main.py      # application factory
├── scripts/         # check_architecture.py
└── tests/
    ├── unit/  api/
    └── guardrails/  # the architecture rules and their canaries
docs/                # BLUEPRINT.md, decision records (adr/)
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

## Commands

Run from `apps/api`:

```bash
uv sync
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/check_architecture.py
uv run pytest
uv run uvicorn trialsieve.main:create_app --factory --loop asyncio:SelectorEventLoop   # on Windows: psycopg needs a selector loop
```

## Conventions

- **Decide in code, speak with the model.** Anything with a right answer (a fused rank, an eligibility score, an age filter) is a pure function with unit tests. Models summarise patients and judge criteria; they do not rank.
- **Patient text is never stored or logged.** Log identifiers and outcomes; a match run is identified by a hash of its input. Patients are synthetic, and the interface says not to enter real patient information.
- **Decision support, not medical advice.** Every screen that shows a match carries that notice.
- **Changing a rule** means changing the checker, its canary and the table above in the same pull request.
- **Rejecting a reasonable alternative** means writing a short decision record in `docs/adr/`.
- **The README claims only** what CI enforces or the evaluations reproduce. A number that has not been measured is written as "not run yet".
- **Datasets are downloaded, never committed.**
- Test names state the behaviour they protect.
