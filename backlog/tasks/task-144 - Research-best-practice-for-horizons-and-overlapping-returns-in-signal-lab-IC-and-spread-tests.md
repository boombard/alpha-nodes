---
id: TASK-144
title: >-
  Research: best practice for horizons and overlapping returns in signal-lab IC
  and spread tests
status: To Do
assignee: []
created_date: '2026-12-08T13:20:40Z'
updated_date: '2026-12-08T13:23:44Z'
labels: []
dependencies:
  - TASK-136
ordinal: 140000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Use /quant-research (or /lens-research, which wraps it for checking a method we already implement) to work out the best way for the signal lab to evaluate a signal across horizons (currently h = 1, 3, 6, 12 monthly formation dates) when the forward returns overlap. Start from the problem, not from our current method; any approach is in scope, including changing what we measure, how we sample dates, or how we test significance.

Questions: (1) How should significance be tested for overlapping multi-period returns with about 25 years of monthly data, and how reliable are the available approaches? (2) How should horizons be compared fairly? (3) What IC, ICIR and t levels does the literature treat as convincing, including multiple-testing hurdles? (4) Which small-sample issues matter here, and how are they handled?

Then compare with the current implementation (kernels/cross_section.py rank_ic, forward_returns; kernels/inference.py nw_lag, newey_west_t; evaluation/metrics.py tstats) and the M9 results in documentation/research/signal-lab-momentum.md. Output: a research note in documentation/research/ with a verdict per question, where our method departs from best practice, and proposed changes (not implemented). Related: TASK-143 (NW t vs spike; spread t next to IC t).
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
