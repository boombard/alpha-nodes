---
id: TASK-124
title: 'Plan M12 in detail: as-of runs and lens backtests'
status: To Do
assignee: []
created_date: '2026-12-08T03:02:39Z'
updated_date: '2026-12-10T06:03:40Z'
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
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
