---
id: TASK-81
title: 'EDGAR: merge each period''s filings field by field (balance-sheet history lost)'
status: Done
assignee: []
created_date: '2026-11-30T09:37:52Z'
updated_date: '2026-11-30T10:02:15Z'
labels:
  - finance
dependencies: []
priority: high
ordinal: 81000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Found with `--dump-prompts` on run 20261130T092354-282dd8 (AAPL, `quality_value`, 2026-11-30). For AAPL the lens gets 10 annual periods, but `total_debt`, `total_assets` and `total_liabilities` only for the last two, so `balance_sheet` reports `periods: 1`. `roic_pretax_*` (needs debt and cash) uses 2 periods, `roic_pretax_std` and `incremental_roic_pretax` are null, and `debt_to_equity` has no history.

Cause (checked in `.lensgraph/sources.duckdb`): EDGAR gives one row per (period_end, filed_at). A period appears in three 10-Ks: its own, then twice as a comparative. The balance sheet shows only two years, so the third filing has the income and cash-flow items but no balance-sheet instants. `statements.annual_periods` keeps the latest filing per period as a **whole row**, so it drops fields that the earlier filings carried. Example: FY2017 filed 2017-11-03 has total_debt 115.7bn and assets 375bn, while the kept row (filed 2019-10-31) has neither. Every AAPL period before FY2025 is affected, and probably every EDGAR filer.

Fix (recommended, provider-neutral): in `annual_periods`, merge each period's filings known on the as-of day field by field: for each column, the latest filing that has a non-null value wins. A restatement still wins over the original, and a later null no longer erases a value. Keep `filed_at` as the latest filing that contributed to the row. `suspect` is true if any contributing filing was suspect. Ask first if a real restatement could legitimately null a field: I know of none.

Interest expense: AAPL's `interest_expense` is null from FY2024 in every filing (FY2022 and FY2023 have it in their own 10-Ks, so this fix brings those back). Check the companyfacts payload for which tag, if any, Apple uses since then (`InterestExpenseNonoperating` is already a synonym). If none is tagged, null is right; record the finding in the notes.

## Files
- Modify: `packages/alpha_nodes/src/alpha_nodes/statements.py` (`annual_periods`)
- Modify: `packages/alpha_nodes/src/alpha_nodes/glossary/statement-row.md` (says "the latest filing" per period)
- Modify: `documentation/design/finance.md` (around line 379: "the latest filing known on the date asked about")
- Test: `packages/alpha_nodes/tests/test_statements.py`; check `test_fundamental_calcs.py`, `test_m6_e2e.py` and the EDGAR replay fixtures still pass

## Steps
- [ ] Failing tests: `test_later_filing_without_field_keeps_earlier_value` (two filings, the later one lacks total_debt), `test_restatement_still_wins_per_field`, `test_field_merge_respects_as_of_day` (a filing after `day` contributes nothing), `test_suspect_if_any_contributing_filing_suspect`.
- [ ] Run. Expected: FAIL.
- [ ] Implement. Run `uv run pytest -q`, `uv run ruff check`, `uv run pyright`. Expected: PASS. Commit: `fix(alpha_nodes): merge each period's filings field by field (TASK-81)`.
- [ ] Interest-expense check (offline, from the stored AAPL payload); note the finding.
- [ ] Re-run `runs/debug_ai.yaml` with `--dump-prompts` (about a cent; ask first) and confirm in `quality_value/AAPL.user.md` that `balance_sheet.periods` and the ROIC fields cover the history.

Expected side effect: the frames change, so the calcs and AI lenses miss the cache once.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 annual_periods takes, per period and column, the latest non-null value among filings known on the as-of day
- [x] #2 AAPL balance_sheet and ROIC cover the full history in a dumped prompt
- [x] #3 The interest-expense gap from FY2024 is explained in the notes
- [x] #4 finance.md and the statement-row glossary entry describe the field-by-field merge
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
Worker: dispatch ctx_edb97f38e2fe, worktree task-81

Ruling (user, 2026-11-30): a period whose filings use different currencies raises CurrencyMismatch, as a window that spans currencies already did. FX conversion at period-end rates is the possible later fix (needs an FX dataset); not filed yet.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker: annual_periods merges each period's filings known on the as-of day field by field (groupby.last: per column latest non-null wins; filed_at = latest filing merged; suspect = any merged filing suspect). Tests: later filing without field keeps earlier value, restatement wins per field, merge respects as-of day, suspect if any filing suspect, mixed currency within a period raises. finance.md and statement-row glossary updated. pytest 1313 passed, ruff and pyright clean.
Interest expense (AC #3): AAPL companyfacts has InterestExpense only to FY2023 and InterestExpenseDebt to FY2021, no InterestExpenseNonoperating; null from FY2024 is correct (untagged).
Live check (AC #2), run 20261130T095623-0949c6 (dev/Haiku): balance-sheet fields present for all 10 periods FY2017..FY2026; capital_returns roic_pretax_mean 67.9%, min 26.7%, std 27.2%, incremental_roic_pretax 1222% (std and incremental were null before). balance_sheet.periods stays 1 by design: BalanceSheet is a latest-point calc (debt_to_equity, net_debt, interest_cover), so the task text's "balance_sheet periods: 1" symptom was not a history bug.
Review: 1 round. Findings: (1) per-column merge could mix currencies within a period -> currency check now covers every merged filing, with test; (2) docstring width and "contributing" vs "merged" wording. Both resolved.
Verdict: approve. Open points: incremental_roic_pretax 1222% for AAPL looks like a small-denominator artifact (invested capital barely moves with buybacks), worth its own look; share_count_cagr still +12.2%/yr (TASK-82).

Landed 306e34d..9e14c96 on main
<!-- SECTION:FINAL_SUMMARY:END -->
