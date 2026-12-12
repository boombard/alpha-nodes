---
id: TASK-202
title: 'MVP.2 lensgraph: cross strata with nested quotas'
status: Done
assignee: []
created_date: '2026-12-12T05:20:38Z'
updated_date: '2026-12-12T06:16:35Z'
labels:
  - core
  - campaign
milestone: m-16
dependencies:
  - TASK-201
ordinal: 196000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Part of milestone m-16. A campaign stratifies on one attribute today (`strata: sector`). The MVP needs Europe and the US split 20/20 with sectors proportional within each region, so one sector cannot crowd out the rest (otherwise a later 25% sector cap in the optimiser can be infeasible). This task adds **cross strata with nested quotas**, generic in lensgraph. The loop already works with one target per stratum; only how the targets are split changes, so drawing, stopping and the shortfall rule stay as they are.

## Decisions taken in planning (user, 2026-12-12)
- `CampaignSpec.strata: str | list[str]`. A list makes each combination of values one stratum; the stratum name is the values joined with `" / "` in list order (e.g. `"Europe / Technology"`). A member lacking any listed attr is excluded with reason `no <attr>` (as today).
- `Quotas.mode` gains `"nested"` with `levels: list[QuotaLevel]`, one per strata attr, same order. Level 1 splits `total_min` across its values; each later level splits its parent's share across the child values present under that parent. Each level's `mode` is `equal`, `proportional` (by member count) or `explicit` (only on level 1: `per_value` counts, which must sum to `total_min`). All splits use the existing largest-remainder rule; ties by name.
- Quotas are never relaxed: a cell that runs out of members is a shortfall, its deficit is not moved elsewhere. `per_stratum_max` applies per cell.
- Non-nested modes with a list `strata` behave as today over the combined cells.

## Files
- Modify: `packages/lensgraph/src/lensgraph/campaign/models.py` (`QuotaLevel`, `Quotas.levels`, validation, `CampaignSpec.strata` type), `packages/lensgraph/src/lensgraph/campaign/allocate.py` (`stratum_key`, nested `stratum_targets`), `packages/lensgraph/src/lensgraph/campaign/loop.py` (grouping by the combined key; `_usable` over every attr), `documentation/design/core/campaigns.md`
- Modify if needed: `packages/alpha_nodes/src/alpha_nodes/web/views/campaign.py` (it recomputes targets with `stratum_targets`, frontend.md Views; it must pass `parts` for nested quotas) and `packages/alpha_nodes/tests/web/test_views_campaign.py`
- Test: `packages/lensgraph/tests/test_campaign_allocate.py`, `packages/lensgraph/tests/test_campaign_loop.py`, `packages/lensgraph/tests/test_campaign_models.py`

## Interfaces
- Produces:
  - `class QuotaLevel(_Model): attr: str; mode: Literal["equal", "proportional", "explicit"]; per_value: dict[str, NonNegativeInt] = {}`
  - `Quotas.mode: Literal["equal", "proportional", "explicit", "nested"]`; `Quotas.levels: list[QuotaLevel] = []`
  - `CampaignSpec.strata: str | list[str]`; `CampaignSpec.strata_attrs -> list[str]` (property)
  - `allocate.stratum_key(attrs: Mapping[str, object], strata: Sequence[str]) -> str | None`
  - `allocate.stratum_targets(quotas: Quotas, sizes: Mapping[str, int], parts: Mapping[str, tuple[str, ...]] | None = None) -> dict[str, int]` (`parts` maps stratum name to its per-level values; required for `nested`)
- Consumes: TASK ranked draw (`loop.py` after its change).

## Steps
1. Tests first (models): `test_nested_requires_levels_matching_strata`, `test_explicit_only_on_level_one`, `test_explicit_per_value_sums_to_total_min`, `test_single_strata_string_unchanged`.
2. Tests first (allocate): `test_stratum_key_joins_values_in_order`, `test_stratum_key_missing_attr_none`, `test_nested_explicit_then_proportional` (Europe 20 / Americas 20; sectors by size inside each; totals per region exact), `test_nested_equal_then_proportional`, `test_nested_child_absent_under_parent_gets_nothing`, `test_nested_targets_sum_to_total_min`.
3. Tests first (loop): `test_cross_strata_campaign_meets_nested_targets`, `test_cross_strata_exhausted_cell_is_shortfall_not_moved`, `test_member_missing_one_attr_excluded`.
4. Implement. Check the web campaign view still reproduces a finished campaign's targets (its existing test); fix it to pass `parts` if it calls `stratum_targets`.
5. campaigns.md: list strata, nested levels, the shortfall rule with an example YAML.
6. `uv run pytest -m ""`, ruff, pyright.

## Out of scope
Moving a short cell's deficit to its siblings; UI grouping of cells by region (the strata grid shows the joined names); finance configs (the demo task writes them).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 strata accepts a list of attrs; each value combination is one stratum named by the values joined with ' / '
- [x] #2 Quotas mode nested splits total_min level by level (equal, proportional, or explicit on level 1) by largest remainder
- [x] #3 An exhausted cell is reported as a shortfall and its deficit is not moved; per_stratum_max applies per cell
- [x] #4 Single-attr strata and existing modes behave as before; the web campaign view reproduces nested targets
- [x] #5 design/core/campaigns.md documents list strata and nested levels with an example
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
Worker: dispatch ctx_dc445f8b67d1, worktree task-202
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-202 review summary

Worker summary: campaign strata may be a list of attrs; each cell is named by the values joined with " / " (stratum_key, built on stratum_parts). Quotas gain nested levels: level 1 explicit or equal, then proportional splits by largest remainder (ties by name), child values absent under a parent get nothing. An exhausted cell is a shortfall; its deficit is not moved. Members missing any strata attr are excluded (reason names the first missing attr). per_stratum_max applies per cell through the unchanged allocate(). Single-attr strata and existing modes unchanged. The campaign web view recomputes nested targets; CampaignView.strata_attr for list strata is the joined attrs. campaigns.md documents it with an example YAML. All 5 ACs met. Full suite 2703 passed, 1 skipped; ruff and pyright clean. Restacked onto main after TASK-201 landed (checks ok).

Rounds: 1. NO FINDINGS.

Verdict: ready for human review.

Open points:
1. Campaign id: Quotas.levels (default []) now appears in the hashed config dump (loop.py), so the default campaign id changes once for every existing spec, as TASK-201's draw field already did. Re-running an old campaign YAML without an explicit campaign_id starts a new campaign instead of resuming. Explicit campaign_id unaffected; old stored configs still validate. No test pins the hash.
2. New public helpers exported from lensgraph.campaign: QuotaLevel, stratum_key, stratum_parts (stratum_parts was not in Interfaces; used by the web view).
3. A nested explicit per_value naming a value absent from the population is a ParamsError, like per_stratum_min.
4. The web view test calls the private _strata directly instead of running a nested campaign fixture.
5. Dead fallbacks (`or ()` in prepare, `or ""` in the web view) after _usable already removed members with missing attrs: taste-level nit.

Landed f0d4b5f..f0d4b5f on main
<!-- SECTION:FINAL_SUMMARY:END -->
