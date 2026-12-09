---
id: TASK-110
title: Cut AI lens retries on unknown citation ids
status: Done
assignee: []
created_date: '2026-12-05T23:03:43Z'
updated_date: '2026-12-06T00:06:04Z'
labels:
  - core
dependencies: []
references:
  - documentation/design/core/ai-nodes.md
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

   Choose with care for the citation-lineage contract (design/core/ai-nodes.md, Citations), and keep lensgraph generic.
3. Update design/core/ai-nodes.md.

## Files
- Modify: `packages/lensgraph/src/lensgraph/ai.py`, `packages/lensgraph/src/lensgraph/context.py`, the citation-validation module the guard-rail uses, `documentation/design/core/ai-nodes.md`; `packages/lensgraph-ui/fixtures/toy-run.json` (regenerate only)
- Tests: `packages/lensgraph/tests/test_ai_lens.py`, the context-rendering tests, the citation tests

## Steps
- [ ] Classify the stored rejections (Approach 1); put the counts in the task notes via your summary.
- [ ] Failing tests first for the chosen fix.
- [ ] Implement; update design/core/ai-nodes.md.
- [ ] `uv run pytest -q`, ruff, pyright.
- [ ] Commit: `fix(lensgraph): fewer unknown-citation retries (TASK-110)`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The unknown-citation retries in the stored M7 pilot runs are classified by cause with counts
- [x] #2 The chosen fix (citable ids the model expects, or clearer rendering or rule text) is implemented in lensgraph without finance concepts, with tests
- [x] #3 A replayed or FunctionModel test shows the most common bad citation pattern no longer triggers a retry, or is rejected with a message that names the valid ids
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
Worker: dispatch ctx_6528ccbabdd6, worktree task-110

round 1 sent: 2 findings (head adcec1d)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-110 review summary

Worker: classified the unknown-citation rejections stored in the M7 pilot blobs. Counts are per blob, so duplicates inflate them:
- annual_fundamentals column suffixes: 62
- fundamental_trend.field_periods (a dict field): 22
- profile.business_summary: 12
- valuation_change.field_periods: 4
- bracket or invented ids: 0

Fix in lensgraph, which stays generic:
- Frame columns are citable as <frame>.<column>, and the frame block header lists them.
- Mapping-typed model fields are citable.
- In lineage, a column cite resolves to kind "frame" with the single-column frame, so the UI is unchanged.
- The CITE_RULE text is extended.
- design/core/ai-nodes.md Citations is updated, and toy-run.json is regenerated (token count only).

Commits: adcec1d fix(lensgraph): fewer unknown-citation retries; a93e142 round 1 fixes.
Checks: pytest 1718 passed, ruff clean, pyright 0 errors.

Rounds: 2. Round 1 had 2 findings, both fixed:
1. The retry hint for a wrong column said "no suffix". It now names the valid columns and fields.
2. Lineage maps str(label) back to the original column label for non-string column labels. This change is defensive: the blob store already turns labels into strings, so its test also passes without it.

Verdict: ready for human review.

Accepted rulings:
- lineage.py and test_lineage.py were edited with coordinator approval.
- The CITE_RULE change changes the AI prompt hashes, so cached verdicts miss once.
- AC #3 is checked at guard-rail level, not by a FunctionModel replay.

Open points: no live-model run confirms the retry drop; the next M7 run will show it. The branch is 9 commits behind main; converge rebases it.

Landed f8f9b4e..f8f9b4e on main
<!-- SECTION:FINAL_SUMMARY:END -->
