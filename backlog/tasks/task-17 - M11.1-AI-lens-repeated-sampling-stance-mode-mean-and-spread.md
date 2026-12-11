---
id: TASK-17
title: 'M11.1 AI lens repeated sampling: stance mode, mean and spread'
status: Done
assignee: []
created_date: '2026-11-23T09:50:03Z'
updated_date: '2026-12-11T00:55:15Z'
labels:
  - ai-lens
milestone: m-11
dependencies: []
references:
  - documentation/design/core/ai-nodes.md
type: feature
ordinal: 17000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M11.1: repeated sampling for AI lenses (deferred from TASK-8, human decision 2026-11-23; folded into M11 by TASK-122/123 planning, 2026-12-10). Agreement across repeated samples is a better uncertainty signal than an LLM's self-stated confidence (Xiong et al., ICLR 2024); single LLM-judge ratings show run-to-run noise comparable to the signal. TASK-6 already added `LensVerdict.stance_mean`, `stance_spread` and `Provenance.stance_samples`. Generic core work: lensgraph only, no finance concepts. The M11 demo (M11.5) runs `momentum_context` with 5 samples. Design: design/core/ai-nodes.md, design/core/verdicts.md.

## Files

- Modify: `packages/lensgraph/src/lensgraph/ai.py`
- Modify: `packages/lensgraph/tests/test_ai_lens.py`
- Modify: `documentation/design/core/ai-nodes.md` (Repeated sampling section), `documentation/design/core/verdicts.md` if the stance fields' text changes

## Interfaces

Consumes: `AINode` / the AI lens `assess` and `_sample` (lensgraph.ai), `LensAssessment`, `LensVerdict.stance_mean`, `stance_spread`, `Provenance.stance_samples`.

Produces:
- AI lens param `samples: int = Field(default=1, ge=1)`; a node param, so it is in the memo key.
- With `samples = N`: N independent guarded runs (each passes the citation and schema guard rail on its own; one exhausting its retries fails the node as today). If a majority abstain, the verdict is abstained. Otherwise over the ok samples: `stance` = mode (ties broken toward the median), `stance_mean` = mean, `stance_spread` = population std dev, `stance_samples` = every sample's stance in order. Claims, flags and conviction come from the first sample whose stance equals the mode. Tokens, cost and attempts are summed.
- `samples = 1` behaves and costs exactly as today (existing tests unchanged).

## Steps

1. Read ai.py (`assess`, `_sample`, how tokens and attempts are recorded) and verdict.py.
2. Tests first (scripted FunctionModel): `test_samples_mode_mean_spread` ([-2, -2, -1, -2, -1] gives stance -2, mean -1.6, spread about 0.49), `test_samples_tie_toward_median`, `test_majority_abstain`, `test_claims_from_first_mode_sample`, `test_tokens_summed`, `test_samples_in_memo_key`, `test_one_sample_unchanged`.
3. Implement; run samples concurrently if the existing call path allows it, else sequentially (say which).
4. Docs; full run, ruff, pyright.

## Out of scope

Choosing N for any shipped config (M11.5 sets it for the demo); the reviewer (`DossierReviewer`) is not sampled.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 AI lens param samples (default 1, >= 1) is in the memo key; samples=1 unchanged, with tests
- [x] #2 N samples give mode stance (ties toward median), mean, population spread and stance_samples; tokens and attempts summed, with tests
- [x] #3 Majority abstain gives an abstained verdict; claims, flags and conviction from the first mode sample, with tests
- [x] #4 ai-nodes.md documents repeated sampling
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
2026-12-05: frontend milestone inserted as M8 (documentation/design/frontend.md); this milestone is now M9.

Worker: dispatch ctx_8c1057f74707, worktree task-17
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: AI lens repeated sampling. `samples` node param (default 1, ge=1, in memo key); samples run concurrently via asyncio.gather; combine_samples gives stance mode (ties toward the median of ok stances, then the lower stance), mean, population spread, stance_samples (ok samples only), summed tokens and attempts. Majority abstain (strictly more than half) abstains with the first abstain reason; otherwise claims/flags/conviction come from the first mode sample. Rejections concatenated. Only the first sample writes the prompt dump. Docs: ai-nodes.md Repeated sampling section; verdicts.md stance_samples wording.

Rounds: 1. Reviewer: NO FINDINGS (tests, ruff, pyright clean in worktree; worker reported full run 2528 passed).

Verdict: ready for human review.

Open points:
- stance_samples lists ok samples only; the task said "every sample's stance".
- 1 of 2 samples abstaining yields an ok verdict from the other sample (strict majority rule).
- Branch is 1 commit behind main (rebase on land).

Landed 3d0f31e..3d0f31e on main
<!-- SECTION:FINAL_SUMMARY:END -->
