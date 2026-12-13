---
id: TASK-214
title: >-
  MVP.14 MVP config and demo gate: live ranked Europe + US run to portfolio
  weights
status: In Review
assignee: []
created_date: '2026-12-12T05:21:13Z'
updated_date: '2026-12-13T04:58:03Z'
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
- [ ] #1 runs/mvp.yaml configures the ranked, nested-quota Europe + US campaign and the portfolio block
- [ ] #2 Score-only warm-up and a USD 0.50 pilot run before the full run, each after the user's go
- [ ] #3 The full run stays within USD 10 and its portfolio is shown in the app
- [ ] #4 documentation/research/mvp-demo.md logs the run, cost, funnel, shortfalls and portfolio with screenshots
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
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-214 summary (2 review rounds; verdict: approve for review, demo gate PARTLY MET)

Worker: runs/mvp.yaml (GB/DE/NL/AT/US ranked nested-quota campaign, signal_scores draw, cited evidence + priors, portfolio + IG cost blocks), runs/mvp_warmup.yaml (score-only warm-up, wiring kept equal to mvp.yaml by test), shipped-config tests, documentation/research/mvp-demo.md + screenshots, operations.md MVP workflow, README indexes.
Run: warm-up 20261213T040337-481013 (17 min, 1054 members, no failures); campaign-764152a4eee0 evaluated 60, accepted 36/40 (Americas 18, Europe 18), USD 0.22 vs the 0.20 cap (user ruling; checked between batches); portfolio a031fe0762f8f738 shown in the app.
Checks: full suite 2888 passed (round 1), shipped-config tests 10 passed (round 2), ruff + pyright clean.
Round 1 findings (4, all fixed): budget test pinned 0.20; cost block untested; warm-up config uncommitted; no gate verdict in the demo note.

Open points:
- Portfolio: 13 names, all GB. mu = D x composite and composites scale with per-market IC (US ~0.015 vs GB ~0.08), so US and continental names get no weight; the region split of the gate is not met. Follow-ups proposed in mvp-demo.md section 6.
- Cost 0.22 vs 0.20 cap: the cap is checked between batches.
- Budget-limited shortfalls: Americas Financials, IT, Utilities; Europe Consumer Discretionary, Materials, Real Estate.
- Rulings: NL/AT mom_12_1 borrow DE IC 0.027 as prior; evidence window_end 2026-11-30 inferred from lab run dates; GB season_1y IC 0.021 (post-2009); US mom IC 0.007 (US_broad post-2009).
- Not verified: US spread re-check (task notes); EU fractional orders untested.
- Approved outside Files: test_shipped_run_configs.py, runs/mvp_warmup.yaml.
<!-- SECTION:FINAL_SUMMARY:END -->
