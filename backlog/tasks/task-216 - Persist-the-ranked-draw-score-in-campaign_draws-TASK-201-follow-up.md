---
id: TASK-216
title: Persist the ranked-draw score in campaign_draws (TASK-201 follow-up)
status: Done
assignee: []
created_date: '2026-12-13T01:16:32Z'
updated_date: '2026-12-13T01:52:54Z'
labels:
  - lensgraph
  - campaign
milestone: m-16
dependencies:
  - TASK-201
ordinal: 209000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Follow-up to TASK-201 (user ruling 2026-12-13). The ranked draw puts each member's score on `DrawRecord.score`, but `DuckDBRunIndex.record_draws` does not write it and `campaign_draws` reads rebuild `DrawRecord` without it. So index reads, campaign observers (resume tail reads in `loop.py`) and the web campaign view all show `score=None`, and the app cannot show why a name was drawn first. Persist the score so every read path carries it.

## Decisions
- Add a nullable `score DOUBLE` column to `campaign_draws`. Existing stores migrate with the existing pattern in `duckdb_index.py` (`ALTER TABLE ... ADD COLUMN IF NOT EXISTS`); old rows read back as `None`. Plain SQL only (no DuckDB-only SQL; Postgres is planned).
- `record_draws` writes `d.score`; `campaign_draws` selects it and fills `DrawRecord.score`.
- No change to `DrawRecord`, the draw order or the campaign id.
- The web campaign view already passes `draws` through, so it carries the score once the index does; regenerate the UI contract types only if the schema hash test requires it (`pnpm -C packages/alpha-nodes-ui gen:types`, then `bundle` if the build-info test requires it). Showing the score in the UI is out of scope.
- Update design/core/campaigns.md: remove the "score lives only on CampaignResult.draws, not in campaign_draws, index or app views" caveat that TASK-201 added, and say the index stores it.

## Files
- Modify: `packages/lensgraph/src/lensgraph/store/duckdb_index.py` (column, migration, write, read)
- Modify: `packages/lensgraph/tests/test_duckdb_index.py`, `packages/lensgraph/tests/test_campaign_loop.py` (round-trip and resume read)
- Modify: `documentation/design/core/campaigns.md`, and `packages/lensgraph/src/lensgraph/campaign/models.py` (the `DrawRecord.score` docstring caveat only)
- Generated, only if the tests require: `packages/alpha-nodes-ui/src/generic/types/contracts.ts`, `packages/alpha_nodes/src/alpha_nodes/web/app/BUILD_INFO.json`

## Steps
1. Tests first: `test_draw_score_round_trips_through_the_index` (scores including None), `test_old_campaign_draws_table_migrates_with_null_score` (create the table without the column, open the index, read back None), and in the loop tests `test_ranked_campaign_index_reads_carry_score` (draws read from the index after a ranked campaign carry the scores).
2. Implement the column, migration, write and read.
3. Update campaigns.md and the `DrawRecord.score` docstring.
4. `uv run pytest -m ""` (store change: full run required), `uv run ruff check`, `uv run pyright`.

## Out of scope
Showing the score in the UI; persisting anything else about the draw run.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 record_draws writes DrawRecord.score and campaign_draws reads it back; old stores migrate with a null score
- [x] #2 Index, observer and web campaign view reads carry the score; campaigns.md and the DrawRecord.score docstring updated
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
Worker: dispatch ctx_5414383a546c, worktree task-216
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-216 review summary

Worker summary: campaign_draws gains a nullable score DOUBLE column (ALTER TABLE ... ADD COLUMN IF NOT EXISTS for existing stores; old rows read back None). record_draws inserts with an explicit column list and writes d.score; campaign_draws reads it back into DrawRecord.score, so index reads, resume tail reads and the web campaign view carry the score. campaigns.md and the DrawRecord.score docstring drop the not-persisted caveat. contracts.ts and BUILD_INFO.json regenerated (schema-hash and build-info tests required it; only the hash, docstring and build fields changed). Both ACs met. Reviewer full suite after regeneration: 2787 passed, 1 skipped; ruff and pyright clean.

Rounds: 1. Round 1: NO FINDINGS.

Verdict: ready for human review.

Open points:
1. Generated UI contract files changed (hash and DrawRecord docstring only); showing the score in the UI stays out of scope.
2. Explicit column list on the INSERT so migrated tables (score last) behave like fresh ones.

Landed b5d442e..b5d442e on main
<!-- SECTION:FINAL_SUMMARY:END -->
