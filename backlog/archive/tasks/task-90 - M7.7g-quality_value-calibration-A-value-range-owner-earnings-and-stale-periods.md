---
id: TASK-90
title: >-
  M7.7g quality_value calibration A: value range, owner earnings and stale
  periods
status: Done
assignee: []
created_date: '2026-12-05T13:41:10Z'
updated_date: '2026-12-05T14:13:20Z'
labels:
  - finance
milestone: m-6
dependencies: []
references:
  - documentation/design/finance/fundamentals.md
type: bug
ordinal: 90000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Fix the deterministic inputs that bias `quality_value`. A review of pilot 2 (campaign-6ef3418984ef, 43 candidates) found the following.

- **Value range.** `valuation.py` sets the range to owner earnings ÷ 12% up to owner earnings ÷ 8%, so a company looks fairly priced only at a 9.6% owner-earnings yield. Of 35 candidates, 22 came out overpriced, and the "no margin of safety" claim was -1 in 35 of 41 cases. This is what pulls down Unilever, Diageo and Howden.
- **Owner-earnings proxy.** The proxy is net income + D&A − min(D&A, capex). Capex below D&A inflates it: ENQ.L shows OE of USD 94.7m against net income of 1.6m, a P/E of 409x, so it looks cheap. Impairments make it negative (ATG.L: -112m), which nulls the range.
- **Near-zero denominators.** These give meaningless ratios: FCF conversion of 79.7x (ENQ), ROE of 891% (MOON) and -419% (HTWS), P/E of 2092x (BP).
- **Rejected or stale periods.** FEVR.L's FY2025 row was rejected (`quality='rejected'`), so the lens priced a December 2026 share price against FY2024 earnings and got 4.48x, with nothing in the evidence saying why. ATG, GCP, RNWH and BOWL have a latest period 14 months before the price date.

Follow the numpy-kernel pattern: atomic kernels with their own tests, then pandas adapters, then calc nodes (`code_deps`). Contracts stay provider-neutral.

## Approach
1. **Design ask first (do not implement this part before the answer).** Use `ask` to propose two to three options each for the value range and for owner earnings. For each option give the formula and its effect on the pilot-2 candidates you can compute offline from `.lensgraph/sources.duckdb` (e.g. ULVR, DGE, AUTO, HWDN, ENQ, ATG, BOSS, MPE). Range options could be wider or lower hurdles, a growth-aware value from the fundamental trend, or a sector-relative yield. Owner-earnings options could be capping the capex < D&A boost, normalising over the available years, or excluding impairments, which needs a provider-neutral field for unusual items and a normaliser bump. Recommend one of each.
2. **Ratio guards (independent of the ask).** In the kernels, a ratio whose denominator is non-positive, or near zero relative to a stated scale (e.g. |net income| < 1% of revenue), is None, and the calc node records the reason in its existing quality or notes fields (`suspect_periods`, `field_periods` or similar; add a field only if none fits). This applies to ROE, FCF conversion and P/E, and to any other ratio with the same failure.
3. **Stale and rejected periods.** `annual_fundamentals` (or the calc that reads the facts) records rejected periods it skipped, e.g. `skipped_periods: [{period_end, reason}]`. The valuation calc takes a param (default 15 months): when the latest usable period ends more than that before the price date, owner-earnings yield, value_low/high and price_to_value are None, with a reason in the output.
4. **Docs.** Update design/finance/fundamentals.md (Valuation section, `quality_value` inputs, the stale-period rule) and the owner-earnings glossary entries if the definition changes.

## Files
- Modify: `packages/alpha_nodes/src/alpha_nodes/valuation.py`, `packages/alpha_nodes/src/alpha_nodes/kernels/fundamentals.py`, `packages/alpha_nodes/src/alpha_nodes/metrics.py`, `packages/alpha_nodes/src/alpha_nodes/statements.py`, `packages/alpha_nodes/src/alpha_nodes/nodes/fundamental_calcs.py`, `packages/alpha_nodes/src/alpha_nodes/nodes/valuation_calcs.py`, `packages/alpha_nodes/src/alpha_nodes/glossary/owner-earnings.md`, `packages/alpha_nodes/src/alpha_nodes/glossary/owner-earnings-yield.md`, `documentation/design/finance/fundamentals.md`; the yfinance fundamentals adapter and dataset contract only if the ruling adds an unusual-items field
- Tests: `packages/alpha_nodes/tests/test_kernels_fundamentals.py`, `packages/alpha_nodes/tests/test_valuation.py`, `packages/alpha_nodes/tests/test_valuation_calcs.py`, `packages/alpha_nodes/tests/test_fundamental_calcs.py`

