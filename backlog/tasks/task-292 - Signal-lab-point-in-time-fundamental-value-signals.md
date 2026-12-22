---
id: TASK-292
title: 'Signal lab: point-in-time fundamental value signals'
status: In Progress
assignee: []
created_date: '2026-12-22T02:23:03Z'
updated_date: '2026-12-22T03:48:55Z'
labels:
  - signal-lab
  - valuation
milestone: m-18
dependencies:
  - TASK-272
ordinal: 277000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
From TASK-286 planning (user rulings 2026-12-22). The signal lab is price-only today: `evaluation/signals.py` computes every signal from a ticker's own bars, and `load_panel` loads prices only (design/finance/evaluation.md, Signal lab). The value lab run (TASK-286) needs value signals at each formation date, computed from the fundamentals **known on that date** and the market cap on that date. This task builds that path and adds the six value signals as lab signals. It does not run the lab on real data and does not change any production `Valuation` field (production EV/book fields stay gated on TASK-286; research/value-signals.md section 8 task 3).

## Signals (lab-only definitions, frozen here; TASK-286 pre-registers them)

All share the denominator market cap = close x shares x fx on the formation date, built exactly as `valuation_on` builds it (`valuation.py`: `latest_complete`, the `MAX_PERIOD_AGE_MONTHS` 15-month staleness rule, fx to the reporting currency, None without an fx rate). "Known" means the rule of design/finance/fundamentals.md, Known on a date (`filed_at <= d`, else `period_end + 90 days <= d`), via `statements.annual_periods` / `known_on`.

| Lab signal | Numerator | Notes |
|---|---|---|
| `earnings_yield` | latest complete `net_income` | must equal production `valuation_on(...).earnings_yield` on the same day (test) |
| `owner_earnings_yield` | 3-year median owner earnings (`normalised_owner_earnings`) | must equal production on the same day (test) |
| `ebit_ev_yield` | `operating_income` / (market cap + `total_debt` - `cash`) | None when EV <= 0 or an input is missing; Financials sector absent (canonical sector, `sectors.py`) |
| `book_to_market` | `common_equity` / market cap | negative book kept (ranks as most expensive), like `earnings_yield` |
| `cf_yield` | `operating_cash_flow` / market cap | |
| `earnings_yield_5y` | mean `net_income` over the last 5 known complete years / market cap | None with fewer than 5 consecutive known years (no partial mean) |

Exact names may change if they clash with an existing `SignalName`; keep the table's meaning.

## Files

- Modify: `packages/alpha_nodes/src/alpha_nodes/evaluation/models.py` (a `SignalDef`/`PricePanel` extension or a sibling for fundamentals: the per-symbol fundamentals frame, and the input kind of a fundamental signal)
- Modify: `packages/alpha_nodes/src/alpha_nodes/evaluation/panel.py` (load `fundamentals` and `fx` for the panel's symbols when any requested signal needs them; failures and empties are counted exclusions, `--offline` never fetches; coverage reports names with no fundamentals)
- Modify: `packages/alpha_nodes/src/alpha_nodes/evaluation/signals.py` (the six signals and the fundamental path in `compute_signal`)
- Modify: `packages/alpha_nodes/src/alpha_nodes/kernels/fundamentals.py` (numpy kernels for the new ratios: EV yield, 5-year mean; each with its own tests)
- Modify: `packages/alpha_nodes/tests/evaluation/test_signals.py`, `test_panel.py`, `packages/alpha_nodes/tests/test_kernels_fundamentals.py` (new test files beside them if they grow too large)
- Modify: `scripts/lab_bench.py` (a fundamental-signal option, if needed for step 4)
- Modify: `documentation/design/finance/evaluation.md` (Signal lab conventions: fundamental signals, the known-on rule, staleness, Financials exclusion; Portfolio backtest "Price-only" paragraph stays true, the backtest is unchanged)
- Modify: `notebooks/signal_lab_guide.py` only if the conventions it explains change (CLAUDE.md rule); a short section on fundamental signals is enough

## Steps

1. Read design/finance/evaluation.md (Signal lab, all of it), design/finance/fundamentals.md (Known on a date, Market cap, Valuation), `valuation.py`, `statements.py` and the lab modules above.
2. Write tests first, on small synthetic panels (no network, no store fetch; reuse `evaluation/synthetic.py` and existing fixtures where they fit):
   - a fundamental signal is absent before the period is known and appears at the first formation date on or after the known date; a restatement filed later changes the value only from its filing date (EDGAR-style `filed_at` rows);
   - a yfinance-style row (`filed_at` null) is known from `period_end + 90 days`;
   - `earnings_yield` and `owner_earnings_yield` equal `valuation_on` on sampled days (parity test, so the lab measures the production fields);
   - the staleness rule, missing fx, EV <= 0, Financials and the fewer-than-5-years cases give absent values;
   - a GBp-quoted name with GBP statements gets the fx conversion right.
3. Implement. Fundamentals change about once a year, so compute each symbol's numerator as a step series over its known dates (`statements.period_known_dates`) and divide by the market-cap series sampled at formation dates; do not call `valuation_on` once per (symbol, date) in the hot path. The parity test is the guard.
4. Check speed with `scripts/lab_bench.py` (add a fundamental-signal option if needed): 1,000 symbols x ~200 formation dates must stay well inside the existing budget.
5. Update evaluation.md (and the guide if touched).
6. `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.

Out of scope: running the lab on real data (TASK-286), the value-quality arms (TASK-289), production `Valuation` fields, the backtest.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_f4aa4347ed10, worktree task-292

round 1 sent: 4 findings

round 2 sent: 1 finding
<!-- SECTION:NOTES:END -->
