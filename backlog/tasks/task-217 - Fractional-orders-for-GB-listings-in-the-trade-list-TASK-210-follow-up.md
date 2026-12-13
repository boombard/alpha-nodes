---
id: TASK-217
title: Fractional orders for GB listings in the trade list (TASK-210 follow-up)
status: Done
assignee: []
created_date: '2026-12-13T01:50:48Z'
updated_date: '2026-12-13T03:17:52Z'
labels:
  - portfolio
milestone: m-16
dependencies:
  - TASK-210
ordinal: 210000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Follow-up to TASK-210 (user tests on the IG share dealing order ticket, 2026-12-13). Both tickets offer a "Value GBP" quantity mode. On a US listing it only converts the GBP amount and rounds down to whole shares: a value below one share's price gives 0 shares. On a UK listing it buys fractional shares. EU listings (XETR, XAMS, XWBO) are untested, so they stay whole-share. TASK-210 sizes every order in whole shares. For GB listings that is too strict: a name where one share costs more than its target is skipped ("one share exceeds target"), and buys round down, leaving cash idle. Let the cost model say which listing countries allow fractional orders, and size those by value.

## Decisions
- `CostModel` gains `fractional: dict[str, bool]` (listing country -> fractional orders allowed). It defaults to empty, which means whole shares everywhere, so existing configs and the TASK-210 behaviour are unchanged. The MVP config (TASK-214) sets GB true, everything else false.
- `Trade.shares` becomes `float`. Whole-share countries still produce integral values. Fractional countries round shares down to `FRACTION_DP` (4 decimal places, a module constant in trades.py; IG publishes no precision, so it is an assumption, documented).
- In a fractional country: buys are sized by value, so "one share exceeds target" never applies there; partial sells may be fractional; a full exit sells the whole holding, fraction included (no stub left, unlike the whole-share path). `min_trade_value`, the flat fee, the cash funding order and the cut-to-fit rule are unchanged: the cut to what fits works in fractions instead of whole shares.
- Whole-share countries behave exactly as on main. The existing TASK-210 tests must pass unchanged.
- No limit-price or cash buffer in this task (see Out of scope).
- portfolio.md Trade list section: state the per-country fractional rule and the evidence (IG ticket test, UK fractional, US whole only, EU untested, 2026-12-13).

## Files
- Modify: `packages/alpha_nodes/src/alpha_nodes/portfolio/models.py` (`CostModel.fractional`, `Trade.shares: float`, docstrings)
- Modify: `packages/alpha_nodes/src/alpha_nodes/portfolio/trades.py`
- Modify: `packages/alpha_nodes/tests/portfolio/test_trades.py` (and `test_models.py` if the model tests need it)
- Modify: `documentation/design/finance/portfolio.md` (Trade list section)
- Generated, only if a schema-hash or build-info test requires it: `packages/alpha-nodes-ui/src/generic/types/contracts.ts`, `packages/alpha_nodes/src/alpha_nodes/web/app/BUILD_INFO.json`

## Steps
1. Tests first: `test_fractional_country_buys_by_value` (a GB name whose share price exceeds its target is bought as a fraction, not skipped), `test_whole_share_country_unchanged_with_fractional_config` (a US name in the same run keeps whole shares and the one-share skip), `test_fractional_full_exit_sells_whole_holding`, `test_fractional_cut_to_fit_uses_fractions` (the last affordable GB buy is cut to a fraction that fits, flat fee included), `test_fraction_rounds_down_to_fraction_dp`, `test_fractional_default_is_whole_shares`.
2. Implement in models.py and trades.py.
3. Update portfolio.md.
4. `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.

## Out of scope
- A limit price or cash buffer for price moves between the trade list and placing orders (IG offers Limit orders with Day expiry; a separate decision).
- Testing EU listings for fractional support, and any change to the spread assumptions (noted on TASK-214).
- Anything in TASK-211..213. If they have already consumed `Trade.shares: int`, adjust only what the type change breaks.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Countries marked fractional in CostModel get value-sized fractional buys, fractional partial sells and full exits of the whole holding; one-share-exceeds-target never applies there
- [x] #2 Whole-share countries and an empty fractional map behave exactly as before (TASK-210 tests unchanged); portfolio.md states the per-country rule and the IG evidence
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
Worker: dispatch ctx_43e51cfba51b, worktree task-217
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-217 summary (coordinator)

Worker summary: CostModel gains `fractional` (listing countries that trade fractional shares; empty by default, so every country trades whole shares). In a fractional country, trade_list buys by value with shares floored to FRACTION_DP, and partial sells are fractional. A full exit sells the whole holding. Cut-to-fit uses fractions, and the one-share skip never applies. Trade.shares widens from int to float. portfolio.md's Trade list section states the per-country rule and the IG evidence. The existing TASK-210 tests pass unchanged. 7 tests added.

Rounds: 1 (no findings). Checks: pytest -m '' 2830 passed, 1 skipped; ruff and pyright clean.
Verdict: good.

Open points:
- Trade.shares is now a float: whole-share countries still give integral values, but anything that formats shares (TASK-211's CLI summary, TASK-212/213 views) must show fractions. TASK-211's worker has been told.
- Partial sells in a fractional country floor to FRACTION_DP (the whole-share path uses round()), so a sell can be up to 0.0001 share smaller than the exact value.
- A fractional buy that floors to 0 is labelled 'below minimum trade'; with min_trade_value == 0 it shows as 'insufficient cash' (edge case, no config hits it).
- ruff format touched existing lines in trades.py and test_trades.py.

Landed b0ebe89..b0ebe89 on main
<!-- SECTION:FINAL_SUMMARY:END -->
