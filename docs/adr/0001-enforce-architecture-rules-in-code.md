# 1. Enforce architecture rules in code, with canaries

Date: 2026-12-26. Status: accepted.

## Context

TrialSieve has an API, an offline ingest, a retrieval and verdict pipeline, and an evaluation that scores the pipeline against official relevance judgments. The boundaries between them keep it testable and keep the numbers honest: configuration read in one place, outbound HTTP in one place, features that do not reach into each other, a core that depends on nothing, and a pipeline that never sees the answers it is scored against. Boundaries written only in a README erode as soon as a deadline arrives.

## Options considered

1. **A README section.** Free, and ignored under pressure.
2. **`import-linter`.** Declarative contracts for import layering. It does not cover reading the environment, dynamic imports or names outside a feature's `__all__`, so a second tool would be needed anyway.
3. **A small `ast` checker in the repository, with canaries.** About 250 lines. Each rule is a function; each rule has a file of deliberately bad code that must keep failing, so a rule that is weakened or deleted turns CI red.

## Decision

Option 3, the checker proven in two earlier projects. `apps/api/scripts/check_architecture.py` runs in pre-commit and CI; `tests/guardrails/` holds the canaries and fails if any rule has none.

One rule is specific to this project: **`judgments-stay-in-evaluation`**. The official relevance judgments are imported only inside `trialsieve.benchmark` and by the evaluation runner outside the package. A retrieval system that can see the judgments can be tuned on them by accident (a filter that happens to drop unjudged trials, a boost for trials that were judged at all), and the scores would then measure the leak, not the system.

## Consequences

- New rules are cheap to add. Later milestones add one for the scoring function: it must stay a pure function of the verdicts, with no model or database import.
- The checker reads source, not runtime behaviour: `getattr(os, "environ")` would pass, and so would reading the judgments file by path instead of by import. The `no-dynamic-imports` rule and code review cover the obvious escape hatches; the rest is accepted.
