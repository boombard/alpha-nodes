---
id: TASK-297
title: 'Signal lab: point-in-time gross_profitability and roic_pretax_mean'
status: In Progress
assignee: []
created_date: '2026-12-22T09:43:26Z'
updated_date: '2026-12-23T05:39:35Z'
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
- [ ] #1 `roic_pretax_mean` in the lab equals production `CapitalReturns` on the same known periods (parity test).
- [ ] #2 Neither signal exists before its period is known, and a later restatement changes it only from its filing date (tests).
- [ ] #3 `gross_profitability` is absent for Financials, for `total_assets <= 0` and for a period older than 15 months (tests).
- [ ] #4 `lab_bench.py --fundamental` stays inside its 15 s `evaluate_panel` budget.
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
- [ ] #6 `uv run pytest -m ""` passes (whole workspace)
- [ ] #7 `uv run ruff check` and `uv run pyright` are clean
- [ ] #8 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #9 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason
- [ ] #10 documentation/design and the signal lab guide updated in the same change
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_d6292b69b23d, worktree task-297

round 1 sent: 5 findings + rebase onto main (restack conflict in evaluation.md)

round 2 sent: 1 finding
<!-- SECTION:NOTES:END -->
