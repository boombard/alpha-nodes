---
id: TASK-125
title: 'Plan M13 in detail: portfolio construction and backtest'
status: Done
assignee: []
created_date: '2026-12-08T03:02:39Z'
updated_date: '2026-12-15T03:27:08Z'
labels:
  - plan
  - sketch
milestone: m-13
dependencies:
  - TASK-199
  - TASK-214
references:
  - documentation/design/finance/evaluation.md
type: task
ordinal: 121000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Plan M13 (portfolio construction and backtest) in detail. Scope and demo gate are in the milestone file. The first task to create is the **library evaluation** (research, not code): optimisation and portfolio-backtest libraries (e.g. skfolio, riskfolio-lib, PyPortfolioOpt, bt, and others the survey finds) against writing our own, on maintenance and activity, licence, Python and pandas versions, dependency weight, correctness and fit; ends with a recommendation the user approves. Expected-return inputs are deterministic (ranked scores x measured IC), never AI output.

Design refs: design/finance/evaluation.md (Evaluation), overview.md (goals).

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
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-12-12: m-16 (MVP) builds M13.2, M13.4, part of M13.3, M13.5 and M13.7 as one live formation date (TASK-203, 206, 207, 209, 210). Plan only the rest here (backtest loop and metrics, report, demo, walk-forward arms) on top of those contracts, after the m-16 demo gate (TASK-214).

TASK-219 (2026-12-13): execution uses Day marketable limits (TASK-220/221), so the backtest should assume the fill is at the execution-day close plus cost (execution delay as a parameter), with no non-fill model. Revisit if TASK-223 changes the order rule.

M13 fill assumption (from TASK-220): see design/finance/portfolio.md, Orders
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Planned 2026-12-15 (with TASK-124): TASK-257..267, walk-forward portfolio backtest outside the graph. User rulings: price-only backtest (mom_12_1, season_1y; fundamentals measured separately in TASK-180), candidates = top names per region quota by composite (24/24/32) with a whole-screen switch, M12 graph as-of mode parked, reports stored as immutable JSON under <store root>/backtest/ with a frame API, a read-only web Backtests view (TASK-267). Graph: 257 -> {258, 259, 260, 262}; {258, 259, 260} -> 261 -> {264, 265}; {261, 262} -> 263 -> 267; {263, 264, 265} -> 266 (demo gate, answers TASK-231).

Landed 5f28349..9a542c8 on main
<!-- SECTION:FINAL_SUMMARY:END -->
