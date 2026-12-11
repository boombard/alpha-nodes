---
id: TASK-196
title: >-
  Reviewer over-flags lens_disagreement (7/7 in pilot 2): tighten to cross-lens
  opposing stances or contradicting claims
status: To Do
assignee: []
created_date: '2026-12-11T06:45:42Z'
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

Task: tighten the finance reviewer prompt (packages/alpha_nodes/src/alpha_nodes/prompts/reviewer.md.j2), and the core flag description if it's ambiguous.
- The flag is only for two different lenses whose stances have opposite signs, or a claim of one lens that directly contradicts a claim of another.
- Tensions inside one lens, and differences in conviction or emphasis between lenses that agree in direction, belong in the summary, not in a flag.
- Keep the prompt neutral: no investor or source names.

Tests: the prompt states the exclusions. Live check: rerun runs/debug_review.yaml on pilot 2's 7 accepted names (memo hits for the lenses; reviews only, a few cents) and record the flag count in the research note. EMG.L should raise no lens_disagreement.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Reviewer prompt limits lens_disagreement to opposing stances or contradicting claims between two different lenses; within-lens tension and conviction-only differences excluded (test)
- [ ] #2 Live debug_review rerun on pilot 2's accepted names recorded in research/live-run-pilots.md; EMG.L raises no lens_disagreement
- [ ] #3 design/finance/lenses.md (Post-panel reviewer) states the tightened rule
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
