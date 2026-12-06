---
id: TASK-111
title: sources renormalise CLI command and the pending data chores
status: In Progress
assignee: []
created_date: '2026-12-05T23:03:52Z'
updated_date: '2026-12-06T03:55:32Z'
labels:
  - core
  - finance
dependencies: []
references:
  - documentation/design/core.md
  - documentation/design/finance.md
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
3. Docs: core.md (CLI, Source store) and finance.md (operator steps for the two chores). Running the chores against the real store is the human's step: the US re-fetch is live.

## Files
- Modify: `packages/lensgraph/src/lensgraph/cli.py`, `packages/lensgraph/src/lensgraph/sources/duckdb_store.py` (only if status needs a query helper), `documentation/design/core.md`, `documentation/design/finance.md`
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
- [ ] #1 `lensgraph sources renormalise DATASET PROVIDER [--store DIR]` rebuilds facts from stored raw responses offline and prints the rows written, with tests
- [ ] #2 `lensgraph sources status` shows stored rows per normaliser version against the provider's current version, flagging stale ones
- [ ] #3 finance.md lists the operator steps for the pending chores (listings to v4, US listings re-fetch) using the new command
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_dc3f44b9b603, worktree task-111

round 1 sent: 2 findings (head 3a81d90)
<!-- SECTION:NOTES:END -->
