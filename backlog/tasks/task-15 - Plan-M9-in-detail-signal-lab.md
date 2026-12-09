---
id: TASK-15
title: 'Plan M9 in detail: signal lab'
status: Done
assignee: []
created_date: '2026-11-23T08:03:33Z'
updated_date: '2026-12-08T03:38:52Z'
labels:
  - plan
  - sketch
milestone: m-9
dependencies:
  - TASK-107
references:
  - documentation/design/finance/evaluation.md
type: task
ordinal: 15000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Plan the signal lab (milestone m-9, restructured 2026-12-08). Scope, first task and demo gate are in the milestone file.

The first task to create is the **library evaluation** (a research task, not code): survey factor-research tooling against writing our own (alphalens-reloaded looks thinly maintained; find the alternatives), on maintenance and activity (commits, issues, releases, maintainers), licence, Python 3.13 / pandas 3 support, dependency weight, statistical correctness (Newey-West or similar for overlapping returns), group-wise ranking, and fit with the numpy-kernel and pydantic/pandera conventions. It ends with a recommendation the user approves, and a spike reproducing a known result (positive pre-2009 momentum spread in US large caps). Detail the remaining tasks only after that decision.

Expected shape after the evaluation: shared foundations (point-in-time price panel loader from the source store, forward returns, peer-rank kernel, metrics), the lab CLI or notebook, and the demo. Package placement: its own workspace package or optional dependency group, so the app does not carry research dependencies. The peer-rank kernel and metrics are reused by M10 and M12, so they live in `alpha_nodes` proper.

Open questions the lab should answer are listed in documentation/research/price-behaviour.md (proposed tasks).

Design refs: design/finance/evaluation.md (Evaluation), design/finance/lenses.md (Calculation layers), design/finance/providers.md (Prices and point-in-time), overview.md D9, D20, D24.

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
TASK-14 planning (2026-11-30): plan TASK-39 (delisted detection) here; as-of backtests over old universes meet dead tickers. The user kept it out of M7.

2026-12-05: frontend milestone inserted as M8 (documentation/design/frontend.md); this milestone is now M9. Depends on TASK-93 (Plan M8) until M8's final task exists. Sketched M8.x task names below are M9.x.

2026-12-08: restructured. The old M9 (as-of runs and lens backtests) is now M12 (TASK-124, which carries its sketched tasks, TASK-39 and the reviewer check); TASK-16 moved to M12, TASK-17 to M11. This task now plans the signal lab.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Planned M9 up to the library decision: created TASK-126 (M9.1 library evaluation and momentum spike) and TASK-127 (plan, detail the rest of M9 after the user approves the recommendation); re-pointed TASK-122 at TASK-127; updated the plan doc's milestone table and graph. New tasks approved by the user (2026-12-08).
<!-- SECTION:FINAL_SUMMARY:END -->
