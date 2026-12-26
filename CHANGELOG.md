# Changelog

Notable changes to TrialSieve. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## Unreleased

### Added

- Repository scaffold.
- API foundation: validated settings, one error envelope with correlation ids, JSON logs, a health endpoint.
- Architecture rules checked from source, each with a canary that must keep failing, including `judgments-stay-in-evaluation`: the matching pipeline can never import the relevance judgments it is scored against.
- Pull-request gate: lint, format, strict types, architecture, tests with a 90% branch-coverage floor, dependency audit, secret scan.
- The blueprint (`docs/BLUEPRINT.md`) and the first decision record.
