# Changelog

Notable changes to TrialSieve. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## Unreleased

### Added

- Repository scaffold.
- API foundation: validated settings, one error envelope with correlation ids, JSON logs, a health endpoint.
- Architecture rules checked from source, each with a canary that must keep failing, including `judgments-stay-in-evaluation`: the matching pipeline can never import the relevance judgments it is scored against.
- Pull-request gate: lint, format, strict types, architecture, tests with a 90% branch-coverage floor, dependency audit, secret scan.
- The blueprint (`docs/BLUEPRINT.md`) and the first decision record.
- Benchmark download script: every file pinned by size and hash (MD5s published by `ir_datasets`, a SHA-256 for the 2022 judgments), resumable corpus download, and a free-space check that refuses before starting.
- The benchmark loader (`trialsieve.benchmark`): topics, judgments, and a parser for the 2021 ClinicalTrials.gov snapshot that reads straight from the zips.
- The track's measures through `ir_measures`, averaged over every judged topic, pinned by tests worked by hand.
- The trials table with a generated, weighted full-text search column (an IMMUTABLE wrapper makes `array_to_string` usable in it), its migration, and a bulk snapshot loader.
- Two lexical retrievers: PostgreSQL full-text search (lexemes OR-ed, `ts_rank`) and an in-memory BM25 reference over the same fields.
- The evaluation runner (`evals/trec.py`): configurations as files, committed ranked lists and scores, and a CI check that rescores every committed run against the official judgments.
- Two corpus scopes (full, and the judged pool TrialGPT searched), never mixed; the protocol (develop on 2021, test on 2022) written before the first run.
- Decision record 2, `docs/EVALS.md` and `docs/DATA.md`.
- Reciprocal rank fusion (`trialsieve.pipeline.fuse`), with property tests, and the `scoring-is-pure` architecture rule with three canaries.
- pgvector built from pinned source into the checkout and loaded by the local cluster through PostgreSQL 18's `extension_control_path`; nothing installed system-wide (decision record 3).
- The first measured results: both lexical retrievers on 2021 and 2022, full corpus and judged pool, committed and rescored in CI. BM25 reaches NDCG@10 0.2809 on the 2022 full corpus.
- Decision record 4: BM25 is the lexical half of hybrid retrieval, chosen on 2021 before either configuration was run on 2022.
- The local development cluster runs with a minimal write-ahead log, so the snapshot load writes no log for its bulk copy.

### Fixed

- A stalled corpus download now resumes from the bytes already on disk, up to eight times with growing pauses, instead of failing on the first read timeout. HTTP error statuses are not retried.
