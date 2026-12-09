---
id: TASK-69
title: Finance fields declare units
status: Done
assignee: []
created_date: '2026-11-26T04:35:00Z'
updated_date: '2026-11-26T08:17:57Z'
labels:
  - finance
milestone: m-5
dependencies:
  - TASK-67
  - TASK-54
  - TASK-62
references:
  - documentation/design/finance.md
  - documentation/design/core.md
ordinal: 69000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Finance declares units (design/core/glossary-units.md "Units"; finance.md "Units and currency are data"). Every numeric field of the price and fundamentals result models, and every numeric column of the canonical datasets and the annual-fundamentals frame, declares a unit. Money is prefixed from the right currency field. The dataset `metadata={"kind": ...}` tags are replaced by units. The glossary prompt notes stop restating units.

## Files
- Modify: `packages/alpha_nodes/src/alpha_nodes/units.py` (finance units: `MONEY` with `prefix_field="currency"`, `MONEY_PER_SHARE`, `SHARES`, and a trading-currency variant if a result has a trading-currency field; `FieldKind` removed), `datasets.py` (numeric columns `metadata={"unit": ...}`; non-numeric columns lose `kind`), `statements.py` (`AnnualFundamentalsSchema` columns), `metrics.py` (every numeric field, incl. Valuation and CapitalReturns), `lenses/price_behaviour.py` (claim templates use `{signed}` / `{value}`)
- Modify: glossary entries in `packages/alpha_nodes/src/alpha_nodes/glossary/` (drop unit restatements such as "0.15 means 15%"; keep the meaning of signs and multiples), `documentation/design/finance.md` (only if wording differs)
- Modify (DRY follow-up from TASK-54 review): one public scalar-helper module for the nan-to-None and scalar-ratio glue (e.g. `packages/alpha_nodes/src/alpha_nodes/scalars.py`: `opt`, `ratio`), used by `nodes/price_calcs.py`, `nodes/fundamental_calcs.py`, `valuation.py` and `nodes/valuation_calcs.py` in place of their private `_opt` / `_ratio` copies (update their `code_deps`); test `packages/alpha_nodes/tests/test_scalars.py`
- Remove: the `require_units = False  # TASK-69` lines TASK-67 left on the finance lenses
- Test: `packages/alpha_nodes/tests/test_units.py` (new or extended), `test_datasets.py`, `test_metrics.py`, `test_glossary_finance.py`, `test_price_behaviour*.py`

## Steps
- [ ] Failing tests: `test_every_numeric_result_field_has_a_unit` (all metrics models), `test_every_numeric_dataset_column_has_a_unit`, `test_money_fields_prefix_an_existing_currency_field`, `test_ai_lens_plans_build_with_units`, `test_price_behaviour_claim_text` (e.g. "12-1 month total return +15.3%"), `test_prompt_notes_restate_no_units` (no `\d+(\.\d+)? means \d+%`).
- [ ] Run. Expected: FAIL.
- [ ] DRY: move `_opt` / `_ratio` into the shared scalar-helper module (tests first in `test_scalars.py`) and switch all four callers to it; no behaviour change.
- [ ] Implement. Wherever a money field's currency isn't the window's `currency` (trading vs reporting), ask; don't guess.
- [ ] Run `uv run pytest -q`, `uv run ruff check`, `uv run pyright`. Expected: PASS. Render one quality_value user message from a fixture and paste a short excerpt into the summary.
- [ ] Commit: `feat(alpha_nodes): finance fields declare units`.

Expected side effect: the evidence of every finance lens changes, so their verdicts miss the cache once.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Every numeric result field and canonical/annual frame column has a unit; dataset kind tags replaced
- [x] #2 Money fields prefix an existing currency field (trading vs reporting resolved, not guessed)
- [x] #3 price_behaviour claims and AI evidence show formatted values
- [x] #4 Glossary prompt notes no longer restate units
- [x] #5 One shared scalar-helper module replaces the private `_opt` / `_ratio` copies in price_calcs, fundamental_calcs, valuation and valuation_calcs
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
From TASK-67 review (2026-11-26): (1) price_behaviour claim templates were switched to {raw:+.1%} as a stopgap. Once FRACTION / FRACTION_PER_YEAR are declared on those fields, convert them to {signed} (or {value}) so they use format_value. (2) Bare scalar outputs (output = float) are not unit-checked. Keep every finance numeric output a pydantic or pandera model so its fields carry units.

From TASK-68 (user ruling 2026-11-26): once finance fields declare units, click through unit-bearing cites in a real finance run report in a browser: field tables show display strings (e.g. 15.3%, USD 12.3bn), DataGrid headers carry unit ids, columns sort on raw values.

Worker: dispatch ctx_d93667c4110d, worktree task-69

User ruling 2026-11-26: PriceWindow gains a trading-currency `currency` field so TrendResult.close/ma are prefixed money (Files widened). Review round 1 sent (dispatch ctx_e2951e46125b) from head 001b877.

User rulings 2026-11-26 (after the In Review verdict): fix per-share money digits (Unit.decimals, 2 dp) and percentage points for op_margin_change_1y inside TASK-69; review round 3 sent (dispatch ctx_052ab8dddf4d) from head 7bd9248. TASK-68 browser click-through deferred to TASK-57.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker (Sonnet, worktree task-69, 6 commits 6d08646..2dc0078; squash on landing): every numeric result field, canonical dataset column and AnnualFundamentals column declares a unit; kind tags and FieldKind removed; finance units MONEY (compact), MONEY_PER_SHARE (2 dp, prefix currency), TRADING_MONEY_PER_SHARE (2 dp, prefix trading_currency, ValuationResult.close), SHARES; PriceWindow.currency carries the bars' trading currency so TrendResult.close/ma are prefixed; core gains Unit.decimals and PERCENTAGE_POINTS (style points, ' pp'), used by op_margin_change_1y; price_behaviour claims use {signed}/{value}; glossary prompt notes stop restating units (multiple meanings kept); require_units=False removed from price_behaviour, quality_value and price_vs_fundamentals; opt/ratio shared in alpha_nodes/scalars.py. TS types regenerated, UI typecheck and 60 tests pass. pytest 1269 passed, ruff and pyright clean. Evidence: trend close 'GBP 189.20', ma 'GBP 175.40', pct_above_ma '7.9%', ma_slope '8.1%/yr'; op_margin_change_1y '+2 pp'; balance_sheet debt_to_equity '0.3×', net_debt 'USD 5'.

Review: 3 rounds. R1: user ruling PriceWindow.currency; restored multiple meanings in interest-cover and debt-to-equity notes. R2: finance.md wording. R3 (user rulings): Unit.decimals for per-share money, percentage points for margin changes (audit: op_margin_change_1y is the only difference of fractions; *_std stay FRACTION). Files widened by user rulings to series.py, lensgraph/units.py, core.md, run-view.ts and BUILD_INFO.json. Verdict: approve.

Open points: TASK-68 browser click-through deferred to TASK-57; every finance lens's verdict cache misses once (evidence and unit maps changed).

Landed f90220f..bf6b911 on main (squashed to one commit).
<!-- SECTION:FINAL_SUMMARY:END -->