## Steps
- [ ] Design ask (Approach 1) and wait for the answer.
- [ ] Failing tests first: the ratio guards (zero, negative and near-zero denominators give None plus a reason); stale-period nulling at and beyond the limit; a rejected latest period appears in `skipped_periods`; the chosen value range and owner earnings, against hand-computed values.
- [ ] Implement; bump calc node versions where outputs change.
- [ ] No live calls. The TASK-80 pilot rerun is the live check.
- [ ] `uv run pytest -q`, ruff, pyright.
- [ ] Commit: `fix(alpha_nodes): quality_value valuation inputs, ratio guards and stale periods (TASK-90)`.

Out of scope: prompts and templates (TASK-92), lens guard-rails (TASK-91).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The value range and owner-earnings changes follow the user's ruling on the worker's design ask, with kernel tests for each
- [x] #2 Ratios with a non-positive or near-zero denominator (ROE, FCF conversion, P/E) are None with a recorded reason instead of extreme values
- [x] #3 Valuation is None, with a reason, when the latest usable period lags the price date by more than the configured limit, and a rejected latest period is visible in the evidence
- [x] #4 design/finance/fundamentals.md describes the new valuation inputs and the stale-period rule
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
Worker: dispatch ctx_a9965c4539e6, worktree task-90

User ruling 2026-12-05: OE = 3-year median of no-boost OE (fallback latest year with a note); value range hurdles 6%-10%; ratio guards, skipped_periods, 15-month stale limit approved

round 1 sent: 5 findings (include_rejected wiring, OE median gap rule, negative-equity reasons, glossary, docstring)

round 2 reviewed: 0 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: owner earnings follow the user ruling. No capex boost (OE = NI + D&A - max(D&A, capex)), and the value is the median of the last 3 complete years, used only when those period ends fall within about 3 consecutive fiscal years; otherwise it falls back to the latest year with a note, and the note always records the span used. The value range uses hurdles 6% to 10% (node param defaults), so a company looks fairly priced at a 7.5% owner-earnings yield. New guarded_ratio and guarded_sum_ratio kernels give None plus a reason (PeriodWindow.field_notes) for a denominator that is negative, zero or below 1% of revenue; negative values are reported separately with the lowest value (e.g. "common_equity negative (-40)"). They apply to ROE, ROIC, capex/D&A, debt to equity, FCF conversion and P/E. The Fundamentals fetch includes rejected rows (version 2): annual_periods drops them from every window, and valuation reports them in skipped_periods. Valuation nulls the owner-earnings fields, earnings_yield and P/E when the latest usable period ends more than max_period_age_months (default 15) before the price date. Calc node versions are 2. Docs: design/finance/fundamentals.md and the glossary (value-range, period-window, pe, earnings-yield, pe-change, valuation-dates, return-on-equity, fcf-conversion, owner-earnings). Commits main..HEAD: 81ce6fb plus a round 1 fix. pytest 1637 passed; ruff and pyright clean.

Rounds: 2. Verdict: approved. Round 1 fixed: include_rejected wiring (the worker had left it out as outside its Files), no median across gaps, negative versus tiny denominators reported separately, glossary entries, and a docstring. Accepted rulings: skipped_periods on valuation results only; the stale rule also nulls earnings_yield and P/E; the guards cover ROIC, capex/D&A and D/E too; valuation_change note keys renamed pe_now / earnings_yield_now.

Open points: CashGeneration's reported window covers only the latest period while owner earnings now uses up to 3 years (the note carries the span). The live effect is measured by the TASK-80 pilot rerun after TASK-92.

Landed 3ce679c..3ce679c on main
<!-- SECTION:FINAL_SUMMARY:END -->
