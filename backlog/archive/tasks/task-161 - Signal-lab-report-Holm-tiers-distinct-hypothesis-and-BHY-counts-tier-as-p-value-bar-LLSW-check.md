---
id: TASK-161
title: >-
  Signal lab report: Holm tiers, distinct-hypothesis and BHY counts, * tier as
  p-value bar
status: Done
assignee: []
created_date: '2026-12-09T08:31:47Z'
updated_date: '2026-12-09T08:44:24Z'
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
- [x] #1 Report tiers use Holm (** when Holm-adjusted p < 0.05 and p < P_T3), with tests
- [x] #2 Report prints the distinct-hypothesis count beside N and the Holm and BHY (FDR 5 %) discovery counts, with tests
- [x] #3 * tier worded as p < 0.0027 with its t-equivalent at the row's nu
- [x] #4 evaluation.md and signal_lab_guide.py updated in the same change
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
Worker: dispatch ctx_e1e4571a7474, worktree task-161

round 1 sent: 3 findings

round 2: all 3 findings fixed, no new findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: Holm step-down replaces Bonferroni for the ** tier (Holm-adjusted p < 0.05 and p < P_T3); the header shows N, the distinct-hypothesis count D, the Holm and BHY (FDR 5 %, c(D) = sum 1/j) discovery counts, and the * tier as p < 0.0027 with its EWC-t equivalent shown as a range over the report's nu values. tier() takes a Family. evaluation.md, overview.md D29 and signal_lab_guide.py updated. 2 commits.

Rounds: 2. Round 1 had 3 findings: Family.holm_p gave too small a value for a non-member p (it now raises ValueError and has a test); family_size was dead code (deleted); D29 in overview.md was stale (amended, edit outside Files approved). Round 2: all fixed, no findings.

Checks: pytest -m '' 2351 passed, ruff clean, pyright 0 errors (worker-reported).

Verdict: approve.

Open points: Holm runs over N (all tests) while BHY runs over D (distinct p-values); the task didn't say which family BHY uses, and the header says so. The Holm discovery count ignores the P_T3 condition, so it can exceed the number of ** cells; the header calls it "Holm 5 % discoveries".

Landed 7bfd3c7..7bfd3c7 on main
<!-- SECTION:FINAL_SUMMARY:END -->
