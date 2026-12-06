---
id: TASK-117
title: 'CLI: expire stored snapshots so they are re-fetched, and renormalise'
status: To Do
assignee: []
created_date: '2026-12-06T03:36:42Z'
updated_date: '2026-12-06T03:36:46Z'
labels:
  - core
dependencies:
  - TASK-109
references:
  - documentation/design/core.md
  - documentation/design/finance.md
priority: medium
type: feature
ordinal: 113000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Operators can't force a re-fetch today. A stored snapshot (dataset axis "none", e.g. `profile`, TTL 90 days) is served until its TTL expires, and the only workaround is deleting coverage rows by hand in DuckDB. TASK-109 needs this: its main-listing lookup runs at fetch time, so the 41 London lines of US/EU companies plus `LIN.DE` only get a sector once they are fetched again. `renormalise` also has no command; operators call `store.renormalise(...)` from Python.

Add two generic `lensgraph sources` commands. This is core: no finance concepts, and nothing that assumes DuckDB in the store API (Postgres comes later).

## Approach
1. **Store API.** Add `SourceStore.expire(dataset, provider, entities) -> int` to `lensgraph/sources/base.py` and implement it in `duckdb_store.py`. It marks the coverage of those entities as expired, so the next `get`/`ensure` fetches them again. It keeps every raw response and fact version: point-in-time history is not rewritten, and a re-fetch adds versions as usual. It returns how many entities were expired; unknown entities are skipped and counted. Only snapshot datasets (axis "none") are allowed; a date-axis dataset raises `ValueError`, because settled coverage never expires by design (core.md, TTL semantics). Log each call the way `renormalise` runs are logged. A cached `empty` attempt for an entity must not stop the re-fetch: check how the empty-streak and TTL logic treat an expired entity, and decide and document it.
2. **CLI.** Under the existing `sources` group in `lensgraph/cli.py`:
   - `lensgraph sources expire --dataset D --provider P [ENTITY ...] [--entities-file F]` (one entity per line; at least one entity is required, so there is no "expire everything" by accident). It prints the count expired and the unknown entities.
   - `lensgraph sources renormalise --dataset D --provider P`. It prints rows written.
   Both open the store read-write through the same `--store` option as `sources status`, and fail clearly if another process holds the DuckDB lock.
3. **Docs.**
   - core.md, Source store: the `expire` semantics and the two commands.
   - finance.md, Sector-less profiles (TASK-109's operator steps): replace "delete coverage rows" with the commands, including how to list the entities to expire. A short `store.query` snippet or `sources status` output is enough; don't add a finance-specific command.

## Files
- Modify: `packages/lensgraph/src/lensgraph/sources/base.py`, `packages/lensgraph/src/lensgraph/sources/duckdb_store.py`, `packages/lensgraph/src/lensgraph/cli.py`, `documentation/design/core.md`, `documentation/design/finance.md`
- Tests: `packages/lensgraph/tests/test_source_store.py`, `packages/lensgraph/tests/test_cli.py`

## Steps
- [ ] Failing tests first, with a fake provider:
  - an expired snapshot entity is fetched again on the next `get`, and its earlier fact versions are still queryable `as_of` before the re-fetch;
  - entities that were not expired are not fetched;
  - a date-axis dataset raises;
  - unknown entities are counted;
  - a cached `empty` entity is re-fetched after expire;
  - the CLI commands print the counts and reject a call with no entity.
- [ ] Implement.
- [ ] Update core.md and finance.md.
- [ ] `uv run pytest -q`, ruff, pyright.
- [ ] Commit: `feat(lensgraph): sources expire and renormalise commands (TASK-<n>)`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 SourceStore.expire marks the coverage of named entities of a snapshot dataset as expired so the next get or ensure re-fetches them, without deleting raw responses or fact versions
- [ ] #2 expire raises for date-axis datasets and reports unknown entities
- [ ] #3 lensgraph sources expire and lensgraph sources renormalise exist, print counts, and expire refuses a call with no entities
- [ ] #4 core.md documents expire and both commands; finance.md's TASK-109 operator steps use them
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
