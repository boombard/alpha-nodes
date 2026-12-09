---
id: TASK-161
title: >-
  Signal lab report: Holm tiers, distinct-hypothesis and BHY counts, * tier as
  p-value bar
status: In Progress
assignee: []
created_date: '2026-12-09T08:31:47Z'
updated_date: '2026-12-09T08:41:46Z'
labels:
  - signal-lab
milestone: m-9
dependencies:
  - TASK-152
ordinal: 157000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Follow-up to TASK-152 (documentation/research/signal-lab-inference.md section 9.9, proposed tasks 1, 2 and 3; item 5 is parked, the published JBES paper is not accessible). Make the lab report's multiple-testing tiers match the evidence in section 9: Holm instead of Bonferroni, an honest count of distinct hypotheses beside N with a BHY (FDR 5 %) view, and a `*` tier worded as a p-value bar.

## Files

- Modify: `packages/alpha_nodes/src/alpha_nodes/evaluation/report.py`
- Modify: `documentation/design/finance/evaluation.md`
- Modify: `notebooks/signal_lab_guide.py`
- Modify: `packages/alpha_nodes/tests/evaluation/`

## Steps

1. Read section 9 of documentation/research/signal-lab-inference.md (9.1, 9.7, 9.9) and the Multiple testing section of design/finance/evaluation.md.
2. Tests first: Holm tiering on a small family of p-values (step-down order, ties, family of 1), the distinct-hypothesis count (k = 1 profile point not double counted with the h = 1 row; `all` counted, `pre`/`post` not), and the BHY discovery count with c(M) = sum 1/j.
3. In `evaluation/report.py`, replace the Bonferroni `**` test with Holm over the family's p-values (`**` when the Holm-adjusted p < 0.05 and p < P_T3); keep the `*` tier. Report the distinct-hypothesis count next to N, and the Holm and BHY discovery counts.
4. Reword the `*` tier as "p < 0.0027" with its t-equivalent at the row's `nu`, so it is not read as an EWC t of 3.
5. Update design/finance/evaluation.md (Multiple testing: the rule only, no measurements) and notebooks/signal_lab_guide.py in the same change.
6. Full run (`uv run pytest -m ""`), ruff, pyright.

## Out of scope

The LLSW constants check (9.9 item 5, parked). Resampled family-wise bar (9.9 item 4) and the fat-tailed null (9.9 item 6).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Report tiers use Holm (** when Holm-adjusted p < 0.05 and p < P_T3), with tests
- [ ] #2 Report prints the distinct-hypothesis count beside N and the Holm and BHY (FDR 5 %) discovery counts, with tests
- [ ] #3 * tier worded as p < 0.0027 with its t-equivalent at the row's nu
- [ ] #4 evaluation.md and signal_lab_guide.py updated in the same change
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
Worker: dispatch ctx_e1e4571a7474, worktree task-161

round 1 sent: 3 findings

round 2: all 3 findings fixed, no new findings
<!-- SECTION:NOTES:END -->
