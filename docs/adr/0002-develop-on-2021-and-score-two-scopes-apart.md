# 2. Develop on 2021, test on 2022, and score two corpus scopes apart

Date: 2026-12-26. Status: accepted.

## Context

TREC Clinical Trials has two years of topics over one corpus: 75 topics in 2021, 50 in 2022. Every stage of this pipeline has choices to make (query formulation, ranking function, fusion constant, depths, prompts), and every choice made by looking at a score fits that score a little. The track itself says the 2021 judgments may be used "to tune systems" for 2022.

Published work also searches different corpora. The track's participants searched the whole snapshot (375,580 trials). The TrialGPT paper retrieved from "the combination of the judged clinical trials for all patients in the individual cohort" (26,162 trials for 2021, 26,585 for 2022 by our count), about 7% of the corpus, where every retrieved trial has a judgment.

## Options considered

1. **Tune and report on both years together.** The most data for every choice, and an optimistic number for every configuration: nothing is left unseen.
2. **Cross-validate over topics.** Honest, but every configuration then needs k runs, and the model-verdict stage costs real quota per run.
3. **2021 for development, 2022 as the test.** Every choice is made on 2021; each configuration is scored on 2022 once it is fixed, and never changed because of that score. One clean held-out number per configuration, at the cost of a smaller test set (50 topics).

For the corpus:

a. **Full corpus only.** Comparable with the participants; no comparison with TrialGPT at all.
b. **Judged pool only.** Comparable with TrialGPT, inflated relative to any real use, and not comparable with the participants.
c. **Both, in separate tables that are never mixed.**

## Decision

Option 3 and option c. The protocol is written in [EVALS.md](../EVALS.md) before the first run. `evals/trec.py` takes `--scope full` or `--scope judged-pool`; the judged pool is computed by the evaluation runner and passed to the retriever as an explicit candidate set, so the pipeline itself still never reads the judgments (rule `judgments-stay-in-evaluation`).

## Consequences

- The README's headline is the 2022 full-corpus number, because it is the only one nothing was tuned on. 2021 numbers are reported as development scores.
- TrialGPT's ranking numbers are averaged over three cohorts, re-rank its own top 500, and the authors say they "are not directly comparable to the results of TREC CT participating systems". They are cited as context, not put in a table beside ours.
- A configuration changed after its 2022 run is a new configuration, and is reported as having seen 2022. `evals.trec check` fails if a configuration file changes after its committed run.
