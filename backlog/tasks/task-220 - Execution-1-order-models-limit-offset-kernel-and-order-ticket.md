---
id: TASK-220
title: 'Execution 1: order models, limit-offset kernel and order ticket'
status: Done
assignee: []
created_date: '2026-12-13T03:48:10Z'
updated_date: '2026-12-14T00:51:38Z'
labels:
  - portfolio
milestone: m-17
dependencies:
  - TASK-214
ordinal: 213000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Planned in TASK-219 (user rulings, 2026-12-13). First of two tasks for the execution layer: the order models, a numpy kernel for the limit offset, and a pure function that turns a `TradeList` into an `OrderTicket`. TASK-221 (the next task) wires it to the store, fresh quotes and the CLI.

The user places orders by hand on IG UK share dealing in monthly batches. IG offers market, limit and stop orders with expiry Day, Immediate or Cancel, or Good 'til Cancelled, on GB and US listings, and accepts them outside market hours (seen on a Sunday). A limit order on a GB name can be fractional (IG ticket test, 2026-12-13), so `CostModel.fractional` is enough and no per-country order-capabilities model is needed.

## Decisions (user, 2026-12-13)
- **One order type for v1: a marketable limit, expiry Day.** A buy limit sits a little above the last close, a sell limit a little below. It fills like a market order in a normal session but protects against an opening gap or a bad quote, and an unfilled order lapses at the end of the day instead of resting. No stops (a stop-loss is a new trading rule, not execution) and no resting limits. The evidence pass on limit vs market cost is deferred (TASK-223).
- **Offset** = clip(`range_mult` x mean daily range, `min_offset_bps`, `max_offset_bps`), daily range = (high - low) / close over the last `range_window` sessions before the sizing date. Defaults: `range_window` 20, `range_mult` 0.5, `min_offset_bps` 20, `max_offset_bps` 200. Volatility is a normal input here. A name with fewer than `range_window // 2` usable bars (missing or `suspect`) gets `max_offset_bps` and the flag `no range`.
- **Level**: buy = close x (1 + offset) rounded **up**, sell = close x (1 - offset) rounded **down**, to 2 decimals of the unit the IG ticket shows. That unit is pence for a GBp listing (level x 100) and major units elsewhere; this is an assumption checked in TASK-221's demo. The order also stores the level in major units for the cash maths.
- **Quantity**: always shares, as `Trade.shares` (fractional for GB as today). Value mode is not used.
- **`Trade.price` is unchanged**: it is the close the trade was sized at. `Order` sits on top of a `Trade`, never replaces it.
- **Worst-case cash**: the ticket reports the base-currency cash left if every sell fills at its limit and every buy at its limit, costs included (reuse the trade-list cost function, not a copy). When negative, the ticket carries a warning note naming the shortfall. No automatic trimming in v1.
- **Placement note**: the ticket says to place sells first and wait for their fills before placing buys. The orders are sorted that way: sells, then buys, in trade-list order.
- **Backtest (M13)**: with marketable limits, the backtest assumes the fill is at the execution-day close plus cost, with no non-fill model. That is recorded in portfolio.md (Orders) and appended to TASK-125.

## Interfaces
Produces (`alpha_nodes.portfolio.models`, frozen pydantic like the rest):
- `ExecutionSpec(range_window: int = 20, range_mult: float = 0.5, min_offset_bps: float = 20, max_offset_bps: float = 200, expiry: Literal["day"] = "day")`, validated: window >= 2, 0 < min <= max.
- `Order(symbol, side, order_type: Literal["limit"], shares: float, level: float, level_display: float, display_unit: str, expiry, offset_bps: float, close: float, as_of: date, flags: list[str])`. `level` is in major units of the listing currency; `level_display` and `display_unit` (for example `GBp`, `USD`) are what the user types into the ticket.
- `OrderTicket(as_of: date, orders: list[Order], skipped: list[SkippedTrade], trades: TradeList, cash_left_base: float, worst_case_cash_base: float, notes: list[str], execution: ExecutionSpec)`.

Produces (`alpha_nodes.kernels.execution`, new, numpy only):
- `mean_daily_range(high, low, close, window) -> float` (NaN rows ignored; NaN when under `window // 2` valid rows).
- `limit_offset(mean_range, mult, min_bps, max_bps) -> float` (a fraction; NaN range gives the max).
- `limit_level(close, offset, side, decimals) -> float` (rounds up for buys and down for sells; float noise handled as in `trades._floor`).

Produces (`alpha_nodes.portfolio.orders`, new, pure):
- `order_ticket(trades: TradeList, quotes: Mapping[str, Quote], bars: Mapping[str, pd.DataFrame], spec: PortfolioSpec, execution: ExecutionSpec, as_of: date) -> OrderTicket`. `bars` holds each traded symbol's recent daily `high`, `low`, `close` in major units, with suspect rows already set to NaN by the caller.

Consumes: `Trade`, `TradeList`, `Quote`, `PortfolioSpec`, `SkippedTrade` and the cost and cash helpers in `portfolio/trades.py` (make a private helper public only if reuse needs it).

