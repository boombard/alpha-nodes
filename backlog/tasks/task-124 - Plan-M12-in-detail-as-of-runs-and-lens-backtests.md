---
id: TASK-124
title: 'Plan M12 in detail: as-of runs and lens backtests'
status: Done
assignee: []
created_date: '2026-12-08T03:02:39Z'
updated_date: '2026-12-15T03:27:06Z'
labels:
  - plan
  - sketch
milestone: m-12
dependencies:
  - TASK-176
references:
  - documentation/design/finance/evaluation.md
type: task
ordinal: 120000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Plan M12 (as-of runs and lens backtests) in detail. Scope and demo gate are in the milestone file. Carried over from the old M9 plan (TASK-15 before 2026-12-08):
- M12.1 as-of mode end to end: `RunConfig.as_of`, store queries filtered by known_at, AI nodes disabled by default / `backtest_valid=false`, `pit_reliable` and `level_based` warnings or refusal.
- M12.2 evaluation: monthly as-of schedule, forward returns computed outside the graph, stances evaluated with the M9 lab metrics (rank IC on `stance_mean`, stance buckets, hit rate).
- M12.3 report + 5-year demo on a fixed universe.
- Plan TASK-39 (delisted detection) here: as-of backtests over old universes meet dead tickers.
- Does the reviewer earn its place? Compare forward returns of review-vetoed and referred candidates against accepted ones.
- Detail TASK-16 (aggregation v2) using this data.

Design refs: design/finance/evaluation.md (Evaluation, Prices and point-in-time), overview.md D9, D20.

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
Ruling (user, 2026-12-11, from TASK-176): M12 backtests the AI momentum_context lens anyway. Its as-of results get provenance.backtest_valid=false per the M11.5 probe verdict (D9; research/m11-ai-momentum-demo.md) and are reported as indicative only, next to the deterministic price_behaviour baseline. Today Verdict.backtest_valid defaults to true (verdict.py:68), so M12.1 must set it to false for this lens in as-of runs. A changed model or prompt needs a new probe.

TASK-186 (crash conditions on proper market indices, research) is in m-12: fold it into the M12 plan before the momentum_context backtest, since it may change the lens's market-state inputs and force a re-probe.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Planned 2026-12-15 together with M13 (TASK-125). User rulings: M12's lens-graph as-of mode is parked; the walk-forward backtest runs outside the graph in M13 (TASK-257..266) and its consistency with the live pipeline comes from the shared scoring function (TASK-258); lens evaluation moves to the deferred forward evaluation of live campaigns (doc-1, Next priorities). No M12 tasks created.

Landed 5f28349..9a542c8 on main
<!-- SECTION:FINAL_SUMMARY:END -->
