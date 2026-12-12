---
id: TASK-149
title: Signal lab one-month-return horizon profile
status: Done
assignee: []
created_date: '2026-12-09T00:23:26Z'
updated_date: '2026-12-09T03:15:49Z'
labels:
  - finance
  - signal-lab
milestone: m-9
dependencies:
  - TASK-148
references:
  - documentation/research/signal-lab-inference.md
type: feature
ordinal: 145000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add a one-month-return horizon profile to the signal lab (TASK-146 plan; research note documentation/research/signal-lab-inference.md, section 3 Q2 and section 7 item 4).

**Decision (user, 2026-12-09):** horizons are compared on a common per-month basis. For each signal, compute the rank IC of the signal at formation date `t` against the **single-month** return of month `t + k`, for `k = 1..K` (default `K = 12`). Each k-series has no overlap, and every k is on the same per-month scale. The running sum of the mean ICs over `k` is the horizon view. No `IC_h / sqrt(h)` scaling and no `n_eff` column: the EWC `nu` that TASK-148 reports plays that role. The existing h-month rows are unchanged.

Details:
- The single-month return of month `t + k` is `levels[t+k] / levels[t+k-1] - 1`: `forward_returns(levels, 1, skip=k-1)`.
- The IC is the same `rank_ic` (same ranking and grouping, `min_names` and `min_group`) as the h-month rows. Each k-series goes through `tstats(series, horizon=1)`: no overlap, but signal persistence still autocorrelates it, and EWC handles that.
- `cum_ic` at k is the sum of the mean ICs for `1..k`. It is None from the first k whose mean is None onward.
- It is computed per ranking, and sliced per period like the rows (computed once over all formation dates, then windowed).
- At `k = 1` the series is the same as the `h = 1` IC row's series, so the stats must match exactly. This is a test.

## Interfaces
Consumes: `forward_returns`, `rank_ic` (kernels), `tstats`, the `_window` slicing (metrics), `TStats` from TASK-148.
Produces:
- `kernels.cross_section.forward_returns(levels: np.ndarray, horizon: int, skip: int = 0) -> np.ndarray`: `levels[t+skip+h] / levels[t+skip] - 1`; the last `skip + horizon` rows are NaN; `skip >= 0`, checked. With `skip = 0` it is unchanged.
- `evaluation.models`:
  - `ProfilePoint(k: int, ic: TStats, cum_ic: float | None)` (frozen)
  - `ProfileRow(market: str, signal: SignalName, ranking: Ranking, period: str, points: list[ProfilePoint])` (frozen)
  - `LabSpec.profile_months: int = Field(default=12, ge=0)`, where 0 means no profile
  - `LabReport.profiles: list[ProfileRow]`
- `evaluation.metrics.evaluate_profile(signal, levels, sectors, *, spec, market, name) -> list[ProfileRow]`, with the same arguments as `evaluate_signal`. Rows are ordered by ranking, then period ("all" first). It returns `[]` when `spec.profile_months == 0`.
- `evaluation.run.evaluate_panel(...) -> tuple[list[MetricRow], list[ProfileRow]]`. Profile time counts in `metrics:<market>`. `run_lab` fills `LabReport.profiles`.
- `evaluation.report`: after each signal's table, `-- <market> / <signal> one-month profile (market ranking) --`. It has one line per k, and per period the columns `<period> IC (EWC t)` and `<period> cum IC`.

## Files
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/kernels/cross_section.py` (`forward_returns` only)
  - `packages/alpha_nodes/tests/test_kernels_cross_section.py`
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/models.py`
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/metrics.py`
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/run.py`
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/report.py`
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/__init__.py` (exports, if it exports the models)
  - `packages/alpha_nodes/tests/evaluation/test_models.py`, `packages/alpha_nodes/tests/evaluation/test_metrics.py`, `packages/alpha_nodes/tests/evaluation/test_run.py`, `packages/alpha_nodes/tests/evaluation/test_report.py`, `packages/alpha_nodes/tests/evaluation/conftest.py`
  - `scripts/lab_bench.py` (the new `evaluate_panel` return type)
  - `documentation/design/finance/evaluation.md` (Signal lab conventions: a *Horizon profile* bullet; Running it: the profile tables and `profile_months`)