## Files
- Modify: `packages/alpha_nodes/src/alpha_nodes/portfolio/models.py` (`ExecutionSpec`, `Order`, `OrderTicket`)
- Create: `packages/alpha_nodes/src/alpha_nodes/kernels/execution.py`
- Create: `packages/alpha_nodes/src/alpha_nodes/portfolio/orders.py`
- Modify, only to expose a cost or cash helper for reuse: `packages/alpha_nodes/src/alpha_nodes/portfolio/trades.py`
- Create: `packages/alpha_nodes/tests/test_kernels_execution.py`, `packages/alpha_nodes/tests/portfolio/test_orders.py` (use the existing `tests/portfolio/conftest.py` fixtures)
- Modify: `documentation/design/finance/portfolio.md` (new `## Orders` section after Trade list: order type, offset and level rules, display unit, worst-case cash, placement order, the backtest fill assumption, and the deferred evidence)
- Generated, only if a schema-hash or build-info test requires it: `packages/alpha-nodes-ui/src/generic/types/contracts.ts`, `packages/alpha_nodes/src/alpha_nodes/web/app/BUILD_INFO.json`

## Steps
1. Kernel tests first: `test_mean_daily_range_ignores_nan_rows`, `test_mean_daily_range_nan_when_too_few_rows`, `test_limit_offset_clipped_to_bounds`, `test_limit_offset_nan_range_gives_max`, `test_limit_level_buy_rounds_up_sell_rounds_down`, `test_limit_level_exact_value_not_bumped` (float noise).
2. Ticket tests: `test_ticket_buy_above_close_sell_below`, `test_ticket_sells_before_buys`, `test_ticket_gbp_pence_display` (a GBp listing shows its level in pence; a USD one in dollars), `test_ticket_fractional_gb_shares_kept`, `test_ticket_no_range_flag_uses_max_offset`, `test_ticket_worst_case_cash_below_cash_left`, `test_ticket_shortfall_note_when_worst_case_negative`, `test_ticket_carries_trade_list_skips`.
3. Implement the kernel, models and `order_ticket`.
4. Write the portfolio.md Orders section.
5. `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.

## Out of scope
- Fetching quotes or bars, storage, config and CLI (TASK-221).
- UI (TASK-222), stop orders, resting limits, IOC or GTC, value-mode orders, exchange tick-size tables.
- The limit vs market evidence review (TASK-223).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 ExecutionSpec, Order and OrderTicket exist; order_ticket turns a TradeList into Day marketable-limit orders, sells before buys, buy levels rounded up above the close and sell levels rounded down below it
- [x] #2 The limit offset is the clipped range-scaled kernel in kernels/execution.py with its own tests; too few bars gives the max offset and the no range flag
- [x] #3 GBp listings show their level in pence; worst-case cash and a shortfall note are reported; portfolio.md has an Orders section with the M13 fill assumption
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [x] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
GATE: user signed off the m-16 MVP demo (rerun 2, 30/30/40) on 2026-12-13; cleared to start.

Worker: dispatch ctx_75bf17ea1e22, worktree task-220

round 2 sent: user asked for a short marimo explainer notebook of the execution model (notebooks/execution_guide.py)

round 3 sent: 1 finding (notebook shows GB as fractional)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: ExecutionSpec/Order/OrderTicket models, kernels/execution.py (mean_daily_range, limit offset, limit level rounding), portfolio/orders.py order_ticket (Day limits, sells first, buys rounded above close / sells below, GBp pence display, worst-case cash and shortfall note, no-range flag uses max offset), portfolio.md Orders section with the M13 fill assumption. 16 new tests. Full suite 2970 passed, ruff and pyright clean.

Rounds: 3 (round 1 review: NO FINDINGS; round 2, user request: short marimo explainer notebooks/execution_guide.py with an e2e run test, CLAUDE.md command, portfolio.md link and docs index entry; round 3: notebook switched to whole-share GB after the IG demo).
Verdict: ready for human review.

Open points (deferred rulings):
1. order_ticket takes keyword-only `holdings: Sequence[Holding] = ()` (cash_left needs holdings). TASK-221 must pass real holdings, or cash figures ignore existing positions.
2. trades._trade_cost made public as trade_cost (one call site updated).
3. Display unit from units.MINOR_UNITS by major currency: GBP -> GBp, ZAR -> ZAc, ILS -> ILA. Quotes carry major currency only, so GBP listings always display in pence; to check in TASK-221's demo.
4. mean_daily_range accepts NaN rows and does its own checks instead of as_series.
5. contracts.ts / BUILD_INFO.json untouched: no TS mirror needed yet; TASK-222 (UI) mirrors the models.
6. TASK-125 append of the M13 fill assumption: done by the coordinator as a note (workers can't edit backlog/).
7. The notebook's demo ticket has no shortfall, so the shortfall note is covered by a unit test only.

Landed 149b99f..149b99f on main
<!-- SECTION:FINAL_SUMMARY:END -->
