---
id: TASK-123
title: 'Plan M11 in detail: AI momentum lens'
status: Done
assignee: []
created_date: '2026-12-08T03:02:38Z'
updated_date: '2026-12-10T06:10:28Z'
labels:
  - plan
  - sketch
milestone: m-11
dependencies:
  - TASK-122
references:
  - documentation/design/finance/lenses.md
type: task
ordinal: 119000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Plan M11 (AI momentum lens) in detail. Scope and demo gate are in the milestone file. Get the user's ruling on D9 (backtesting a blinded AI lens) before planning the comparison. Distil the research notes into neutral principles (no names) for the prompt; glossary prompt notes carry field meanings. Fold in TASK-17 (repeatability).

Design refs: design/core/ai-nodes.md (AI nodes, guard rails, Glossary), finance.md (quality_value for the AI-lens pattern), overview.md D9.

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
Superseded: M11 was planned together with M10 in TASK-122 (user, 2026-12-10). M11 tasks: TASK-17 (M11.1), TASK-173..176.
<!-- SECTION:FINAL_SUMMARY:END -->
