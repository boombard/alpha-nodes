---
id: TASK-214
title: >-
  MVP.14 MVP config and demo gate: live ranked Europe + US run to portfolio
  weights
status: Done
assignee: []
created_date: '2026-12-12T05:21:13Z'
updated_date: '2026-12-13T08:20:45Z'
labels:
  - finance
  - demo
  - portfolio
milestone: m-16
dependencies:
  - TASK-202
  - TASK-204
  - TASK-205
  - TASK-211
  - TASK-213
  - TASK-226
ordinal: 208000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Part of milestone m-16; the **demo gate**. One config that runs the whole MVP workflow: a ranked Europe + US campaign on Haiku, then the portfolio, reviewed in the app. Live spend needs the user's go at each step (memory: minimal live LLM checks).

## Decisions taken in planning (user, 2026-12-12)
- Screen: GB, DE, NL, AT, US on `broker: ig_uk_share_dealing`, `min_mcap_usd: 3.0e8`, `min_adv_usd: 1.0e6`, `top_n_by_mcap: {US: 500}`; the same screen (YAML anchor) for `peer_distribution`, `fundamental_peer_distribution` and the population.
- Strata `[un_region, sector]`, `quotas: {total_min: 40, mode: nested, levels: [{attr: un_region, mode: explicit, per_value: {Europe: 20, Americas: 20}}, {attr: sector, mode: proportional}]}`.
- `draw: {node: signal_scores}` with the four signals; evidence from the lab notes (cite each: research/signal-lab-momentum.md, signal-lab-us-broad.md, signal-lab-candidates-run.md; post-2009 or most recent window, `window_end` before today); priors at half of momentum's IC per market, `source: prior:mvp-2026-12-12`; `blend` defaults (shrink 0.25, prior cap 0.4).
- Stages and acceptance as `runs/live_full.yaml` (momentum_context, then quality_value with its gate; evidence floor; reviewer with no brief priorities); brief purpose updated to UK, European and US equities.
- Budget: `max_llm_cost_usd: 10`, `max_evaluated: 600`, `batch_size: 20`. Profile `dev` (Haiku 5.5, low effort); no change to defaults.
- `portfolio:` block with the defaults (GBP, account 50,000, cap 10%, 20 names, sector cap 25%, weekly 104-week covariance) and `cost:` from the IG cost research note.

## Files
- Create: `runs/mvp.yaml`, `documentation/research/mvp-demo.md` (the run log: campaign id, cost, funnel per cell, shortfalls, portfolio summary, what looked wrong; screenshots under `documentation/research/mvp-demo-screenshots/`)
- Modify: `documentation/operations.md` (how to run the MVP workflow end to end), `documentation/research/README.md` (index row), `documentation/README.md` (one line: the MVP workflow and where it is described)

## Steps
1. Validate offline: `uv run alpha-nodes campaign runs/mvp.yaml --store <main checkout>/.lensgraph` validation path (or a dry plan) so config errors surface with no spend. Fetch-heavy steps go to the main checkout's store, one at a time (workflow.md, Worktree setup); ask the coordinator for a store turn.
2. Warm the data with no LLM: run the draw's score node only (both peer distributions over the full screen); report fetch time, screen sizes per country, excluded counts, and the top 20 by composite per region. **Ask** before step 3.
3. Pilot: the same config with `max_llm_cost_usd: 0.50`; report cost per candidate and the funnel. **Ask** before step 4.
4. Full run at the USD 10 cap; then `uv run alpha-nodes portfolio runs/mvp.yaml --campaign <id> --store <main>/.lensgraph`.
5. `uv run alpha-nodes serve`, review the campaign and Portfolio tabs; screenshots.
6. Write mvp-demo.md; list follow-ups as proposed tasks (titles only) in the note, not in the backlog.
7. `uv run pytest -m ""`, ruff, pyright.

## Demo gate (user signs off)
A campaign that drew best-first within each region x sector cell, about 40 accepted (shortfalls named), a portfolio of up to 20 names with weights, sector and region split, trade list and costs, shown in the app; total LLM cost within USD 10.

