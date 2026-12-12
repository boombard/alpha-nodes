---
id: TASK-210
title: MVP.10 Trade list from target weights, holdings and quotes
status: In Progress
assignee: []
created_date: '2026-12-12T05:21:08Z'
updated_date: '2026-12-12T06:23:12Z'
labels:
  - finance
  - portfolio
milestone: m-16
dependencies:
  - TASK-203
ordinal: 204000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Part of milestone m-16; this is M13.7 (library-evaluation-portfolio.md section 8). Turns target weights into the trade list a person executes by hand once a month (user-manual-monthly-trading: few positions, flat fees, execution a few days later).

## Decisions taken in planning (user, 2026-12-12)
- Account value from `PortfolioSpec.account_value` (GBP 50,000 assumption). Current holdings optional (fresh account = none).
- Sells first, then buys. Buys round down to whole shares; sells to whole shares, a full exit sells everything.
- A trade worth less than `min_trade_value` (base currency) is skipped with reason `below minimum trade`; a target too small to buy one share is skipped with `one share exceeds target`.
- Cost per trade = `flat_fee[country]` + value x `buy_bps|sell_bps[country]` / 1e4 + value x `fx_bps` / 1e4 when the listing currency is not the base currency. Prices are in major units (`Quote.price`; GBp converted by the caller with `units.py`).
- Turnover = sum of |trade value| / (2 x account value).
- Cash left after rounding is reported.

## Files
- Create: `packages/alpha_nodes/src/alpha_nodes/portfolio/trades.py`, `packages/alpha_nodes/tests/portfolio/test_trades.py`
- Modify: `documentation/design/finance/portfolio.md` (Trade list section)

## Interfaces
- Produces: `trade_list(target: TargetWeights, holdings: Sequence[Holding], quotes: Mapping[str, Quote], spec: PortfolioSpec) -> TradeList`; `load_holdings(path: Path) -> list[Holding]` (YAML list of `{symbol, shares}`)
- Consumes: contracts' `TargetWeights`, `Holding`, `Quote`, `Trade`, `SkippedTrade`, `TradeList`, `PortfolioSpec`, `CostModel`.

## Steps
1. Tests first: `test_fresh_account_buys_whole_shares`, `test_sells_before_buys_and_full_exit`, `test_min_trade_skipped_with_reason`, `test_one_share_exceeds_target_skipped`, `test_costs_flat_fee_bps_stamp_duty_fx`, `test_turnover_and_cash_left`, `test_missing_quote_skipped_with_reason`, `test_load_holdings_yaml`.
2. Implement.
3. portfolio.md Trade list section.
4. `uv run pytest -m ""`, ruff, pyright.

## Out of scope
Placing orders; limit prices; tax lots; the cost numbers themselves (the IG cost research task).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 trade_list sells first, buys whole shares, skips trades below the minimum with a reason
- [ ] #2 Costs combine flat fee, side and market bps (stamp duty on GB buys) and FX bps; turnover and cash left reported
- [ ] #3 load_holdings reads a YAML holdings file; portfolio.md Trade list section written
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_91d60260eac4, worktree task-210

round 1 sent: 6 findings (head 03dd907); ruling: full exits bypass min_trade_value, buys funded from cash

round 2 sent: 4 findings
<!-- SECTION:NOTES:END -->
