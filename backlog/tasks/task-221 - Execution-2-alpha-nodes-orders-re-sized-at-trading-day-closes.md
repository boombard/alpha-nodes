---
id: TASK-221
title: 'Execution 2: alpha-nodes orders, re-sized at trading-day closes'
status: Done
assignee: []
created_date: '2026-12-13T03:48:19Z'
updated_date: '2026-12-14T00:53:29Z'
labels:
  - portfolio
milestone: m-17
dependencies:
  - TASK-220
ordinal: 214000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Planned in TASK-219 (user rulings, 2026-12-13). Second task of the execution layer. On the day the user trades, the trades are re-sized from fresh closes against the stored portfolio's fixed target weights and the user's current holdings. `order_ticket` (TASK-220) then adds the limit orders, and the ticket is printed and stored. CLI: `alpha-nodes orders`.

## Decisions (user, 2026-12-13)
- **Re-size on the trading day.** Target weights come from the stored `PortfolioResult` and are never recomputed. The trades are sized by the existing `trade_list` (one sizing code path) with quotes as of the trading day. Walk-forward rule: execution-day prices may size orders, never build the portfolio. `as_of` (default: today) must be on or after the portfolio's formation date, or the step raises `PortfolioError`.
- **Quotes.** Generalise `build._quotes` to take an explicit `as_of` and the symbol -> listing country map, so the build (as_of = formation date) and the orders step share it. The build's behaviour and tests stay unchanged. Lookback, unit conversion and fx are as today. The listing country comes from the campaign's stored `signal_scores` (the build's existing loader).
- **Bars for the offset.** The last `range_window` sessions of `high`, `low` and `close` on or before `as_of`, in major units (`units.to_major`), suspect bars set to NaN. These are read from the same price query as the quote (no second fetch).
- **Inputs.** `--portfolio ID` (default: `latest_portfolio` for the campaign), `--holdings PATH` (the current holdings; overrides the config's), `--account-value X` (overrides `spec.account_value` for this ticket only, since the account has moved since formation; recorded on the ticket), `--as-of DATE`, `--offline`, `--store`. `ExecutionSpec` comes from an optional `execution:` sub-block of the `portfolio:` block, held by `PortfolioBlock` like `holdings` and kept **out of** `PortfolioBlock.spec`, so existing `portfolio_id`s do not change.
- **Storage.** `<store>/portfolios/<campaign_id>/orders/<ticket_id>.json`. `ticket_id` is the first 16 hex characters of the content hash of (portfolio id, holdings, account value, as_of, execution spec). `OrderTicket` gains `ticket_id`, `portfolio_id` and `account_value`. The store gets `save_ticket` and `latest_ticket`.
- **Printout.** The placement note, then one row per order in placement order: side, symbol, shares (up to 4 decimals, trailing zeros trimmed, as the portfolio summary does), order type, limit level in the display unit with the unit, expiry and flags. Then skipped trades with reasons, cash left, worst-case cash with any shortfall note, other notes, and the JSON path last. Exit 2 on a `PortfolioError` or `PortfolioConfigError`.

## Interfaces
Consumes (TASK-220): `ExecutionSpec`, `Order`, `OrderTicket`, `order_ticket(...)`. Also `trade_list`, `latest_portfolio`, `load_block`/`read_holdings` and the build's score loader.

Produces:
- `alpha_nodes.portfolio.orders.build_orders(campaign_id: str, *, store_root: Path, sources: SourceStore, holdings: Sequence[Holding], execution: ExecutionSpec, as_of: date, portfolio_id: str | None = None, account_value: float | None = None, offline: bool = False) -> OrderTicket` (async if the quote path is async).
- `alpha_nodes.portfolio.store.save_ticket(store_root, ticket) -> Path`, `latest_ticket(store_root, campaign_id) -> OrderTicket | None`.
- `PortfolioBlock.execution: ExecutionSpec = ExecutionSpec()`.
- CLI `alpha-nodes orders CONFIG --campaign ID [--portfolio ID] [--holdings PATH] [--account-value X] [--as-of YYYY-MM-DD] [--store PATH] [--offline]`.

## Files
- Modify: `packages/alpha_nodes/src/alpha_nodes/portfolio/build.py` (`_quotes` with `as_of`, bars returned alongside; nothing else)
- Modify: `packages/alpha_nodes/src/alpha_nodes/portfolio/orders.py` (`build_orders`, render helper)
- Modify: `packages/alpha_nodes/src/alpha_nodes/portfolio/models.py` (`OrderTicket` id fields)
- Modify: `packages/alpha_nodes/src/alpha_nodes/portfolio/store.py`, `packages/alpha_nodes/src/alpha_nodes/portfolio/config.py`, `packages/alpha_nodes/src/alpha_nodes/cli.py`
- Create: `packages/alpha_nodes/tests/portfolio/test_orders_build.py`, `packages/alpha_nodes/tests/portfolio/test_orders_cli.py`. Modify: `packages/alpha_nodes/tests/portfolio/test_build.py` and `packages/alpha_nodes/tests/portfolio/conftest.py` only as the `_quotes` change needs.
- Modify: `documentation/design/finance/portfolio.md` (Orders section: the orders step, storage, config) and `documentation/operations.md` (the `alpha-nodes orders` line next to Portfolio, with the monthly routine: update holdings, run orders, place sells, then buys)
- Generated, only if a schema-hash or build-info test requires it: `packages/alpha-nodes-ui/src/generic/types/contracts.ts`, `packages/alpha_nodes/src/alpha_nodes/web/app/BUILD_INFO.json`

## Steps
1. Tests first, on the existing offline store fixtures (no network): `test_orders_resized_at_as_of_close` (a price move between formation and as_of changes the shares, and the weights are unchanged), `test_orders_as_of_before_formation_raises`, `test_orders_account_value_override`, `test_orders_latest_portfolio_default`, `test_ticket_id_stable_for_same_inputs`, `test_execution_block_not_in_portfolio_id` (adding `execution:` leaves `portfolio_id` unchanged), `test_build_quotes_unchanged` (the build still quotes at the formation date), and CLI tests for the printout order, the pence display and exit 2 on a missing portfolio.
2. Implement.
3. Update portfolio.md and operations.md.
4. Demo, with the user, before review: run `alpha-nodes orders` on the MVP campaign (TASK-214) with a toy holdings file. The user checks one GB and one US level against the IG ticket (pence vs pounds, accepted decimals) and that a Day order placed out of hours is accepted for the next session. Record the result in the task notes and fix the display rule if the ticket disagrees.
5. `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.

## Out of scope
- UI (TASK-222), recording fills or reconciling holdings after trading, automated order placement.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 alpha-nodes orders re-sizes the stored portfolio's fixed target weights with closes as of the trading day (as_of before the formation date raises) and prints the order ticket in placement order, JSON path last
- [x] #2 Tickets are stored under portfolios/<campaign>/orders/ with a stable content-hash id; the execution: sub-block and --account-value never change portfolio_id
- [x] #3 The build's quotes and tests are unchanged; portfolio.md and operations.md describe the step and the monthly routine; the user has checked one GB and one US level against the IG ticket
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
From TASK-220: order_ticket takes keyword-only holdings=...; pass real holdings or cash_left ignores existing positions. Check GBp pence display of GBP listings in the demo.

Worker: dispatch ctx_325f95363135, worktree task-221

round 2 sent: 1 finding (user: IG has no fractional shares, set GB false). Demo: GB limits in pence, 2 dp, Day OK (MOON 217.00 x101); US level and out-of-hours Day unchecked

Demo 2026-12-14 (user, US after hours): IG preview EBAY BUY 14 limit 107.36 USD Day accepted: USD limit 2 dp, whole shares, consideration GBP 1,172.06 = USD 1,503.04, FX fee 0.7% (matches fx_bps 70), commission 0, 'likely to execute immediately'. Out-of-hours Day order accepted at preview; next-session handling not shown by the preview. AC #3 demo done.

round 3 sent: IG Day (not All Sessions) expiry in the routine and docs
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: `alpha-nodes orders` CLI and build_orders: re-sizes the stored portfolio's trades at a trading-day close (--as-of, default today; before formation exits 2), passes real holdings into trade_list and order_ticket, saves tickets in the store (stable ticket_id; execution block not part of portfolio_id), latest_ticket, --account-value override, GBp pence display, prints placement order with the JSON path last. store.get_portfolio added; _quotes also returns bars (query widened to 2*range_window days; >14-day-old close still gives no quote). portfolio.md and operations.md updated. 17 new tests. Full suite 2990 passed, ruff and pyright clean.

Rounds: 3 (round 3 from the user's IG expiry options: routine, portfolio.md and PLACEMENT_NOTE say expiry Day, not Day (All Sessions), place in market hours; round 1 review: NO FINDINGS; round 2 from the user's IG demo: IG UK takes no fractional shares, so runs/mvp.yaml sets fractional GB false, with portfolio.md, mvp-demo.md, the FRACTION_DP docstring and test_shipped_run_configs updated; approved outside the Files list).
Verdict: ready for human review. Demo (2026-12-14): IG takes GB limits in pence, 2 dp, Day (MOON 217.00 x101, SDRT 0.5%); our limit is marketable.

Open points:
1. US demo done 2026-12-14 (after US hours): EBAY BUY 14 limit 107.36 USD Day accepted at preview (USD 2 dp, whole shares, FX fee 0.7% = fx_bps 70). Next-session handling of an out-of-hours Day order is not shown by the preview; confirm on the first real order. Command: run in the task-221 worktree
   `uv run alpha-nodes orders runs/mvp.yaml --campaign campaign-97efddc675fa --holdings <toy_holdings.yaml> --store /Users/guy/projects/alpha-nodes/.lensgraph [--as-of YYYY-MM-DD] [--offline]`
2. OrderTicket gains campaign_id (save path); ticket_id/campaign_id/portfolio_id default empty on a bare order_ticket().
3. _quotes signature changed to return (quotes, notes, bars); no-quote note now says "near the quote date".
4. render_ticket takes base_currency from the config block (nit: could come from the stored spec).
5. latest_ticket orders by as_of then file mtime (no created_at); loads every ticket in the folder.
6. contracts.ts / BUILD_INFO.json untouched: TASK-222 mirrors the models.

Landed 00f944a..00f944a on main
<!-- SECTION:FINAL_SUMMARY:END -->
