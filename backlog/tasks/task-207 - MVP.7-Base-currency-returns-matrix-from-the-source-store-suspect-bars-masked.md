---
id: TASK-207
title: MVP.7 Base-currency returns matrix from the source store, suspect bars masked
status: Done
assignee: []
created_date: '2026-12-12T05:21:04Z'
updated_date: '2026-12-13T01:18:58Z'
labels:
  - finance
  - portfolio
  - data
milestone: m-16
dependencies:
  - TASK-203
  - TASK-206
ordinal: 201000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Part of milestone m-16; covers the data part of M13.3 (library-evaluation-portfolio.md sections 7 and 8: the spike's blunt [-80%, +100%] guard is replaced by the store's `suspect` flags). Loads a returns matrix in the base currency for any symbol set from the source store, read-only, for the covariance (accepted names, weekly) and the dispersion scale (the whole screen, monthly windows).

## Decisions taken in planning
- Read through the source store like the lab panel does (`alpha_nodes.evaluation.panel` is the model: `ensure` unless offline, `rejected` rows never used). A return whose start or end bar is `suspect` becomes NaN; the count is reported.
- Local total-return index from `series.total_return`; FX from the `fx` dataset (daily rate to USD per currency; base-currency value of one unit = `usd_per_unit(ccy) / usd_per_unit(base)`); minor units (GBp) need no conversion for returns but the listing currency must be normalised to its major code (`units.py`).
- Weekly frequency: last bar of each calendar week (W-FRI) per symbol, then returns between consecutive week-ends; daily: each symbol's own consecutive sessions on the union calendar.
- A symbol with fewer than `min_obs` returns in the window goes to `excluded` with the reason; the caller decides what to do (the build task drops it from the optimisation and says so).
- NaN handling for covariance is the caller's: `ReturnsMatrix.complete()` returns the columns with no NaN over the window, after filling a NaN return with 0 only where the symbol had no bar because its market was closed (holiday) and both neighbours exist. Keep this rule simple and documented; do not interpolate prices.

## Files
- Create: `packages/alpha_nodes/src/alpha_nodes/portfolio/returns.py`, `packages/alpha_nodes/tests/portfolio/test_returns.py`
- Modify: `documentation/design/finance/portfolio.md` (Returns section)

## Interfaces
- Produces:
  - `class ReturnsMatrix(BaseModel)` (frozen, arbitrary types): `returns: pd.DataFrame` (index: period end dates; columns: symbols; simple returns in base currency), `frequency: Literal["weekly", "daily"]`, `base_currency: str`, `excluded: dict[str, str]`, `suspect_masked: int`, `holiday_filled: int`; method `complete() -> pd.DataFrame`
  - `async load_returns(store: SourceStore, symbols: Sequence[str], *, end: date, periods: int, frequency: Literal["weekly", "daily"], base_currency: str, min_obs: int, offline: bool = False) -> ReturnsMatrix`
  - `async load_levels(store: SourceStore, symbols: Sequence[str], *, end: date, sessions: int, base_currency: str, offline: bool = False) -> tuple[pd.DataFrame, dict[str, str]]` (daily base-currency total-return levels on the union calendar, for `kernels.portfolio.return_dispersion`)
- Consumes: `kernels.portfolio.to_base_returns`, `series.total_return`, `money.usd_per_unit`, the `prices`, `profile` (listing currency) and `fx` datasets, the toy fixtures from the contracts task.

## Steps
1. Read `evaluation/panel.py` (how it reads, masks and counts), `money.py`, `units.py`, `series.py`.
2. Tests first (fake store with seeded bars, as the panel tests do): `test_weekly_returns_from_week_end_bars`, `test_suspect_bar_masks_both_adjacent_returns`, `test_rejected_rows_never_used`, `test_fx_conversion_to_gbp` (a USD listing whose local return is 0 earns the FX return), `test_gbp_minor_unit_listing_same_as_major`, `test_short_history_excluded_with_reason`, `test_complete_fills_holiday_only`, `test_offline_never_fetches`, `test_load_levels_union_calendar`.
3. Implement.
4. portfolio.md Returns section: frequency choice and why (non-synchronous closes), masking, holiday rule, exclusions.
5. `uv run pytest -m ""`, ruff, pyright.

## Out of scope
Covariance itself (kernel); writing to the store; the lab panel (unchanged).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 load_returns gives weekly or daily simple returns in the base currency for any symbol set, read-only
- [x] #2 Returns touching a suspect bar are NaN and counted; rejected rows never used; short histories excluded with a reason
- [x] #3 load_levels gives daily base-currency levels for the dispersion; offline mode never fetches
- [x] #4 portfolio.md Returns section documents frequency, masking and the holiday rule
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
Worker: dispatch ctx_b28bd4d3c949, worktree task-207

worker stopped: Claude weekly usage limit (resets 2026-12-12T22:00Z); worktree left as is

round 1 sent: 4 findings; ruling: holiday fill capped (1 weekly, 5 daily); ensure_each rename in panel.py approved

round 2 sent: 1 finding (docstring)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-207 review summary

Worker summary: alpha_nodes/portfolio/returns.py loads a weekly or daily base-currency returns matrix (ReturnsMatrix) from the source store, read-only and offline-capable (never fetches when offline). Suspect bars mask both adjacent returns and are counted; rejected rows are never used; short histories are excluded with a reason. FX converts each listing to the base currency (vectorised, 7-day staleness like money.usd_per_unit); a bar with no rate in the window is kept with NaN fxv (NaN returns, never filled); a currency with no rates excludes the symbol, with any FX fetch failure in the reason. Holiday closures are filled with 0 only for short runs bounded by valid returns (at most 1 period weekly, 5 sessions daily); longer gaps stay NaN and complete() drops the column. load_levels gives the union-calendar level frame. portfolio.md Returns section. All 4 ACs met. Full suite 2765 passed, 1 skipped; ruff and pyright clean.

Rounds: 3. Round 1: 4 findings (cap the holiday fill; stale-rate bars must not be filled; surface FX fetch failures; private _ensure_each import). Round 2: 1 docstring finding. Round 3: resolved (coordinator read the delta).

Verdict: ready for human review.

Open points:
1. Coordinator ruling: holiday fill capped at 1 period (weekly) / 5 sessions (daily); a genuine data gap within the cap is still treated like a closure and zero-filled.
2. Coordinator-approved change outside Files: evaluation/panel.py _ensure_each renamed ensure_each (3 call sites, no behaviour change).
3. ReturnsMatrix (defined in returns.py) has an extra defaulted `gaps` field so complete() can tell closures from suspect NaN.
4. Listing currency comes from the bars' own currency column (GBp -> GBP), not the profile dataset; a bars/profile disagreement is not detected.
5. A week whose final bar has no FX rate gives a NaN weekly return (no fallback to the earlier bar in that week).
6. Final partial week is labelled at `end`.

Landed ad6e221..ad6e221 on main
<!-- SECTION:FINAL_SUMMARY:END -->
