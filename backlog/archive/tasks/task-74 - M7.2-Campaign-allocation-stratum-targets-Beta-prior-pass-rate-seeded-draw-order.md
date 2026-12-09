---
id: TASK-74
title: >-
  M7.2 Campaign allocation: stratum targets, Beta-prior pass rate, seeded draw
  order
status: Done
assignee: []
created_date: '2026-11-30T09:05:29Z'
updated_date: '2026-12-02T00:40:15Z'
labels:
  - core
milestone: m-6
dependencies:
  - TASK-73
references:
  - documentation/design/core.md
type: feature
ordinal: 74000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Allocation: pure, deterministic functions that decide how many candidates to draw from each stratum in the next batch, and in what order. No I/O. After M7.1 (TASK-73). Spec: `documentation/design/core/campaigns.md`, Campaigns (loop step 2: allocate, draw).

## Files
- Create: `packages/lensgraph/src/lensgraph/campaign/allocate.py`
- Modify: `packages/lensgraph/src/lensgraph/campaign/__init__.py` (exports), root `pyproject.toml` + `uv.lock` (add `hypothesis` to the dev group)
- Test: `packages/lensgraph/tests/test_campaign_allocate.py`

## Interfaces
Consumes (M7.1): `Quotas`, `BetaPrior`, `ParamsError`.

Produces:
```python
class StratumState(BaseModel):   # frozen
    target: int; accepted: int; passed: int; failed: int
    remaining: int               # members not yet drawn
def stratum_targets(quotas: Quotas, sizes: Mapping[str, int]) -> dict[str, int]
def pass_rate(prior: BetaPrior, passed: int, failed: int) -> float    # posterior mean (alpha+passed)/(alpha+beta+passed+failed)
def allocate(states: Mapping[str, StratumState], *, prior: BetaPrior, batch_size: int,
             remaining_evaluations: int, per_stratum_max: int | None = None) -> dict[str, int]
def draw_order(members: Sequence[str], *, seed: int, stratum: str) -> list[str]
```
Semantics:
- `stratum_targets`:
  - `equal`: `total_min // n` each, and the remainder adds 1 to strata in sorted name order. The sum is exactly `total_min`.
  - `proportional`: by `sizes`, with largest remainder (ties by name). The sum is exactly `total_min`.
  - `explicit`: `per_stratum_min`, where a stratum not in `sizes` raises `ParamsError`. Strata absent from `per_stratum_min` get 0.
  - A target is never lowered because a stratum is small: the shortfall shows it later (quotas are never relaxed silently). A stratum of size 0 still gets its target.
- `allocate`:
  - A stratum's request is 0 if `accepted >= target`, `remaining == 0`, or `accepted >= per_stratum_max`. Otherwise it is `min(remaining, ceil((target - accepted) / pass_rate))`.
  - The cap is `min(batch_size, remaining_evaluations)`. If the requests sum past it, they are scaled down by largest remainder (ties by name). Every requesting stratum gets at least 1 while the cap allows, with sorted name order deciding who gets the last slots.
  - The result never exceeds a stratum's `remaining`, and its sum is never above the cap. All 0 means nothing left to draw.
- `pass_rate` counts "passed" as accepted after review, and "failed" as rejected at any stage.
- `draw_order`: a permutation of `sorted(members)`, shuffled by `random.Random(int(content_hash([seed, stratum]), 16))`. The same inputs give the same order. The loop takes the next n each batch, so draws are without replacement, reproducible and resumable.

## Steps
- [ ] Write the failing tests (plain pytest plus `hypothesis` property tests):
  - `test_equal_targets_sum_exactly` (11 strata, 50 -> six 5s and five 4s, sorted names get the extra)
  - `test_proportional_targets_largest_remainder`, `test_explicit_targets_unknown_stratum_raises`
  - `test_small_stratum_keeps_its_target`
  - `test_pass_rate_posterior_mean`
  - `test_allocate_sizes_by_deficit_over_pass_rate` (deficit 4, pass rate 0.5 -> 8)
  - `test_allocate_scales_to_cap_every_deficit_stratum_gets_one`
  - `test_allocate_respects_remaining_evaluations_and_per_stratum_max`
  - `test_allocate_all_met_or_exhausted_is_zero`
  - property `test_allocate_invariants`: sum <= cap, each <= remaining, 0 for met/exhausted strata, deterministic
  - property `test_draw_order_is_permutation_and_deterministic`; `test_draw_order_differs_by_seed_and_stratum`
- [ ] Run `uv run pytest packages/lensgraph/tests/test_campaign_allocate.py -q`. Expected: FAIL.
- [ ] Implement.
- [ ] Run `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] Commit: `feat(lensgraph): campaign allocation (TASK-74)`.

Out of scope: the loop (M7.5), budget accounting for cost and wall time (the loop turns those into `remaining_evaluations` or a stop), and relaxation policies (borrowing quota between strata), which are not in M7.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 stratum_targets sums exactly to total_min for equal and proportional modes and never lowers a small stratum's target
- [x] #2 allocate sizes requests by deficit over posterior pass rate and respects batch size, remaining evaluations, remaining members and per-stratum max
- [x] #3 draw_order is a deterministic permutation per (seed, stratum)
- [x] #4 hypothesis property tests cover the allocate and draw_order invariants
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
Worker: dispatch ctx_2a415603bee7, worktree task-74 (Orca run run_8460d33c4346)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
lensgraph.campaign.allocate: StratumState, stratum_targets (equal/proportional by largest remainder, explicit), pass_rate (Beta posterior mean), allocate (ceil(deficit/pass_rate) capped by remaining, scaled to min(batch_size, remaining_evaluations), each requester >= 1 while the cap allows), draw_order (seeded per-stratum shuffle of sorted members); hypothesis added to the dev group; 14 tests incl. property tests. 1425 passed, ruff/pyright clean. Review: 0 rounds. Accepted outside Files: design/core/campaigns.md Campaigns loop paragraph (DoD). Worker rulings accepted: proportional mode over an empty population raises ParamsError; when the cap is below the number of requesting strata, sorted names get the slots. Verdict: good to land; 1 commit (e090b4f). Open: allocate's request is not capped by per_stratum_max - accepted (it can draw more than needed for a capped stratum; the loop enforces the cap on acceptance).

Landed c82ee2c on main (fast-forward, rebased onto 0ed6036; 1452 passed, ruff/pyright clean on the rebased tree). AC #2 note: per_stratum_max is enforced by the campaign loop on acceptance, not inside allocate (accepted in review).
<!-- SECTION:FINAL_SUMMARY:END -->
