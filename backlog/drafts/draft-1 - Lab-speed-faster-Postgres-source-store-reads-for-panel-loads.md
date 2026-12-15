---
id: DRAFT-1
title: 'Lab speed: faster Postgres source-store reads for panel loads'
status: To Do
assignee: []
created_date: '2026-12-14T23:50:48Z'
updated_date: '2026-12-15T00:02:15Z'
labels:
  - core
  - storage
  - performance
dependencies:
  - TASK-246
ordinal: 241000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Follow-up to milestone m-14 (Postgres storage). Signal-lab panel loads got 1.5 to 1.8 times slower when the source store moved from DuckDB to Postgres (TASK-245, documentation/research/2026-12-14-panel-load-postgres.md): GB warm went from 8.7 s to 13.2 s, DE from 4.6 to 6.6 s, US from 2.5 to 4.5 s. The server is not the cost. About 70 % of the time is in Python: `PostgresSourceStore._read` makes one Row object per bar, and `_frame` builds the DataFrame from row tuples and then fixes up the dtypes. There are also about 8 statements per symbol (`_has_facts` plus `_read`, per dataset). A naive batched read across symbols was slower, so the target is per-symbol read cost, not batching.

Goal: load times back to DuckDB's or better, with byte-identical query results and no signature changes.

## Files
- Modify: `packages/lensgraph/src/lensgraph/sources/pg_store.py` (`_read`, `_frame`, `_has_facts`/`query` as needed), `packages/lensgraph/tests/` (the pg_store tests), and `packages/alpha_nodes/src/alpha_nodes/evaluation/panel.py` only if a measured win needs it (for example, concurrent reads)
- Create: `scripts/bench_panel_load.py` (Postgres-only, restored from commit 4da7b67 without the DuckDB side), research note `documentation/research/<date>-panel-load-speedup.md`

## Interfaces
- Consumes: `SourceStore.query` and its contract (design/core/source-store.md): first provider in the chain with facts, latest version per key, `as_of`, the quality filter, canonical + meta columns with the store's dtypes.
- Produces: no new public API. `query` returns frames equal to today's (`pd.testing.assert_frame_equal`, dtypes included), including empty frames, all-NULL numeric columns, the list columns (`repairs`, `quality_reasons`) and snapshot datasets with no key.

## Steps
1. Restore the bench as a Postgres-only `scripts/bench_panel_load.py` (the GB, DE and US lab universes, warm median of 5, offline) and record the baseline on the shared server against a clone of main's data (or the TASK-245 scratch setup in the note's Reproduce section). Profile one GB load.
2. Tests first: a frame-equality test of the current `_read`/`_frame` output over fixture data (NULLs, lists, empty, snapshot, `as_of`, rejected rows) that must keep passing unchanged.
3. Try the candidates in order of expected gain and keep each only if it measures: build frames column-wise instead of from Row tuples (a raw psycopg cursor, or `zip(*rows)` into typed arrays, or psycopg's binary loaders); skip per-cell work for the list and timestamp meta columns; fold `_has_facts` into the read (one statement per dataset and symbol); reuse one connection per `load_panel` rather than a checkout per statement; then, only if still short, read symbols concurrently in `load_panel`.
4. Write the research note: baseline, each candidate's effect, final figures against the TASK-245 DuckDB numbers.
5. `uv run pytest -m ""`, ruff, pyright.

## Out of scope
Changing the storage layout or indexes, a DuckDB or Parquet query engine, caching panels between lab runs. Postgres server tuning goes in the note as a recommendation only.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 SourceStore.query on Postgres returns frames equal to before (dtypes included), covered by a frame-equality test
- [ ] #2 Warm panel loads of the GB, DE and US lab universes are no slower than the TASK-245 DuckDB figures (8.7, 4.6, 2.5 s), or the note says why not and how close they got
- [ ] #3 scripts/bench_panel_load.py (Postgres-only) and a research note record the baseline, each candidate's effect and the final figures
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Deferred 2026-12-15 by the user (not important now); taken out of m-14 and moved to drafts. The measured gap: documentation/research/2026-12-14-panel-load-postgres.md.
<!-- SECTION:NOTES:END -->
