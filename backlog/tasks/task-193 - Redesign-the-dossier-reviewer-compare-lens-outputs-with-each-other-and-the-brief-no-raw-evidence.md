---
id: TASK-193
title: >-
  Redesign the dossier reviewer: compare lens outputs with each other and the
  brief, no raw evidence
status: To Do
assignee: []
created_date: '2026-12-11T04:31:31Z'
labels: []
dependencies: []
ordinal: 189000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
User ruling (2026-12-11, live run feedback): the post-panel reviewer is not fit for purpose. Its job is to compare the lenses' outputs with each other and against the brief's priorities (and later macro signals), not to look for particulars such as dilution in raw data. This reverses the TASK-120 approach (reviewer reads evidence nodes).

Pilot 1 evidence (campaign-0610b8f7bf94, 19 reviews): 145 cites of raw evidence fields (balance_sheet, cash_generation) vs 105 of lens verdicts; it mostly restated quality_value's numbers, dismissed price_behaviour as "not a brief priority", never compared lenses, and its only flags were 20 evidence_gap (nearly all dilution, see the share-count task).

Rulings:
- The reviewer sees each lens's stance, conviction, claims and flags (show_stances true for this reviewer), plus the brief. It still gives no stance or score of its own and can only demote.
- Remove reviewer evidence nodes: drop `review.evidence` / `Panel.reviewer_evidence` use from the finance runs (runs/live_full.yaml, m8_demo.yaml, debug_review.yaml) and the prompt's evidence instructions; decide whether the generic lensgraph evidence mechanism is deleted or left unused (design/core/review.md, Evidence nodes).
- New closed flag `lens_disagreement` (lenses point different ways or contradict each other's claims), recorded in the dossier and shown in the app; it does not reject. Only `brief_conflict` (lens outputs clearly contradict a stated priority) rejects, as now. A priority no lens speaks to stays an `evidence_gap`.
- Rewrite prompts/reviewer.md.j2 accordingly; update design/core/review.md (anchoring note: stances are now shown on purpose, because the job is comparison, not an independent fit re-judgement) and design/finance/lenses.md, Post-panel reviewer. Leave room for a later macro-context input.
- Verify with a small live check on pilot 1's accepted names (dump prompts) before pilot 2 of the live run.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
