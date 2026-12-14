---
id: TASK-227
title: MVP.16 Diagnose the thin continental weight in the 30/30/40 MVP portfolio
status: Done
assignee: []
created_date: '2026-12-13T09:36:06Z'
updated_date: '2026-12-14T00:41:49Z'
labels:
  - finance
  - portfolio
  - research
milestone: m-17
dependencies: []
references:
  - documentation/research/mvp-demo.md
  - documentation/design/finance/portfolio.md
ordinal: 220000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Follow-up to the MVP demo rerun 2 (TASK-214, documentation/research/mvp-demo.md sections 6 and 8). The Western Europe bucket reaches its 30% cap, but the weight is uneven. DRW3.DE (10.0), BAMNB.AS (7.5), STR.VI (5.0) and GFT.DE (4.0) take most of it. ASML.AS and CRBN.AS have a target weight of 0.0 and DB1.DE has 0.9, so those three carry about 0.9% together. HAVAS.AS was dropped for gaps in its returns. 12 of 12 Western Europe quota names were accepted, so the campaign supplied the names. This task finds out why the optimiser leaves some of them out, and whether that is thin supply, a skew in `mu` (expected returns) or a side effect of the constraints. It recommends a fix but does not build one.

## Decisions taken in planning (coordinator, 2026-12-13)
- **Diagnosis only, no live LLM spend.** Every comparison is a portfolio-only rerun (`uv run alpha-nodes portfolio <config> --campaign campaign-97efddc675fa --store <worktree store>`) on the stored campaign, or an offline read of its stored `signal_scores`. A wider campaign (for example more Western Europe quota) is proposed in the note, and runs only with the user's go and budget.
- **Use the worktree's own `.lensgraph` clone**, never the main checkout's store. Do not start or stop any server you did not start.
- **No change to library code, `runs/mvp.yaml` or defaults.** Use variant configs under the scratchpad and do not commit them; quote their diffs in the note.

## Files
- Create: `documentation/research/mvp-continental-weight.md`
- Modify: `documentation/research/README.md` (index line), `documentation/research/mvp-demo.md` (section 6: link the note next to the follow-up bullet)

## Steps
1. For each of the 19 names in portfolio `a652c8d2a3d03978`, plus HAVAS.AS, tabulate:
   - market and sub-region
   - composite and the per-signal contributions, with the pooled and unpooled IC coefficients (NL/AT borrow DE's `mom_12_1` prior)
   - `mu`, ex-ante volatility and the largest correlations with names already held
   - target weight, order or no-order reason, and share price in GBP
   
   Read these from the stored results; do not recompute them by hand. Say in the note where each number came from.
2. Run portfolio-only variants on campaign-97efddc675fa and record names, weights, region and sector split, binding constraints, volatility and trade cost for each:
   - (a) rerun 2 as shipped, as the baseline
   - (b) `pool_markets` 0 and 1
   - (c) Western Europe cap 0.2 with Northern Europe 0.4
   - (d) `max_weight` lowered so no single name can take 10%
   - (e) no sector cap
   - (f) `top_n_equal` policy
3. Attribute the near-zero names to one or more causes, with evidence from steps 1 and 2:
   - low `mu`, from composite or IC
   - covariance and diversification
   - binding caps crowding them out
   - whole-share rounding (ASML.AS price against target size)
   - return gaps
   - thin supply
4. Write the note:
   - config, method, the tables, the attribution, and a recommendation (config change, code change or a wider campaign, with an estimated LLM cost if any)
   - proposed follow-up task titles
   
   Keep measurements in the note; design docs are untouched.

## Out of scope
- Library code changes, new switches, UI changes.
- Any live campaign or LLM call.
- Changing the shipped `runs/mvp.yaml` (a recommended change goes in the note for the user to decide).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Per-name table for the 19 target names plus HAVAS.AS with composite, per-signal contributions, mu, volatility, target weight and order outcome, each sourced from stored results
- [x] #2 Portfolio-only variants (a)-(f) on campaign-97efddc675fa recorded with names, weights, splits, binding constraints, vol and trade cost; no LLM spend
- [x] #3 Each near-zero Western Europe name (ASML.AS, CRBN.AS, DB1.DE) and HAVAS.AS is attributed to a cause with evidence
- [x] #4 documentation/research/mvp-continental-weight.md gives a recommendation and follow-up titles, and is linked from the research README and mvp-demo.md section 6
- [x] #5 No library code, shipped config or design doc changes; the main checkout's store is untouched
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
Worker: dispatch ctx_420fab19161c, worktree task-227

round 1 sent: 2 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: diagnosis note documentation/research/mvp-continental-weight.md (per-name table of 19 names + HAVAS.AS; variants a, b0/b1, c, d 0.08/0.07/0.05, e, f plus extras x, y, z, g, h; no LLM spend), linked from research/README.md and mvp-demo.md section 6. Attribution: supply is not thin. ASML.AS and CRBN.AS sit 1.1 and 0.2 bp/month below the weight-setting level (low mu at the margin; whole-share rounding follows from it); DB1.DE is a residual under the 500 min trade; HAVAS.AS has one leading NaN return (listed 2024-12-16) that complete() does not fill, so it fails min obs. Recommendation: max_weight 0.07 (d2) is the cheapest lever for a more even continental book (7 WE names, vol 13.1%, +GBP 33 trade cost); top_n_equal (f) is the alternative. 6 follow-up titles in the note. No code, config or design doc changed; main store untouched.

Rounds: 2 (round 1: 2 wording findings, the d3 infeasibility reason and the DB1.DE "enters" wording; both fixed).
Verdict: ready for human review. Checks green (2954 passed, 2 skipped; ruff, pyright clean).

Open points (deferred rulings):
1. pool_markets variants (b) recomputed composites from stored percentiles with SignalScoresNode._coefficients (reproduces stored composites at 0.5); the CLI can't vary pooling. If wrong, only the b rows change.
2. max_weight 0.05 infeasible (Industrials 6 names x 5% clipped to 25%), so d runs 0.08 and 0.07 plus an infeasible row.
3. Scratch harness and variant configs not committed (section 7 lists the one-line changes).
4. The cost estimate of USD 0.10-0.15 for a wider campaign rests on 0.0037 per evaluated candidate (mvp-demo section 2).
5. The note's 6 follow-up titles are not yet backlog tasks: the user decides which to create (and whether to switch to max_weight 0.07).

Landed 972638a..972638a on main
<!-- SECTION:FINAL_SUMMARY:END -->
