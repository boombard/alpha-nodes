---
id: TASK-208
title: >-
  MVP.8 signal_scores shared node: peer percentiles and composite score per
  screen member
status: Done
assignee: []
created_date: '2026-12-12T05:21:05Z'
updated_date: '2026-12-13T01:28:43Z'
labels:
  - finance
  - portfolio
  - nodes
milestone: m-16
dependencies:
  - TASK-201
  - TASK-203
  - TASK-206
ordinal: 202000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Part of milestone m-16. A finance **shared node** `signal_scores` that turns the two existing peer distributions into each screen member's signal percentiles and one composite score. It feeds two consumers: the campaign's ranked draw (`draw: {node: signal_scores}`) and the portfolio's expected returns. It reads `PeerDistribution` values, never a lens output or a `PeerRankResult` (expected-returns.md 5.1: the portfolio step reads the underlying distributions; both rely on the same deterministic nodes, so lenses and the score never read each other's verdicts).

## Decisions taken in planning (user, 2026-12-12)
- Signals and evidence are node params, set in the run config: the MVP config lists `mom_12_1`, `season_1y` (markets: [GB]), `roic_pretax_mean`, `earnings_yield`; evidence per signal per market (measured ICs from the lab notes; priors = half of momentum's IC in that market, labelled `prior:mvp-2026-12-12`).
- Peer set per signal, the same rules the rank nodes use (design/finance/lenses.md): price fields among the member's listing-country group, pool fallback under `min_peers` (`choose_group`-style); fundamental fields among `sector@region`, fallback `sector@screen`, else no rank. Percentile with `kernels.cross_section.peer_percentile` over the chosen group's values (the member included, as a cross-section, not `rank_in_chain`'s candidate-excluded rule; say so in the docstring and the design doc).
- Composite per member: `unit_score` per signal (no rank -> 0), `blend_coefficients` with the member's market evidence, `composite`. A member with no ranked signal at all gets `composite = None` (drawn last).
- Market of a member = its listing country. Evidence for a market missing from the params means that signal is `unmeasured` there (weight 0, flagged).
- Memoized like the peer nodes: the salt includes both distributions' effective date and the params.

## Files
- Create: `packages/alpha_nodes/src/alpha_nodes/nodes/signal_scores.py`, `packages/alpha_nodes/tests/test_signal_scores.py`, glossary entries for any new citable field not already covered by the contracts task
- Modify: `packages/alpha_nodes/src/alpha_nodes/registry.py` (register the node), `documentation/design/finance/portfolio.md` (Signal scores section), `documentation/design/finance/lenses.md` (one line in Peer ranking: the portfolio reads the distributions, not the rank nodes)

## Interfaces
- Produces: `class SignalScoresNode(CalcNode)`: `name = "signal_scores"`, `scope = "shared"`, `inputs = {"peers": "peer_distribution", "fundamental_peers": "fundamental_peer_distribution"}`, `output = SignalScores`; params `signals: list[SignalSpec]`, `evidence: list[SignalEvidence]`, `blend: BlendSpec = BlendSpec()`. Output `SignalScores` with `symbols` = union of both distributions' members (sorted), `markets` and `sectors` from the groups and member attrs.
- Consumes: `PeerDistribution`, `PeerGroup`, `POOL_KEY`, `sector_group_key`, `SCREEN_WIDE`, `MIN_PEERS_DEFAULT` (peers.py); `kernels.cross_section.peer_percentile`; `kernels.portfolio.unit_score`, `blend_coefficients`, `composite`; the contracts' `SignalSpec`, `SignalEvidence`, `BlendSpec`, `SignalScores`; lensgraph `DrawScores` (ranked-draw task).

## Steps
1. Read design/finance/lenses.md (Peer ranking (M10), Fundamental peer ranking (M15)), nodes/peers.py, nodes/fundamental_peers.py, nodes/peer_rank.py.
2. Tests first (toy distributions built in the test, no store): `test_price_signal_ranked_within_country_pool_fallback`, `test_fundamental_signal_sector_region_then_screen_then_none`, `test_signal_restricted_to_markets` (season_1y scores only GB members), `test_composite_uses_market_evidence`, `test_prior_cap_applied`, `test_member_without_any_rank_composite_none`, `test_unmeasured_market_weight_zero_and_listed`, `test_satisfies_draw_scores_protocol`, `test_params_reject_lens_source` (only the two node sources validate), `test_parity_percentile_with_rank_node_rule_documented` (same group choice as the rank nodes for a member; percentile basis difference asserted and explained).
3. Implement and register.
4. Docs: the node, the peer rules, why it reads distributions, how evidence is keyed.
5. `uv run pytest -m ""`, ruff, pyright.

## Out of scope
Measuring ICs (lab); the regression blend (M13); expected-return scaling (`mu` is built in the build task from `composite` and the dispersion).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 signal_scores reads both peer distributions and outputs SignalScores for every screen member
- [x] #2 Peer groups follow the rank nodes' rules (country then pool; sector@region then sector@screen then none)
- [x] #3 Composite uses each member's market evidence, the prior cap and market restrictions; no rank at all gives None
- [x] #4 The output satisfies lensgraph DrawScores; portfolio.md and lenses.md updated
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
Worker: dispatch ctx_803a4b57c86d, worktree task-208

worker stopped: Claude weekly usage limit (resets 2026-12-12T22:00Z); worktree left as is

round 1 sent: 2 findings (tests)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-208 review summary

Worker summary: finance shared node `signal_scores` (alpha_nodes/nodes/signal_scores.py, registered in registry.py) turns the price and fundamentals PeerDistribution values into each screen member's signal percentiles (price signals within the country pool with fallback; fundamentals sector@region, then screen, then none) and one composite score per member, using the unit_score / blend_coefficients / composite kernels with per-market SignalEvidence and the prior cap. It reads only PeerDistribution values, never a lens output or PeerRankResult. Output satisfies lensgraph DrawScores (feeds TASK-201's ranked draw). portfolio.md Signal scores section; lenses.md line. All 4 ACs met. Full suite 2741 passed in round 1; round 2 tests only, quick suite 2714 passed; ruff and pyright clean.

Rounds: 2. Round 1: 2 test findings (rename a misnamed test + memo-key-follows-inputs test; tests for unmeasured evidence, sign -1, no-region-group). Round 2: resolved, NO FINDINGS.

Verdict: ready for human review.

Open points:
1. A member present only in the fundamentals distribution has market unknown: no evidence, weight 0, so only neutral scores.
2. Parity with the rank nodes: a group qualifies with min_peers OTHER members holding a value (as rank_in_chain); the percentile equals percentile_among exactly, so the task's expected "basis difference" does not exist; the test asserts equality and the doc says so.
3. A fundamentals member with no sector@region group gets no rank even when its sector@screen group is big enough (copies the rank node's "region unknown" rule).
4. effective_date is the later of the two distributions.
5. memo_salt holds only params; distribution content and dates reach the memo key through input hashes (tested).
6. weights_used lists every signal per market with 0.0 for non-admitted; the unmeasured flag is derived downstream.
7. No new glossary entries.

Landed cdec09d..cdec09d on main
<!-- SECTION:FINAL_SUMMARY:END -->
