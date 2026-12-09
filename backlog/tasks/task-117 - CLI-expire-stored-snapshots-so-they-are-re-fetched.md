---
id: TASK-117
title: 'CLI: expire stored snapshots so they are re-fetched'
status: Done
assignee: []
created_date: '2026-12-06T03:36:42Z'
updated_date: '2026-12-06T07:49:59Z'
labels:
  - core
dependencies:
  - TASK-109
  - TASK-111
references:
  - documentation/design/core/source-store.md
  - documentation/operations.md
priority: medium
type: feature
ordinal: 113000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Operators can't force a re-fetch today. A stored snapshot (dataset axis "none", e.g. `profile` with a 90-day TTL, or `listings`) is served until its TTL expires. The only workaround is deleting coverage rows by hand in DuckDB.

Two cases need it:
- TASK-109's main-listing lookup runs at fetch time. The 41 London lines of US/EU companies plus `LIN.DE` only get a sector once they are fetched again.
- TASK-111's US listings chore needs a live re-fetch of the stored v2 US listings.

`sources renormalise` and the `sources` CLI plumbing come from TASK-111; this task depends on it and reuses its store-building approach.

This is core: no finance concepts, and nothing in the store API that assumes DuckDB (Postgres comes later).

## Approach
1. **Store API.** Add `SourceStore.expire(dataset, provider, entities) -> int` to `lensgraph/sources/base.py` and implement it in `duckdb_store.py`.
   - It marks the coverage of those entities as expired, so the next `get`/`ensure` fetches them again.
   - It keeps every raw response and fact version: point-in-time history is not rewritten, and a re-fetch adds versions as usual.
   - It returns how many entities were expired. Unknown entities are skipped and counted.
   - Only snapshot datasets (axis "none") are allowed. A date-axis dataset raises `ValueError`, because settled coverage never expires by design (design/core/source-store.md, TTL semantics).
   - Log each call the way `renormalise` runs are logged.
   - A cached `empty` attempt for an entity must not stop the re-fetch: check how the empty-streak and TTL logic treat an expired entity, and decide and document it.
2. **CLI.** Under the `sources` group in `lensgraph/cli.py`, add `lensgraph sources expire DATASET PROVIDER [ENTITY ...] [--entities-file F] [--store DIR]`, matching TASK-111's argument style.
   - `--entities-file` takes one entity per line.
   - At least one entity is required, so nothing is expired by accident.
   - It prints the count expired and the unknown entities.
   - It fails clearly if another process holds the DuckDB lock.
3. **Docs.**
   - design/core/source-store.md, Source store: the `expire` semantics and the command.
   - operations.md: the TASK-109 "Sector-less profiles" operator steps and TASK-111's US listings re-fetch use `expire`, including how to list the entities to expire. A short `store.query` snippet is enough; don't add a finance-specific command.

## Files
- Modify: `packages/lensgraph/src/lensgraph/sources/base.py`, `packages/lensgraph/src/lensgraph/sources/duckdb_store.py`, `packages/lensgraph/src/lensgraph/cli.py`, `documentation/design/core/source-store.md`, `documentation/operations.md`
- Tests: `packages/lensgraph/tests/test_source_store.py`, `packages/lensgraph/tests/test_cli.py`

## Steps
- [ ] Failing tests first, with a fake provider:
  - an expired snapshot entity is fetched again on the next `get`, and its earlier fact versions are still queryable `as_of` before the re-fetch;
  - entities that were not expired are not fetched;
  - a date-axis dataset raises;
  - unknown entities are counted;
  - a cached `empty` entity is re-fetched after expire;
  - the CLI prints the counts and rejects a call with no entity.
- [ ] Implement.
- [ ] Update design/core/source-store.md and operations.md.
- [ ] `uv run pytest -q`, ruff, pyright.
- [ ] Commit: `feat(lensgraph): sources expire command (TASK-117)`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 SourceStore.expire marks the coverage of named entities of a snapshot dataset as expired so the next get or ensure re-fetches them, without deleting raw responses or fact versions
- [x] #2 expire raises for date-axis datasets and reports unknown entities
- [x] #3 lensgraph sources expire exists, prints counts, and refuses a call with no entities
- [x] #4 design/core/source-store.md documents expire; operations.md's TASK-109 and TASK-111 re-fetch steps use it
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
Worker: dispatch ctx_3b6b0ec90427, worktree task-117

round 1 sent: 2 findings

round 3 sent: 1 finding (US listings premise wrong; stale v3 rows are AT)

round 4 sent: 1 finding (restore US no-suffix fact in yfinance MICs paragraph)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: the new `lensgraph sources expire` command (needs --config and takes entities or an entities file) clears snapshot_at and empty_at in every params variant's coverage. The next run then re-fetches, and history is kept. It refuses date-axis datasets and unknown names, and exits 2 on bad names or a held lock. Unknown entities (no coverage row for dataset, entity and provider) are skipped and counted. Each call is logged in a new `expirations` table (ExpirationRecord, store.expirations()), the same way renormalise logs. design/core/source-store.md and operations.md now use expire.

Rounds: 4.
- Round 1 had 2 findings: the command was defined below the __main__ guard, and operations.md pointed to the private _open_source_store. Both are fixed.
- Round 2 had no findings.
- Round 3 came from user feedback. A read-only check of the real store found no US listings; the 7,995 v3 rows are the country-level AT snapshot. The documentation/operations.md Stale stored data now say to renormalise listings to v4, and only if AT's v3 rows are rejected, to expire AT, re-fetch live and renormalise again.
- Round 4 restored, in the yfinance MICs paragraph, the true fact that pre-v3 no-suffix (US) rows are rejected on renormalise and must be re-fetched, while suffix symbols go through SUFFIX_MIC.

Verdict: ready for human review. Pytest has 1824 passed, ruff is clean and pyright reports 0 errors.

Open points:
- It is not yet known whether renormalise rejects AT's v3 rows. That is the operator's step 1, and step 2 applies only if it does.
- An entity that only ever errored, such as DE in the real store, has no coverage row, so it counts as unknown rather than expired.

Landed 8331cb1..8331cb1 on main
<!-- SECTION:FINAL_SUMMARY:END -->
