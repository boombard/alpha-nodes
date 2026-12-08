---
id: TASK-146
title: 'Plan: signal-lab inference follow-ups from TASK-144'
status: To Do
assignee: []
created_date: '2026-12-08T23:35:24Z'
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
Coordinator planning task. Turn the 7 proposals in documentation/research/signal-lab-inference.md section 7 (TASK-144) into detailed tasks:
(1) a t-stat from non-overlapping samples as a cross-check;
(2) a longer NW lag plus fixed-b critical values (the Lazarus 1.3 constant must first be confirmed against the paper's text);
(3) n_eff and per-month scaled IC;
(4) a horizon profile built from one-month returns;
(5) reports state the number of tests run and a multiple-testing bar;
(6) a top-excess t in the summary block (related to TASK-143's summary);
(7) a research follow-up and a glossary entry for rank IC and NW.
The user rules on the convention changes (lag rule, fixed-b, horizon basis) during planning. Waits on TASK-144 landing.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
