---
id: TASK-76
title: M7.4 Finance post-panel reviewer and shared review cite rule
status: Done
assignee: []
created_date: '2026-11-30T09:05:31Z'
updated_date: '2026-11-30T11:12:51Z'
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
The finance post-panel reviewer: a `DossierReviewer` subclass with a finance prompt, plus a shared cite rule for reviews, and a minimal live check. The reviewer has never run against a real model. In M7 it runs only on candidates that the campaign has already accepted, and its flags can only reject (no refer; user 2026-11-30). Spec: `documentation/design/core/review.md`, Assessment brief and post-panel review; AI nodes (guard rails). Independent of the campaign tasks.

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
- [x] #1 FinanceReviewer is registered with a neutral, instructions-only prompt using the core flag codes
- [x] #2 DossierReviewer appends a shared REVIEW_CITE_RULE; a bracketed cite id is rejected and retried with the rejection recorded
- [x] #3 runs/debug_review.yaml runs the debug panel with the finance reviewer, a brief and show_stances false
- [x] #4 Live check on dev reported per ticker: attempts, rejections, flags, cost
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
Worker: dispatch ctx_2275fd7d0050, worktree task-76 (Orca run run_786c981897fd)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
FinanceReviewer (finance_reviewer, prompts/reviewer.md.j2, registered); REVIEW_CITE_RULE appended in DossierReviewer._system_prompt (templates must not restate it; toy reviewer template cleaned); runs/debug_review.yaml (debug_ai candidates/panel + finance_reviewer, M7 brief, show_stances false); core.md Assessment brief cite-rule bullet; finance.md Post-panel reviewer subsection. Live check on dev/Haiku, run 20261130T104403-9aa5d4: AAPL and BP.L 1 attempt each, 0 rejections, evidence_gap (warn) on both, review cost ~$0.0009 each. Review: 1 round (toy template cite-rule restatement, test imports, --env-file in yaml comment), all resolved. Accepted outside Files: packages/lensgraph-ui/fixtures/toy-run.json (input_tokens/prompt_hash/lens_version only), toy reviewer template. Verdict: good to land; 2 commits (de06f19, 0557d5c), squash on landing. Open: evidence_gap fired on both live tickers, so TASK-80's ReviewRule.reject_on_flags should probably be brief_conflict only.

Landed 6d946aa..6d946aa on main (squashed).
<!-- SECTION:FINAL_SUMMARY:END -->
