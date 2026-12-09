---
id: TASK-146
title: 'Plan: signal-lab inference follow-ups from TASK-144'
status: To Do
assignee: []
created_date: '2026-12-08T23:35:24Z'
updated_date: '2026-12-09T00:11:40Z'
labels:
  - plan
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
- EWC alone, or EWC plus NW with fixed-b. Changing the default t is a convention change in finance.md Conventions (Inference).
- Whether item 1 is still worth building once item 2 is in.
- The per-month IC scaling (item 3) and the horizon basis (item 4).
- How the multiple-testing bar is worded (item 5).
- Whether existing reports and research notes are re-read under the new test.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
