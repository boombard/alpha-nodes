---
id: TASK-111
title: sources renormalise CLI command and the pending data chores
status: Done
assignee: []
created_date: '2026-12-05T23:03:52Z'
updated_date: '2026-12-06T04:04:49Z'
labels:
  - core
  - finance
dependencies: []
references:
  - documentation/design/core/source-store.md
  - documentation/operations.md
priority: medium
type: chore
ordinal: 107000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Normaliser bumps leave stored facts stale, and nothing renormalises them automatically: the store stamps `normaliser_version` on write but never compares it on read. On 2026-12-06 the coordinator had to script `DuckDBSourceStore.renormalise("profile", "yfinance")` by hand, because no CLI command exists. Pending chores:
- **Listings.** 7,995 stored listings rows are still normaliser v3; the current version is v4 (TASK-88).
- **US listings.** The stored US listings are v2 payloads without Yahoo's `exchange`, and renormalising rejects them (TASK-86), so they need a live re-fetch.

## Approach
1. Add `lensgraph sources renormalise DATASET PROVIDER [--store DIR]` to the existing `sources` group (`cli.py`). It builds the source store offline from the store's catalog config the way `campaign`/`run` do (`build_source_store`) and calls `renormalise`, printing rows written and the `renormalisations` log entry. If building the store needs a sources config, accept `--config RUN.yaml` and use its `sources:` section.
2. Extend `sources status` to show, per dataset and provider, the row counts by `normaliser_version` and the provider's current version, and to mark the stale ones.
3. Docs: documentation/operations.md (CLI reference), design/core/source-store.md, and documentation/operations.md (Stale stored data, for the two chores). Running the chores against the real store is the human's step: the US re-fetch is live.

## Files
- Modify: `packages/lensgraph/src/lensgraph/cli.py`, `packages/lensgraph/src/lensgraph/sources/duckdb_store.py` (only if status needs a query helper), `documentation/design/core/source-store.md`, `documentation/operations.md`
- Tests: `packages/lensgraph/tests/test_cli.py` (or the existing sources CLI tests), `packages/lensgraph/tests/test_source_store.py`

## Steps
- [ ] Failing tests first: renormalise via the CLI on a toy store rewrites stale rows and prints the count; an unknown dataset or provider is a one-line exit-2 error; status flags stale versions.
- [ ] Implement; update docs.
- [ ] No live calls.
- [ ] `uv run pytest -q`, ruff, pyright.
- [ ] Commit: `feat(lensgraph): sources renormalise command and stale-version status (TASK-111)`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 `lensgraph sources renormalise DATASET PROVIDER [--store DIR]` rebuilds facts from stored raw responses offline and prints the rows written, with tests
- [x] #2 `lensgraph sources status` shows stored rows per normaliser version against the provider's current version, flagging stale ones
- [x] #3 operations.md lists the operator steps for the pending chores (listings to v4, US listings re-fetch) using the new command
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_dc3f44b9b603, worktree task-111

round 1 sent: 2 findings (head 3a81d90)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: adds `lensgraph sources renormalise DATASET PROVIDER --config RUN.yaml [--store]`, which runs offline and prints the version, the raw rows read and the rows written. `sources status` now prints rows per normaliser_version and, with --config, the current version plus STALE n rows. Adds the public DuckDBSourceStore.current_normaliser_version(dataset, provider). operations.md gains an "Operator chores" section (listings to v4; US listings re-fetch then renormalise), and the operations.md CLI section is updated. Tests: 4 CLI tests and 1 store test.

Rounds: 2. Round 1 had 2 findings: a duplicate YAML parse with a dead branch in cli.py, and over-long lines in operations.md. Both were fixed in round 2, and the round-2 review found nothing.

Verdict: ready to land. Worker reports pytest 1780 passed, ruff and pyright clean.

Rulings / open points:
- --config is required for renormalise and optional for status, because the store keeps no catalog config. Without it, status cannot flag stale versions.
- renormalise does not rewrite unchanged rows. Status treats a (dataset, provider) as current once a renormalisations log row exists at the current version.
- The real-store chores are not run; they are a human step. The US listings re-fetch is live and has no command.
- duckdb_store.py is also touched by TASK-115 (column migration), so expect an easy merge on land.

Landed 1ec95e5..1ec95e5 on main
<!-- SECTION:FINAL_SUMMARY:END -->
