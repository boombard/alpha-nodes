---
id: TASK-201
title: 'MVP.1 lensgraph: ranked campaign draw order from a shared scoring node'
status: Done
assignee: []
created_date: '2026-12-12T05:20:37Z'
updated_date: '2026-12-12T06:01:33Z'
labels:
  - core
  - campaign
milestone: m-16
dependencies: []
ordinal: 195000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Part of milestone m-16 (MVP: ranked universe to portfolio weights). Today a campaign shuffles each stratum with a seed and draws in that order (`lensgraph.campaign.allocate.draw_order`), so "stop when quotas are met" accepts whichever names were drawn first. This task adds an optional **ranked draw**: a registered shared node scores every population member once, before the first batch, and each stratum is drawn best score first. Then `quotas_met` means the top-ranked accepted names per stratum. Generic: lensgraph knows only "a shared node whose output can score a candidate id"; the finance node comes in a later task.

## Decisions taken in planning
- Setting: `CampaignSpec.draw: DrawSpec | None = None`; None keeps today's seeded shuffle (every existing config and test unchanged).
- The score node runs as one targets-only `arun` over all snapshot members before batch 1 (no panel, no LLM), linked to the campaign as batch 0, stage `"draw"`. Its output must satisfy the `DrawScores` protocol; anything else fails before any batch with `ParamsError`.
- Order within a stratum: score descending (or ascending with `descending: false`), ties by id; members with no score (None or NaN) go last, by id. The order is fixed once (no re-scoring between batches), so a campaign stays resumable.
- Each `DrawRecord` gains `score: float | None = None` so the report and the app show why a name came first.

## Files
- Modify: `packages/lensgraph/src/lensgraph/campaign/models.py` (`DrawSpec`, `CampaignSpec.draw`, `DrawRecord.score`), `packages/lensgraph/src/lensgraph/campaign/policies.py` (`DrawScores` protocol), `packages/lensgraph/src/lensgraph/campaign/allocate.py` (`ranked_order`), `packages/lensgraph/src/lensgraph/campaign/loop.py` (validate the node; score run; ranked orders), `packages/lensgraph/src/lensgraph/campaign/__init__.py` (exports), `documentation/design/core/campaigns.md` (Spec and Loop: the draw step)
- Test: `packages/lensgraph/tests/test_campaign_allocate.py`, `packages/lensgraph/tests/test_campaign_loop.py`, `packages/lensgraph/tests/campaign_helpers.py` (a toy shared scoring node)

## Interfaces
- Produces:
  - `class DrawSpec(_Model): node: str; descending: bool = True`
  - `CampaignSpec.draw: DrawSpec | None = None`; `DrawRecord.score: float | None = None`
  - `@runtime_checkable class DrawScores(Protocol): def score(self, candidate_id: str) -> float | None: ...`
  - `allocate.ranked_order(members: Sequence[str], scores: Mapping[str, float | None], *, descending: bool = True) -> list[str]`
- Consumes: `loop._Loop._arun(batch, stage, lenses=[], cands, targets=[node])` (existing node-stage path), `NodeKey(name=node, candidate=None)` for the shared value, `CampaignRegistry`/`NodeRegistry` lookups in `_validate`.

## Steps
1. Read design/core/campaigns.md (Spec, Loop) and `loop.py`, `allocate.py`.
2. Tests first (allocate): `test_ranked_order_descending_ties_by_id`, `test_ranked_order_none_and_nan_last`, `test_ranked_order_ascending`, `test_ranked_order_is_permutation_independent_of_input_order`.
3. Tests first (loop, toy shared node scoring by a member attr): `test_ranked_draw_takes_best_first` (with batch_size 1 and a pass-all gate, the accepted ids are the top-scored per stratum), `test_draw_run_linked_as_batch_0_stage_draw`, `test_draw_records_carry_score`, `test_draw_node_not_shared_or_unknown_raises_params_error`, `test_draw_output_without_score_raises_params_error`, `test_no_draw_spec_keeps_seeded_shuffle` (draw order identical to `draw_order`), `test_ranked_campaign_resumes_with_same_order`.
4. Implement; `prepare` becomes async or the loop runs the score step just before it (your choice; keep `acampaign`'s signature).
5. Update campaigns.md: the `draw` setting, when the node runs, the order rule, the batch-0 run link, what `DrawRecord.score` holds.
6. `uv run pytest -m ""`, ruff, pyright.

## Out of scope
Nested or cross-attribute quotas (next task); any finance scoring node; re-scoring during a campaign; web changes (the `score` field shows up in views later).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 CampaignSpec.draw names a shared node; the loop runs it once before batch 1 as a draw run linked as batch 0, stage draw
- [x] #2 Each stratum is drawn by score (descending by default), ties by id, unscored members last; DrawRecord carries the score
- [x] #3 A draw node that is unknown, not shared or whose output lacks score() fails with ParamsError before any batch
- [x] #4 Without draw the seeded shuffle is unchanged; a ranked campaign resumes with the same order
- [x] #5 design/core/campaigns.md describes the draw setting and order rule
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
Worker: dispatch ctx_dd51f35f21dd, worktree task-201

worker ask: gen:types allowed; DrawRecord.score not persisted in campaign_draws, deferred to a later task (open point)

round 1 sent: 2 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-201 review summary

Worker summary: optional ranked campaign draw in lensgraph. CampaignSpec.draw (DrawSpec) names a registered shared node; before the first batch it runs once over all snapshot members (linked with batch number 0, stage "draw"); its output must satisfy the DrawScores protocol, else ParamsError before any batch. Each stratum is drawn by score (descending by default), ties by id, unscored/NaN last; DrawRecord.score carries the score. No draw spec keeps the seeded shuffle; resume replays the same order (draw node is a memo cache hit). campaigns.md updated. contracts.ts and BUILD_INFO.json regenerated (approved generated consequences of the schema change). All 5 ACs met. Full suite 2687 passed in round 1; round 2 was docstring/doc-only (quick suite passed).

Rounds: 2. Round 1: 2 wording findings (score visibility, batch numbering). Round 2: resolved, NO FINDINGS.

Verdict: ready for human review.

Open points:
1. DrawRecord.score is not persisted in the DuckDB campaign_draws table (store/duckdb_index.py was outside Files; coordinator decision). Index/observer reads and the app show score=None; only CampaignResult.draws carries it. A later task should extend the table if the app should show why a name came first.
2. The draw node is validated statically (registered, shared scope, output class satisfies DrawScores) and again on the runtime output value; a failed node run also gives ParamsError. The score step runs at the start of _Loop.run, so prepare is unchanged.
3. NaN scores are stored as None.
4. Pre-existing "batch 0" wording in packages/alpha_nodes/tests/web/test_views_campaign.py:36 left alone.

Landed 7c24f7e..7c24f7e on main
<!-- SECTION:FINAL_SUMMARY:END -->
