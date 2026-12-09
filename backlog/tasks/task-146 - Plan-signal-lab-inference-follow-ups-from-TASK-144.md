---
id: TASK-146
title: 'Plan: signal-lab inference follow-ups from TASK-144'
status: Done
assignee: []
created_date: '2026-12-08T23:35:24Z'
updated_date: '2026-12-09T01:34:15Z'
labels:
  - plan
milestone: m-9
dependencies:
  - TASK-144
references:
  - documentation/research/signal-lab-inference.md
ordinal: 142000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Coordinator planning task. Turn the 7 proposals in documentation/research/signal-lab-inference.md section 7 (TASK-144, landed a72ed4b) into detailed tasks. The note was checked against the full texts of LLSW 2018, Hodrick 1992 and Hou-Xue-Zhang 2017.

**Headline from the note:** the lab's NW t over-rejects at h >= 3 (8-13 % against a nominal 5 %, in a null simulation with one data-generating process). The main fault is the 1.96 critical value, not the lag. A longer lag with normal critical values still rejects 9-12 % at h >= 6.

Proposals (section 7 has the files and formulas):
1. A non-overlapping cross-check t (every h-th date).
2. Replace the 1.96 reading of the t with the LLSW test.
   - Primary: an EWC t with nu = floor(0.4 n^(2/3)) Type II cosines, referred to Student t_nu.
   - Secondary: the NW t with S = ceil(1.3 sqrt(n)) (lags = S - 1), compared with a simulated fixed-b critical value (about 2.26 at n = 144 and 2.19 at n = 288).
   - The h - 1 overlap floor stays as a safeguard; LLSW does not derive it.
   - Add a null-rejection test that reproduces the note's check 2.
3. n_eff next to n, and a per-month scaled IC (the scaling is a design choice).
4. A one-month-return horizon profile (needs a design choice).
5. Every report states its cell count and a multiple-testing bar (t about 3.0 to 3.8) and marks rows under the bar as exploratory.
6. A top-excess t next to the IC t and spread t, building on the summary block TASK-143 landed (faf4eac).
7. Research follow-up, which is what is still open:
   - Harvey-Liu-Zhu (2016) in full
   - a tier 1-3 source on block bootstrap with overlapping returns
   - tier 1-3 sources on IC/ICIR levels
   - if the NW variant is kept, a published NW fixed-b table (Kiefer-Vogelsang 2002, 2005) to check the simulated critical values against
   Then a rank-IC and NW glossary entry.

**Before planning item 2:** the LLSW copy read is the July 2018 working paper. Confirm the constants (1.3, 0.4, the rounding in footnote 3) against the published JBES version. The user can add it to Zotero ("finance" collection).

**User rulings needed during planning:**
- EWC alone, or EWC plus NW with fixed-b. Changing the default t is a convention change in design/finance/evaluation.md Conventions (Inference).
- Whether item 1 is still worth building once item 2 is in.
- The per-month IC scaling (item 3) and the horizon basis (item 4).
- How the multiple-testing bar is worded (item 5).
- Whether existing reports and research notes are re-read under the new test.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-12-09 planned. User rulings:
- Test: EWC t_nu as the headline, plus NW with the LLSW bandwidth and fixed-b p (simulated, seeded, cached).
- Item 1 (non-overlapping cross-check): dropped, in both reports and tests.
- Items 3 and 4: a one-month-return IC profile (k = 1..12, cum IC). No IC_h/sqrt(h) scaling and no n_eff column.
- Item 5: two tiers (** Bonferroni over the family and t 3; * t 3; unmarked exploratory), judged on the EWC p. The family is every defined EWC p in the report.
- Re-read: rerun the configs and rewrite the signal-lab notes in place.
- LLSW: the Zotero copy (har_JBES_v8, July 2018) is accepted. TASK-152 rechecks it against the published version if the user adds that.

Tasks:
- TASK-147: kernels; READY now, disjoint from 140-142 and 145.
- TASK-148: switch TStats, tstats and the report; deps 147, 141, 142 because of file overlap.
- TASK-149: one-month profile.
- TASK-150: tiers, plus the top-excess t in the summary.
- TASK-151: rerun and rewrite the notes; deps 150, 140, 141, 142.
- TASK-152: research follow-up and glossary entries; dep 151, because both edit signal-lab-inference.md.

Decision D29 is in overview.md. TASK-122 (plan M10) now also depends on TASK-151. Awaiting user approval of the tasks.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Planned the TASK-144 follow-ups as TASK-147 to 153, in m-9:
- 147: EWC and fixed-b NW kernels
- 148: the lab reports EWC as the headline and NW fixed-b beside it
- 149: one-month-return horizon profile
- 150: multiple-testing tiers, and the top-excess t in the summary
- 151: rerun the configs and rewrite the signal-lab notes in place
- 152: research follow-up and glossary entries
- 153: signal lab guide as a marimo notebook

User rulings (2026-12-09):
- EWC plus NW fixed-b
- no non-overlapping cross-check
- one-month profile instead of scaling
- two tiers
- rewrite notes in place
- LLSW v8 accepted

Decision D29 is in overview.md. TASK-122 now depends on TASK-151. TASK-139 to 145 also moved into m-9 (user).
<!-- SECTION:FINAL_SUMMARY:END -->