## Out of scope
Backtesting (M13); changing lens prompts or gates (findings become proposed tasks).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 runs/mvp.yaml configures the ranked, nested-quota Europe + US campaign and the portfolio block
- [x] #2 Score-only warm-up and a USD 0.50 pilot run before the full run, each after the user's go
- [x] #3 The full run stays within USD 10 and its portfolio is shown in the app
- [x] #4 documentation/research/mvp-demo.md logs the run, cost, funnel, shortfalls and portfolio with screenshots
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
USER RULING 2026-12-13 (from TASK-205 review): the cost: block uses the IG worst-case flat fees, flat_fee GB 8.0 and US 10.0 (the note's GBP 0 only holds with 3+ trades in the previous month); other figures as in documentation/research/ig-dealing-costs.md.

IG ORDER TICKET FINDINGS 2026-12-13 (user tests; for the cost: block and the demo):
- Fractional: UK listings allow fractional buys (Value GBP); US listings are whole shares only (Value rounds down; a value below one share gives 0). EU untested. Fractional sizing for GB is TASK-217; set cost.fractional GB true here once it lands.
- FX fee 0.7% confirmed on the ticket (fx_bps 70 per side stands).
- Spread: a US stock showed bid 1044.82 / ask 1075.92 (~2.9%, ~150 bps per side), probably out of hours (the stock trades Day (All Sessions)). The US 10 bps assumption is unverified; re-check a spread in the US core session (14:30-21:00 UK) before the demo.
- Fees: a US sell preview showed US$0.02 charges (regulatory fee), no commission. This does not lift the worst-case ruling (flat_fee GB 8.0, US 10.0).
- Orders: Limit/Market/Stop; expiry Day, Day (All Sessions), IOC, GTC. Trade lists are executed days later; a limit-price or cash buffer is undecided (out of scope of TASK-217).

Worker: dispatch ctx_54dee15fd20b, worktree task-214

USER RULING 2026-12-13: demo run at pilot budget max_llm_cost_usd 0.20 (not 10); no separate 0.50 pilot; shortfall vs ~40 accepted named as budget-limited

User go 2026-12-13: warm-up, then the USD 0.20 live run without a further ask

round 1 sent: 4 findings

User 2026-12-13: keep open; once TASK-226 (IC pooling + region cap) is in review, rebase TASK-214 onto it, set blend.pool_markets and portfolio.region_cap in runs/mvp.yaml, rerun the demo at USD 0.20. Cost overrun 0.22 vs 0.20 accepted (keep). TASK-200 gate: not yet.

round 3 sent: rebased onto TASK-226 (4f93ff4); set pool_markets 0.5, region_cap 0.6; rerun at USD 0.20; squashed head ce07467

round 3: rerun campaign-e9380091b553, portfolio 32e3d0d4557648bc (19 names, Europe 60/Americas 40, region cap binds). Worker mistakes: an unchanged-config rerun spent another USD 0.22 and overwrote campaign-764152a4eee0's stored result; it killed the user's app server on port 8765

round 4 sent: 5 findings (head 9ebd405)

User 2026-12-13: rerun with un_subregion quotas 12/12/16 and region_caps 0.3/0.3/0.4 once TASK-226 round 3 is reviewed

round 5 sent: rebased onto TASK-226 1833b9a (squashed head f7189ae); un_subregion quotas 12/12/16, region_caps 0.3/0.3/0.4, rerun at USD 0.20

round 6 sent: 7 findings (head 362473c)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-214 summary (7 review rounds; verdict: approve for review, demo gate MET on rerun 2; stacked on TASK-226)

Worker: runs/mvp.yaml (GB/DE/NL/AT/US ranked nested-quota campaign, signal_scores draw with cited evidence + priors, strata [un_subregion, sector] with quotas Northern Europe 12 / Western Europe 12 / Northern America 16, blend.pool_markets 0.5, portfolio block with region_level un_subregion and region_caps 0.3/0.3/0.4, IG cost block), runs/mvp_warmup.yaml (score-only warm-up, wiring kept equal by test), shipped-config tests, documentation/research/mvp-demo.md + screenshots (run 1 kept as *-run1.png), operations.md MVP workflow, README indexes.

Run 1 (no pooling, no region cap): campaign-764152a4eee0, 60 evaluated, 36/40 accepted, USD 0.22; portfolio a031fe0762f8f738, 13 names all GB (US composites ~5x smaller via per-market IC). Led to TASK-226.
Rerun 1 (pooling + region_cap 0.6, un_region quotas 20/20): campaign-e9380091b553, 41 accepted (40 + 3 over-quota - 2 exhausted: Americas Utilities, Europe Real Estate); portfolio 32e3d0d4557648bc, 19 names, Europe 60 / Americas 40 (region_cap:Europe binds; max_weight binds on PAY.L, COST.L, MPE.L), max sector 21.5%, ex-ante vol 14.1%, trade cost GBP 482.06. Rerun LLM cost USD 0.00 (memo hits).
Rerun 2 (user: 30% UK / 30% continental / 40% Americas): campaign-97efddc675fa, USD 0.04, 124 evaluated, 38/40 accepted (exhausted: NA Utilities, NE Real Estate, WE Real Estate); portfolio a652c8d2a3d03978: 19 names in the target (17 non-zero, 15 ordered), target 30/30/40, held after whole-share rounding about 30.0/28.9/37.8 with cash about 3.3% (GWW and DB1.DE no order, ASML.AS and CRBN.AS weight 0), region caps bind on all three, sector_cap Industrials, max_weight on five names, vol 13.5%, trade cost GBP 455.91. HAVAS.AS dropped for return gaps.
Checks: full suite 2888 passed (round 1); shipped-config tests 10 passed, ruff + pyright clean (rounds 2-4).
Review findings: round 1 (4), round 4 (5 doc fixes on run accounting), round 6 (7 doc fixes + caps/quota invariant test); all fixed.

Open points:
- Worker mistake: a rerun with the unchanged config spent another USD 0.22 and overwrote campaign-764152a4eee0's stored result (now 130 evaluated / 41 accepted, portfolio 7b32af0a9ba83360). Task total LLM spend about USD 0.48 (0.22 + 0.22 mistaken + 0.00 + 0.04); each sanctioned run within the 0.20 per-run ruling except run 1's 0.22. Documented in mvp-demo.md section 7.
- Worker mistake: it killed the user's own `alpha-nodes serve` on port 8765; restart on the current code.
- Cost cap is checked between batches (0.22 vs 0.20 accepted by the user).
- Rulings: NL/AT mom_12_1 borrow DE IC 0.027 as prior; evidence window_end 2026-11-30 inferred from lab run dates; GB season_1y IC 0.021; US mom IC 0.007; pool_markets 0.5 chosen by the coordinator (user kept it); 30/30/40 split is the user's.
- Region split judged on target weights; the held split after rounding is reported next to it.
- Few continental names carry weight (three Western Europe names about 0.9% together); follow-up in mvp-demo.md section 6.
- Not verified: US spread re-check; EU fractional orders.
- Must land after TASK-226 (stacked).

Landed 8493f13..8493f13 on main
<!-- SECTION:FINAL_SUMMARY:END -->
