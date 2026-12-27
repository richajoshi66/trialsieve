# 4. BM25 is the lexical half of hybrid retrieval

Date: 2026-12-27. Status: accepted. Decided on the 2021 topics only, before either configuration was run on 2022.

## Context

Hybrid retrieval fuses a lexical ranking with a dense one (`pipeline/fuse.py`). Two lexical retrievers were built over the same fields of the same trials (title, conditions, summary, eligibility):

- **`lexical-pg`**: PostgreSQL full-text search. The patient's lexemes are OR-ed into one query and ranked with `ts_rank` (normalisation 1) against a weighted, generated search column with a GIN index. No extra service and no index to rebuild.
- **`lexical-bm25`**: BM25 in memory (bm25s, Snowball English stemmer), with the usual TREC defaults k1 = 0.9 and b = 0.4, not tuned.

Both were run on the 75 topics from 2021 over the full snapshot (375,580 trials) and over the judged pool.

| 2021 | Scope | NDCG@10 | P@10 | R-Prec | MRR | Recall@200 | Recall@1000 | Judged@10 | Median query |
|---|---|---|---|---|---|---|---|---|---|
| lexical-pg | full | 0.2038 | 0.1160 | 0.0653 | 0.3096 | 0.1297 | 0.2755 | 0.3533 | 8.6 s |
| lexical-bm25 | full | **0.3352** | **0.1667** | **0.0855** | **0.3675** | **0.1358** | 0.2499 | 0.6973 | 83 ms |
| lexical-pg | judged pool | 0.3128 | 0.1893 | 0.1337 | 0.3817 | 0.2696 | 0.5512 | 0.5933 | |
| lexical-bm25 | judged pool | **0.3661** | 0.1840 | 0.1131 | 0.3874 | 0.2200 | 0.4523 | 0.8093 | |

On the full corpus, BM25 has the higher NDCG@10 on 52 topics, the lower on 18, with 5 ties. The mean difference is 0.131 (two-sided sign test p = 6 × 10⁻⁵; paired randomisation, 100,000 sign flips, p < 10⁻⁵).

## Why PostgreSQL loses

`ts_rank` has no inverse document frequency. A patient description yields around a hundred lexemes, and a rare, telling one ("glioblastoma") counts no more than "history" or "year", which match most of the corpus. BM25 weights each term by its rarity and saturates repeated terms. The same OR query is also slow in PostgreSQL, because it matches most of the corpus and every match is scored.

## Options considered

1. **PostgreSQL full-text search.** No extra moving part, and a little more recall at depth 1,000. But it is significantly worse at the top of the ranking and 100 times slower per query.
2. **BM25.** Better at the top in both scopes and fast. The index lives in memory (about 3 GB at peak for the whole snapshot while it is built; the deployed service indexes only recruiting trials, about a sixth as many), and it must be rebuilt when trials change.
3. **Both, fused with the dense ranking.** Possible later, as its own configuration. It is not chosen now, because the recall gap it would close is the one dense retrieval is meant to close.
4. **Tune BM25's k1 and b on 2021.** Possible later, as a new configuration. The defaults are used now so the baseline is a standard one.

## Decision

Option 2: `lexical-bm25` is the lexical half of the hybrid. `lexical-pg` stays in the repository as a reported baseline, and the search column stays, because the snapshot loader and the database tests use it.

## Consequences

- PostgreSQL has the higher Recall@1000 in both scopes (0.2755 against 0.2499 on the full corpus). Once milestone 2 fixes how deep the reranker reads, this decision is checked again at that depth, on 2021.
- Judged@10 is the share of the top 10 judged *for that topic*. The judged pool is the union over all topics, so even a judged-pool run has unjudged trials in its top 10, and unjudged counts as not relevant. `lexical-pg`'s full-corpus score is the most affected (35% judged), so its NDCG@10 is a lower bound.
- Both configurations are run on 2022 after this record, once, and are not changed because of what 2022 shows.
