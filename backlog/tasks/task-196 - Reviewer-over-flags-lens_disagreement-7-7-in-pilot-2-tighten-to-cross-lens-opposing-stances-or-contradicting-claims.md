---
id: TASK-196
title: >-
  Reviewer over-flags lens_disagreement (7/7 in pilot 2): tighten to cross-lens
  opposing stances or contradicting claims
status: Done
assignee: []
created_date: '2026-12-11T06:45:42Z'
updated_date: '2026-12-11T08:45:52Z'
labels:
  - review
  - prompt
dependencies: []
priority: medium
ordinal: 192000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
In live-run pilot 2 (campaign-e81696e3e52b, 2026-12-11; documentation/research/live-run-pilots.md, Pilot 2), the post-panel reviewer raised `lens_disagreement` on 7 of 7 reviews, so the flag doesn't separate anything. Two kinds of false positive:
- **Within-lens tension:** GLB.L was flagged because momentum_context's own 12-1 and 6-1 ranks differ. The TASK-193 check saw the same thing (a negative incremental ROIC next to a high average ROIC).
- **Conviction gap only:** EMG.L was flagged although all three lenses had stance +1; they differed only in conviction and claim detail.

The design (design/core/review.md and design/finance/lenses.md, Post-panel reviewer) defines the flag as lenses that point in different directions, or a claim of one lens contradicting a claim of another.

Task: tighten the finance reviewer prompt (packages/alpha_nodes/src/alpha_nodes/prompts/reviewer.md.j2) and the core flag definition.
- The flag is only for two different lenses whose stances have opposite signs, or a claim of one lens that directly contradicts a claim of another.
- Tensions inside one lens, and differences in conviction or emphasis between lenses that agree in direction, belong in the summary, not in a flag.
- Keep the prompt neutral: no investor or source names.

## Decisions taken in planning (coordinator)

- Rule wording, used in the prompt and both design docs: `lens_disagreement` = two **different** lenses whose stances have **opposite signs** (one above 0, one below 0), or a claim of one lens that directly contradicts a claim of another lens. A stance of 0 against a non-zero stance is not opposite; mention it in the summary. Not a flag: tension between claims or signals inside one lens, and differences only in conviction, emphasis or detail between lenses that agree in direction. Cite one claim or verdict from each of the two lenses.
- The core definition in design/core/review.md is ambiguous ("the lenses point different ways"), so it gets the same rule in generic words. The core code has no flag text (lensgraph/review.py only lists the codes), so no lensgraph code changes.
- Live check: pilot 2's 7 accepted names. `runs/debug_review.yaml` stays at its 5 names (its config test pins 4-5 candidates). Use a scratch copy with the 7 names that is not committed (e.g. in the worktree's scratch area or `/tmp`). TASK-190 and TASK-192 landed after pilot 2 and changed every AI lens prompt, so the lenses miss their memo and rerun as well: one `momentum_context` sample, `quality_value` and the reviewer per name on `dev`, about $0.05 in all. Report the cost. Ask the coordinator first if a dry estimate says more than $0.15.

## Files

- Modify: `packages/alpha_nodes/src/alpha_nodes/prompts/reviewer.md.j2` (the `lens_disagreement` bullet; the summary bullet may say where within-lens tension and conviction differences go)
- Test: `packages/alpha_nodes/tests/test_finance_reviewer.py`
- Modify docs: `documentation/design/core/review.md` (Closed flag codes), `documentation/design/finance/lenses.md` (Post-panel reviewer: Flags bullet only), `documentation/research/live-run-pilots.md` (a short "TASK-196 check" subsection under Pilot 2)

Not in Files: lensgraph/review.py, runs/*.yaml.

## Steps

1. Read design/core/review.md (Post-panel reviewer), design/finance/lenses.md (Post-panel reviewer), the reviewer template and `test_finance_reviewer.py`. If you can, read pilot 2's stored reviews for GLB.L and EMG.L to see what the flag cited.
2. Tests first: `test_reviewer_prompt_limits_lens_disagreement` renders the system prompt with the live brief. It asserts that the rule names two different lenses and opposite stances or a contradicting claim, and that it states both exclusions (inside one lens; conviction or emphasis only). Pin a few key phrases, not the whole sentence. The existing neutrality test still passes.
3. Edit the template. Keep it short and imperative, like the existing bullets.
4. Docs: the tightened rule in review.md (generic) and lenses.md (finance Flags bullet).
5. Full run (`uv run pytest -m ""`), ruff, pyright.
6. Live check (allowed; worktree `.env` symlink): the scratch config over GAMA.L, GLB.L, TTE.L, EMG.L, FIE.DE, SCT.L, BNR.DE with the pilot's brief and panel, as `debug_review.yaml` does. Record in research/live-run-pilots.md: the lens_disagreement count out of 7, which names, and for each flagged name whether it is a real cross-lens opposition. Also the cost, and that the lenses reran (not memo hits). EMG.L must raise no lens_disagreement. If it still does, `ask` the coordinator with the cited ids before changing the prompt further.

## Out of scope

Making the flag deterministic (computing opposite stances in code); changing which flags reject; `evidence_gap` (TASK-194 fixes the dilution data behind it); momentum_context's own `signals_disagree` flag.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Reviewer prompt limits lens_disagreement to opposite-sign stances or contradicting claims between two different lenses; within-lens tension and conviction-only differences excluded (test)
- [x] #2 Live rerun on pilot 2's 7 accepted names (scratch config, debug_review.yaml unchanged) recorded in research/live-run-pilots.md with count and cost; EMG.L raises no lens_disagreement
- [x] #3 design/core/review.md and design/finance/lenses.md (Post-panel reviewer) state the tightened rule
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
Worker: dispatch ctx_88d471486788, worktree task-196
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-196 summary

Worker: tightened the reviewer prompt's lens_disagreement rule to two different lenses with opposite-sign stances or directly contradicting claims; within-lens splits and same-sign differences are excluded (the bullet says where those go). Docs updated in design/core/review.md (Closed flag codes) and design/finance/lenses.md (Flags). New test test_reviewer_prompt_limits_lens_disagreement pins the wording.

Live check: 7-name rerun flagged lens_disagreement on 2/7 (SCT.L, FIE.DE: quality_value +2 vs momentum_context -1, real oppositions), GLB.L no longer flagged for an internal split. Cost $0.034. Recorded in documentation/research/live-run-pilots.md.

Checks: pytest -m '' 2618 passed; ruff and pyright clean.

Rounds: 1. Verdict: reviewer NO FINDINGS.

Open points:
- 2/7 rests on a single live run (not repeated).
- Test written together with the template edit rather than red-first; the test pins the final text.

Landed 18e7d29..18e7d29 on main
<!-- SECTION:FINAL_SUMMARY:END -->
