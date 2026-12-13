---
id: TASK-219
title: 'Plan: execution layer recommending order type and level for the trade list'
status: Done
assignee: []
created_date: '2026-12-13T03:18:37Z'
updated_date: '2026-12-13T03:57:23Z'
labels:
  - plan
dependencies:
  - TASK-211
ordinal: 212000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Plan an execution layer that turns the trade list into placeable orders: for each trade, a recommended order type (market, limit or stop) and a level, based on recent prices. The user places orders by hand in monthly batches on IG UK share dealing (see the user-manual-monthly-trading memory), so the output is a printed and viewable order ticket, not automated execution.

This is a plan task: the coordinator works it out with the user and turns it into detailed tasks (Files, Steps, ACs). Nothing is built from this task directly.

## Known so far (user, 2026-12-13)
- IG offers limit, market and stop orders for every listing country in scope.
- TASK-217: GB listings take fractional orders through the ticket's "Value GBP" quantity mode; other countries are whole-share (`CostModel.fractional`, design/finance/portfolio.md, Trade list).

## Questions to settle in planning
1. **Fractional orders and limits.** Fractional GB buys were only seen through "Value GBP" mode. Can a limit or stop order be placed by value, or for a fractional quantity? If not, a limit or stop order on a GB name must round down to whole shares (re-sized), or the layer must use a market order for fractional trades. Needs an IG ticket test.
2. **Order capabilities model.** Today the cost model has one flag per country (`fractional`). Decide whether to widen it into a per-country order-capabilities model (order types, value orders, fractions allowed per order type), with `fractional` becoming one field of it. Keep broker quirks in the adapter and the contracts neutral (provider-abstraction memory).
3. **Sizing price vs order price.** `Trade.price` is the price the trade was sized at, which keeps the cost and cash maths auditable. The limit or stop level should be a new field or a separate order model layered on `Trade`, not a replacement for `Trade.price`.
4. **Re-size on the day you trade.** Trades are sized at the formation-date close, but the user trades some days later. Decide whether the layer re-runs `trade_list` with fresh quotes on trading day (inputs: the stored `PortfolioResult` target weights, current holdings, latest quotes), then adds order type and level. This affects the walk-forward rule: execution-day prices are fine for orders, never for the portfolio build.
5. **Level rules.** How to set limit and stop levels from recent prices (e.g. an offset from the last close scaled by recent volatility or typical daily range, or an expiry: day or good-till-cancelled), with deterministic numpy kernels and their own tests (numpy-kernels memory). Volatility is a normal input here. AI nodes never produce these numbers.
6. **Where it surfaces.** CLI (`alpha-nodes orders ...` or part of `alpha-nodes portfolio`), the Portfolio tab (TASK-212/213), and M13's backtest: should the backtest model limit-order non-fills, or assume fills at the close?
7. **Evidence.** What is known about limit-vs-market execution cost for retail-size orders in liquid large caps (worth a quant-research pass before choosing rules)?

## Depends on
TASK-211 (portfolio build and stored `PortfolioResult`), TASK-217 (fractional orders, landed).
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
Planned with the user 2026-12-13 into TASK-220 (models, kernel, ticket), TASK-221 (`alpha-nodes orders`, re-sized at trading-day closes), TASK-222 (Portfolio tab, after TASK-213) and TASK-223 (deferred research: limit vs market).

Rulings:
- Q1: IG accepts a fractional limit order on a GB name (ticket test). Expiries: Day, Immediate or Cancel, Good 'til Cancelled. GB and US orders can be placed outside market hours (seen on a Sunday).
- Q2: no order-capabilities model; `CostModel.fractional` is enough.
- Q3: `Order` sits on top of `Trade`; `Trade.price` is unchanged.
- Q4: re-size on the trading day against the stored, fixed target weights (agreed).
- Q5: v1 uses one rule, a marketable limit with expiry Day and a clipped range-scaled offset. No stops and no resting limits (agreed).
- Q6: the CLI first, the UI after TASK-213; M13's backtest assumes fills at the execution-day close plus cost.
- Q7: deferred to TASK-223; v1 uses a basic rule from general knowledge.

2026-12-13 follow-up (user): IG has no positions CSV export. Added TASK-224 (holdings from screenshots: one guard-railed Haiku call, matching and cross-check done without AI, user confirms) and TASK-225 (the app's first write actions: import and confirm, then build the ticket). TASK-222 widened into the drop-in flow in the Portfolio tab.
<!-- SECTION:NOTES:END -->
