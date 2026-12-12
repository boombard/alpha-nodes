---
id: TASK-133
title: M9.8 Signal-lab metrics
status: Done
assignee: []
created_date: '2026-12-08T04:49:58Z'
updated_date: '2026-12-08T08:52:22Z'
labels:
  - finance
milestone: m-9
dependencies:
  - TASK-128
  - TASK-130
references:
  - documentation/design/finance/evaluation.md
type: feature
ordinal: 129000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Metric assembly: from one signal frame and the forward-return levels of one market to `MetricRow`s, per ranking (market, sector), horizon and period. Pandas glue over the cross-section and inference kernels; no maths of its own (Calculation layers). Conventions: design/finance/evaluation.md, Evaluation, "Signal lab" (Rank IC, Inference, Spread, top excess, turnover, net).

**Design rules (TASK-127 planning):**
- For each ranking `r`, horizon `h`: `fwd = forward_returns(levels, h)`; `groups` = sector codes (one int per column, -1 for no sector) for `"sector"`, None for `"market"`; `ic = rank_ic(signal, fwd, groups, min_group, min_names)`; `pct = peer_percentile(signal masked to names with fwd, groups, min_group)`; `means = bucket_means(pct, fwd, q, min_names)`; spread = top - bottom column; top excess = top column - `present_mean(pct, fwd, min_names)`; turnover = `bucket_turnover(pct, q, bucket, lag=h)` for top and bottom.
- Periods: "all" (every formation date) plus each `PeriodSpec`, selecting formation dates in `[start, end]`; the series are computed once per (ranking, horizon) and then sliced.
- `TStats` per series: drop absent dates, `n` = what is left, `mean`, `naive_t`, `nw_lag(n, h)`, `newey_west_t(x, lag, small_sample=True)`; with `n < 2` all statistics are None.
- `names_median` = median count per date of names with both signal and forward return.
- Net: `spread_net = spread.mean - (mean top turnover + mean bottom turnover) * cost.round_trip()`; `top_excess_net = top_excess.mean - mean top turnover * cost.round_trip()`; None when an input is None.

## Files
- Create:
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/metrics.py`
  - `packages/alpha_nodes/tests/evaluation/test_metrics.py`

## Interfaces
Consumes: `LabSpec`, `MarketSpec`, `CostSpec`, `MetricRow`, `TStats`, `SignalName` (contracts); `forward_returns`, `peer_percentile`, `rank_ic`, `bucket_means`, `present_mean`, `bucket_turnover`, `nw_lag`, `naive_t`, `newey_west_t` (kernels task).

Produces:
```python
# evaluation/metrics.py
def tstats(series: pd.Series, horizon: int) -> TStats
def sector_codes(columns: pd.Index, sectors: Mapping[str, str | None]) -> np.ndarray   # int per column, -1 = None
def evaluate_signal(signal: pd.DataFrame, levels: pd.DataFrame, sectors: Mapping[str, str | None],
                    *, spec: LabSpec, market: MarketSpec, name: SignalName) -> list[MetricRow]
    # signal and levels: same formation index and columns; rows ordered by ranking, horizon, period ("all" first)
```

## Steps
- [ ] Write the failing tests:
  - `test_tstats_matches_kernels` and `test_tstats_too_short_is_none`
  - `test_sector_codes_none_is_minus_one`
  - `test_perfect_signal` (forward returns are a monotone function of the signal on a toy 30-name panel: IC 1.0 every date, spread > 0, top excess > 0)
  - `test_random_signal_ic_near_zero` (seeded, 200 names x 120 dates: |mean IC| < 0.03)
  - `test_sector_ranking_ignores_sector_level_differences` (forward returns = sector constant + within-sector monotone in the signal, sector constants anti-correlated with the sector's mean signal: sector-ranking IC = 1.0, market-ranking IC lower)
  - `test_periods_slice_formation_dates` (rows for "all" and two periods; the period rows' `n` add up to the "all" row's `n`)
  - `test_net_uses_turnover_and_round_trip` (constant top bucket -> turnover 0 -> net == gross; a hand case with turnover 0.5 and round trip 0.006)
  - `test_overlapping_horizon_lag` (h=3 rows have `nw_lag >= 2`)
- [ ] Run `uv run pytest packages/alpha_nodes/tests/evaluation/test_metrics.py -q`. Expected: FAIL.
- [ ] Implement.
- [ ] Run `uv run pytest -q`, `uv run ruff check`, `uv run pyright`. Expected: PASS.
- [ ] Commit: `feat(alpha_nodes): signal-lab metrics (TASK-<n>)`.

Out of scope: loading panels, computing signals, the runner and report; a block bootstrap or Fama-MacBeth regressions.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 evaluate_signal returns one MetricRow per ranking x horizon x period (all first) with IC, spread and top-excess TStats, turnover and net figures
- [x] #2 TStats use nw_lag(n, h) and the small-sample Newey-West t, with the naive t beside it; fewer than 2 dates gives None
- [x] #3 Sector ranking removes sector-level return differences (pinned test) and net figures subtract turnover times the round-trip cost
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
Worker: dispatch ctx_e05742acb5dd, worktree task-133
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: signal-lab metrics in evaluation/metrics.py (+190) with 9 tests (+178), one commit 2655931. All ACs met per worker; worker reports pytest -m '' 2070 passed, ruff and pyright clean.

Rounds: 1. Verdict: NO FINDINGS (OPS check clean, nothing outside Files).

Rulings reviewed: market ranking uses min_group=1 (min_names governs), sector ranking uses spec.min_group: correct. names_median over dates with signal and forward return: correct. Turnover means over non-NaN dates (trailing dates already NaN via forward-return mask): acceptable. Sector codes by sorted label, -1 for unknown/missing: correct.

Open points: TDD red step not observed separately (worker wrote tests with code); the reviewer did not rerun the suite, so test results are the worker's report until converge runs the full suite.

Landed 6ea1a47..6ea1a47 on main
<!-- SECTION:FINAL_SUMMARY:END -->
