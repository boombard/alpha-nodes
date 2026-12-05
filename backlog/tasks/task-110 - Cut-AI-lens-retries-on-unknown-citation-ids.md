---
id: TASK-110
title: Cut AI lens retries on unknown citation ids
status: In Progress
assignee: []
created_date: '2026-12-05T23:03:43Z'
updated_date: '2026-12-05T23:58:15Z'
labels:
  - core
dependencies: []
references:
  - documentation/design/core.md
priority: low
type: enhancement
ordinal: 106000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
In TASK-80 pilot 3 (campaign-45dc4bad6ec1), 13 of 36 quality_value calls retried. The biggest cause was unknown citation ids (8): the model cites `annual_fundamentals.<field>`, but frame inputs have no per-field ids. Each retry costs a model call and slows the run. The rejection texts are recorded in each verdict's provenance (`rejections_from`, ai.py) and in the run reports.

## Approach
1. Collect every guard-rail rejection from the stored pilot 3 and 4 run reports, and classify the unknown-citation ones by pattern.
2. Pick the fix that matches how the model naturally cites. Options:
   - make frame columns citable as `<input>.<column>` when the column exists, so the cited value resolves to the column of the latest row, or to the whole column;
   - render frame headings so the citable id is explicit;
   - make the retry message list the valid ids for that input.

   Choose with care for the citation-lineage contract (core.md, Citations), and keep lensgraph generic.
3. Update core.md.

## Files
- Modify: `packages/lensgraph/src/lensgraph/ai.py`, `packages/lensgraph/src/lensgraph/context.py`, the citation-validation module the guard-rail uses, `documentation/design/core.md`; `packages/lensgraph-ui/fixtures/toy-run.json` (regenerate only)
- Tests: `packages/lensgraph/tests/test_ai_lens.py`, the context-rendering tests, the citation tests

## Steps
- [ ] Classify the stored rejections (Approach 1); put the counts in the task notes via your summary.
- [ ] Failing tests first for the chosen fix.
- [ ] Implement; update core.md.
- [ ] `uv run pytest -q`, ruff, pyright.
- [ ] Commit: `fix(lensgraph): fewer unknown-citation retries (TASK-110)`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The unknown-citation retries in the stored M7 pilot runs are classified by cause with counts
- [ ] #2 The chosen fix (citable ids the model expects, or clearer rendering or rule text) is implemented in lensgraph without finance concepts, with tests
- [ ] #3 A replayed or FunctionModel test shows the most common bad citation pattern no longer triggers a retry, or is rejected with a message that names the valid ids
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
Worker: dispatch ctx_6528ccbabdd6, worktree task-110

round 1 sent: 2 findings (head adcec1d)
<!-- SECTION:NOTES:END -->
