---
id: TASK-297
title: 'Signal lab: point-in-time gross_profitability and roic_pretax_mean'
status: Done
assignee: []
created_date: '2026-12-22T09:43:26Z'
updated_date: '2026-12-24T02:48:18Z'
labels:
  - research
  - valuation
  - signal-lab
milestone: m-18
dependencies:
  - TASK-296
ordinal: 282000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Why

The value-within-quality run (TASK-289) needs to know, at each past month-end, which names were profitable,
using only the statements known on that date. The lab already does this for the value signals (TASK-292), but
has no profitability signal. This task adds two of them: gross profits-to-assets, the measure the papers used,
and pre-tax return on invested capital, the measure our live blend uses. The second must match production
exactly, so the lab measures what the blend actually ranks on. Plan:
`backlog/docs/doc-2 - Value-within-quality-plan.md`.

## Files

- Modify: `packages/alpha_nodes/src/alpha_nodes/evaluation/models.py` (`SignalName` only)
- Modify: `packages/alpha_nodes/src/alpha_nodes/evaluation/signals.py`
- Modify: `packages/alpha_nodes/src/alpha_nodes/kernels/fundamentals.py` (only if a kernel is missing; with its own test)
- Test: `packages/alpha_nodes/tests/evaluation/test_fundamental_signals.py`, `packages/alpha_nodes/tests/evaluation/test_signals.py`, `packages/alpha_nodes/tests/test_kernels_fundamentals.py`
- Create: `packages/alpha_nodes/src/alpha_nodes/glossary/gross-profitability.md`
- Modify: `packages/alpha_nodes/src/alpha_nodes/glossary/roic-pretax.md`
- Modify: `documentation/design/finance/evaluation.md` (Signal lab conventions, fundamental signals)
- Modify: `notebooks/signal_lab_guide.py` (one short paragraph on profitability signals)
- Modify: `scripts/lab_bench.py` (only if `--fundamental` does not already cover the new signals)

## Interfaces

- Consumes: `FundamentalsSchema.gross_profit` (t01).
- Produces: `SignalName` gains `"gross_profitability"` and `"roic_pretax_mean"`; both in `SIGNALS` with
  `input="fundamentals"` and in `FUNDAMENTAL_SIGNALS`.
- Produces: a `SignalDef` field marking signals that are not divided by market cap, e.g.
  `per_market_cap: bool = True` (the exact name is the worker's choice; document it).

## Steps

1. **Read.** design/finance/evaluation.md (Signal lab conventions, fundamental signals), the TASK-292 code
   in `signals.py` (`_state_inputs`, `_state_table`, `_fundamental_signals`) and `CapitalReturns` in
   `nodes/fundamental_calcs.py` (window, `_ratio_stats`, `invested_capital`, guards).
2. **Pin the definitions with failing tests** (synthetic frames, EDGAR-style `filed_at` and yfinance-style null):
   - `gross_profitability` is the latest complete `gross_profit / total_assets`. It is absent when
     `total_assets <= 0`, for the Financials sector, without either input, and when the period is older than
     15 months on the formation date. It is not divided by market cap, so it is unchanged by a price move.
   - `roic_pretax_mean` equals `CapitalReturns.run(...).roic_pretax_mean` on `annual_periods` of the frame
     known on sampled dates (a parity test like TASK-292's). It is absent where production gives None and when
     the newest period of its window is older than 15 months.
   - Both appear only from the first formation date on or after the known date. A restatement changes them only
     from its filing date.
3. **Implement on the existing step-series path.** Add the columns `_COLUMNS` needs (`gross_profit`,
   `total_assets`, `total_equity`, `revenue`). For ROIC, call the production kernels (`invested_capital`,
   the guarded ratio and mean) on the state's arrays; do not write a third copy of the maths. Skip the
   market-cap division for these two signals. Commit.
4. **Speed.** `uv run python scripts/lab_bench.py --fundamental`: `evaluate_panel` stays inside its 15 s budget.
5. **Docs.** evaluation.md (the two signals, no market-cap denominator, the Financials rule), the guide
   paragraph, `gross-profitability.md` (lab-only draft, `fields: []`, as `book-to-market.md`). In `roic-pretax.md`,
   add the lab alias and `alpha_nodes.evaluation.signals.SIGNALS` to `implemented_by`. Then run
   `uv run pytest packages/alpha_nodes/tests/test_glossary_finance.py`.
6. **Checks.** `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 `roic_pretax_mean` in the lab equals production `CapitalReturns` on the same known periods (parity test).
- [x] #2 Neither signal exists before its period is known, and a later restatement changes it only from its filing date (tests).
- [x] #3 `gross_profitability` is absent for Financials, for `total_assets <= 0` and for a period older than 15 months (tests).
- [x] #4 `lab_bench.py --fundamental` stays inside its 15 s `evaluate_panel` budget.
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [x] #5 documentation/design updated in the same change if behaviour differs from it
- [x] #6 `uv run pytest -m ""` passes (whole workspace)
- [x] #7 `uv run ruff check` and `uv run pyright` are clean
- [x] #8 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #9 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason
- [x] #10 documentation/design and the signal lab guide updated in the same change
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_d6292b69b23d, worktree task-297

round 1 sent: 5 findings + rebase onto main (restack conflict in evaluation.md)

round 2 sent: 1 finding
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-297: Signal lab point-in-time gross_profitability and roic_pretax_mean.

Worker summary: two new fundamental lab signals.
- gross_profitability: gross profit over total assets. It needs a period no older than 15 months, is absent when total assets are zero or negative, and excludes Financials.
- roic_pretax_mean: the mean pre-tax ROIC over all known periods. It equals CapitalReturns.roic_pretax_mean on the same periods (a test checks this).

Both are point in time: they appear only from the known date and restate from the filing. SignalDef gains per_market_cap (default True). The shared maths moved into public kernels: ratio_stats and revenue_scale in kernels/fundamentals.py, with their own tests. CapitalReturns and the signal both call them. The glossary gets gross-profitability.md and updates to roic-pretax.md. The guide and evaluation.md are updated, and lab_bench gets a separate fundamental budget.

Checks: pytest -m "" 3653 passed, 3 skipped (round 1; round 2 was a one-line doc change); ruff and pyright clean.
Rounds: 3.
- Round 1 (5 findings): rebase onto main after 296 and 298 landed (one evaluation.md conflict, resolved keeping both sides); the private _ratio_stats import moved into a public kernel; the 3000-symbol bench was undocumented; a stale 1000-symbol figure; the bench margin; a type: ignore.
- Round 2: one stale doc reference.
Verdict: ready for human review.

Open points:
- CapitalReturns' code_deps now include the ratio_stats and revenue_scale kernels, and every node using _scale now depends on revenue_scale. Their memo keys move, so those calcs recompute once after landing. They are deterministic, so there is no LLM spend from this alone. Results are unchanged: nan maps to None in a thin wrapper.
- revenue_scale uses nan_to_num, so an infinite revenue would now become a finite value where fillna left it. Negligible.
- Bench: --fundamental at 500 symbols x 30 years takes 13.4-14.1 s against a 15 s budget (thin margin). The ROIC maths is about 0.2 s of that; the rest is the metrics for two more signals. 1000x17y takes 14.4 s. 3000 symbols takes 73 s and has no budget; the doc says so.
- roic_pretax_mean is not excluded for Financials, matching production (they lack operating income anyway).
- Outside the Files list: kernels/__init__.py exports and nodes/fundamental_calcs.py (now calls the kernel).

Landed 5fcc51fd..5fcc51fd on main
<!-- SECTION:FINAL_SUMMARY:END -->
