---
id: TASK-76
title: M7.4 Finance post-panel reviewer and shared review cite rule
status: To Do
assignee: []
created_date: '2026-11-30T09:05:31Z'
updated_date: '2026-11-30T09:05:45Z'
labels:
  - finance
milestone: m-6
dependencies: []
references:
  - documentation/design/core.md
  - documentation/design/finance.md
type: feature
ordinal: 76000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The finance post-panel reviewer: a `DossierReviewer` subclass with a finance prompt, plus a shared cite rule for reviews, and a minimal live check. The reviewer has never run against a real model. In M7 it runs only on candidates that the campaign has already accepted, and its flags can only reject (no refer; user 2026-11-30). Spec: `documentation/design/core.md`, Assessment brief and post-panel review; AI nodes (guard rails). Independent of the campaign tasks.

**Lesson from TASK-72:** most AI retries came from malformed cite ids: bracketed ids, invented sub-ids, and template lines that restated the cite rule ambiguously. AI lenses now share `CITE_RULE` in `AINode._system_prompt`. The reviewer builds its own system prompt, so give it the same treatment: a `REVIEW_CITE_RULE` appended by `DossierReviewer._system_prompt`, worded for the review ids (`verdict.<lens>`, `verdict.<lens>.claim[<i>]` with the literal brackets of the index, `flag.<lens>.<code>`; copy ids exactly as listed in the context; never invent sub-ids). Templates must not restate it. Check that `render_review_context` shows each id exactly as it must be cited.

## Files
- Create:
  - `packages/alpha_nodes/src/alpha_nodes/review.py`: `FinanceReviewer`
  - `packages/alpha_nodes/src/alpha_nodes/prompts/reviewer.md.j2`
  - `runs/debug_review.yaml`: the `runs/debug_ai.yaml` candidates and panel, plus `panel.reviewer: finance_reviewer`, a brief, and `nodes.review.show_stances: false`
- Modify:
  - `packages/lensgraph/src/lensgraph/review.py` (`REVIEW_CITE_RULE`, appended in `_system_prompt`)
  - `packages/alpha_nodes/src/alpha_nodes/registry.py` (register `FinanceReviewer`)
  - `documentation/design/core.md` (Assessment brief: the shared review cite rule)
  - `documentation/design/finance.md` (a short "Post-panel reviewer" subsection under v1 lenses: what the prompt asks for, and the brief used by the M7 campaign)
- Test: `packages/alpha_nodes/tests/test_finance_reviewer.py`; extend `packages/lensgraph/tests/test_review.py` for the cite rule

## Interfaces
Consumes: `DossierReviewer`, `review_citables`, `render_review_context`, `AssessmentBrief`, `DossierReview`, the `ai_lens_helpers` / `FunctionModel` test helpers.

Produces:
```python
# lensgraph/review.py
REVIEW_CITE_RULE: str     # appended to every reviewer system prompt (one-time cache miss for reviews; accepted)
# alpha_nodes/review.py
class FinanceReviewer(DossierReviewer):
    name: ClassVar[str] = "finance_reviewer"
    prompt: ClassVar[Path]   # prompts/reviewer.md.j2
```
Prompt rules:
- Instructions only.
- Neutral, with no investor or source names (AI prompt neutrality).
- Judge fit to the brief's priorities from the cited claims and flags. Raise `brief_conflict` only when a cited claim or flag clearly contradicts a stated priority. Use `evidence_gap` for a priority the dossier can't speak to.
- Never restate or re-score the lenses' stances.
- Keep the core flag codes (`brief_conflict`, `evidence_gap`); add no new ones.

## Steps
- [ ] Write the failing tests:
  - `test_review_cite_rule_in_system_prompt` (lensgraph; toy reviewer)
  - `test_finance_reviewer_registered`
  - `test_finance_reviewer_prompt_is_neutral` (no investor names; uses the brief's priorities)
  - `test_finance_reviewer_ok_with_brief` (FunctionModel answer on a replayed M6-style dossier; fit cites valid ids)
  - `test_finance_reviewer_bracket_id_retried` (first answer cites `[verdict.quality_value]`, second is valid; attempts == 2, rejection recorded)
  - `test_debug_review_config_loads` (RunConfig.from_yaml; reviewer, brief, show_stances false)
- [ ] Run the new tests. Expected: FAIL.
- [ ] Implement.
- [ ] Run `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] **Live check (ask the coordinator first; it relays to the user):** `uv run lensgraph run runs/debug_review.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph` on dev/Haiku, sourcing `/Users/guy/projects/alpha-nodes/.env` in a subshell. Report per ticker: review attempts, rejections and flags, plus the review's cost.
- [ ] Commit: `feat(alpha_nodes): finance post-panel reviewer (TASK-76)`.

Out of scope: acceptance rules that read review flags (the loop, M7.5); a "refer" outcome; macro context inputs; repeated sampling (TASK-17).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 FinanceReviewer is registered with a neutral, instructions-only prompt using the core flag codes
- [ ] #2 DossierReviewer appends a shared REVIEW_CITE_RULE; a bracketed cite id is rejected and retried with the rejection recorded
- [ ] #3 runs/debug_review.yaml runs the debug panel with the finance reviewer, a brief and show_stances false
- [ ] #4 Live check on dev reported per ticker: attempts, rejections, flags, cost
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
Runs alongside TASK-73, which also edits core.md 'Assessment brief and post-panel review' (removes refer): add only your cite-rule bullet there.
<!-- SECTION:NOTES:END -->
