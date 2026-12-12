---
id: TASK-122
title: 'Plan M10 in detail: peer ranking in lenses'
status: Done
assignee: []
created_date: '2026-12-08T03:02:38Z'
updated_date: '2026-12-10T06:10:27Z'
labels:
  - plan
  - sketch
milestone: m-10
dependencies:
  - TASK-136
  - TASK-151
references:
  - documentation/design/finance/lenses.md
type: task
ordinal: 118000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Plan M10 (peer ranking in lenses) in detail, once M9's lab results are in. Scope and demo gate are in the milestone file. Decide with the user, using the lab results: the peer set (market, sector, liquidity floor; the universe screen's floor is the default candidate), minimum peer count and fallback, how the peer-distribution dataset is built and stored per as-of date, which fields get percentiles first, and the risk-profile gate. Update design/finance/lenses.md (v1 lenses) in the same change as the lens is replaced.

Design refs: design/finance/lenses.md (v1 lenses, Evaluation, Universe campaign), documentation/research/price-behaviour.md.

## How to do this task (coordinator/Opus, not a worker)
1. Re-read the milestone file, the design sections listed, the research notes in documentation/research/, and the code as it now stands.
2. Create this milestone's tasks with `backlog task create` in the format of task-1 to task-9:
   - Description sections: Files, Interfaces (Consumes/Produces with exact signatures), Steps (TDD, with test names and assertions), Out of scope.
   - Single-line ACs, `--dep` edges, the milestone, and labels.
   - The first task is a `contracts` task when the milestone introduces new shared interfaces.
   - Tasks that run concurrently touch disjoint files.
3. Re-point the next "Plan M…" task's dependency at this milestone's final task.
4. Get the human's approval of the new tasks before starting any of them.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Planned M10 and M11 together (user, 2026-12-10): TASK-165..176 plus TASK-17 detailed as M11.1. Rulings: peer set = listing country with the campaign screen floors, ranked market-wide; min 30 peers, pool fallback, else no rank; shared-scope peer_distribution node; fields mom_12_1, mom_6_1, rev_1m, season_1y, vol_252, max_dd_756; trim price_behaviour first (momentum-only), stage-0 gate removed; stance quartile -1/0/0/+1, conviction low; risk profile with gate built, off by default; market state from the peer set's equal-weight index; D9 amended to allow backtesting a blinded AI lens with a leakage probe; AI lens sees 12-1, 6-1, 1m reversal and season_1y percentiles plus market state. TASK-124 re-pointed at TASK-176.
<!-- SECTION:FINAL_SUMMARY:END -->