## Steps
- [ ] Write the failing tests:
  - kernel: `test_forward_returns_skip_shifts_window`, `test_forward_returns_skip_zero_unchanged`, `test_forward_returns_skip_tail_nan`, `test_forward_returns_negative_skip_raises`
  - models: `test_lab_spec_profile_months_default_and_bounds`
  - metrics: `test_profile_k1_matches_h1_ic_row` (equal `TStats`), `test_profile_cum_ic_running_sum`, `test_profile_cum_ic_none_after_gap`, `test_profile_periods_sliced`, `test_profile_disabled_when_zero`, `test_profile_detects_planted_lag` (a synthetic panel whose signal predicts only the month-3 return shows the largest |mean IC| at k = 3)
  - run: `test_run_lab_fills_profiles`
  - report: `test_report_prints_profile_market_ranking_only`, `test_report_no_profile_when_disabled`
- [ ] Implement.
- [ ] Run `uv run python scripts/lab_bench.py`. The profile adds K rank-IC passes per signal and ranking, so compare with the TASK-134 budget. If it breaks, `ask` (one option is a lower default K).
- [ ] design/finance/evaluation.md: the *Horizon profile* bullet (definition, why it has no overlap, `cum_ic`, k = 1 equals the 1m row) and the report text.
- [ ] Run `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.
- [ ] Commit: `feat(alpha_nodes): one-month-return horizon profile in the signal lab (TASK-149)`.
- [ ] `worker_done` with the test output and the lab_bench numbers before and after.

## Out of scope
Spread or top-excess profiles. Counting the profile tests in the multiple-testing family (TASK-150 does that). Rerunning lab configs (TASK-151).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 forward_returns takes skip (default 0, unchanged behaviour) and the profile uses forward_returns(levels, 1, skip=k-1)
- [x] #2 LabReport.profiles holds per market, signal, ranking and period the IC TStats and cum IC for k = 1..profile_months (default 12, 0 disables)
- [x] #3 The k = 1 profile point equals the h = 1 IC row; a planted month-3 effect peaks at k = 3 (tests)
- [x] #4 The text report prints the profile for the market ranking; design/finance/evaluation.md has a Horizon profile bullet; lab_bench within budget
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
Worker: dispatch ctx_36cf79a96a63, worktree task-149
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-149 review summary

Worker summary: forward_returns gains a skip argument (default 0). evaluate_profile computes the rank IC of forward_returns(levels, 1, skip=k-1) for k = 1..profile_months (LabSpec, default 12, 0 turns it off), with a running cum_ic that becomes None from the first k with no mean onward. LabReport.profiles is a list of rows per market, signal, ranking and period, defaulting to [] so old JSON reports still load. The text report prints the profile for the market ranking only. design/finance/evaluation.md gains a Horizon profile bullet and the report text. One commit, 61300cb. Worker's checks: pytest -m '' 2260 passed, ruff clean, pyright 0 errors.

Rounds: 1. OPS check was clean. The reviewer reported no findings, and on a follow-up it gave file:line evidence:
- k=1 equals the h=1 IC row.
- There is no look-ahead (the return window starts at t+k-1 >= t).
- cum_ic gap handling matches the spec.
- Docstrings are present.
Verdict: ready to land.

Open points:
- lab_bench timing for evaluate_panel at 3000 symbols went from 15.2 s to 28.1 s against a 30 s budget (metrics stage 8.4 to 22.1 s), so only about 2 s of headroom is left. The cost is roughly 12 extra rank passes per signal and ranking. The signal ranks cannot simply be reused across k, because rank_ic pairs names on joint coverage, which changes with k. If the budget is hit, the lever is a lower default profile_months.
- The profile time is counted inside metrics:<market>, not in a stage of its own.
- ProfilePoint and ProfileRow are exported from evaluation/__init__.py.
- The tests were written first but not run red.
- The branch is 4 commits behind main, and TASK-159 changed run.py, test_run.py and design/finance/providers.md and design/finance/evaluation.md there, so expect a small rebase on landing.

Landed 211e0d8..211e0d8 on main
<!-- SECTION:FINAL_SUMMARY:END -->
