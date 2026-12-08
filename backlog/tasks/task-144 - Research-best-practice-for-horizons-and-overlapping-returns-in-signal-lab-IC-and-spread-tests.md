---
id: TASK-144
title: >-
  Research: best practice for horizons and overlapping returns in signal-lab IC
  and spread tests
status: To Do
assignee: []
created_date: '2026-12-08T13:20:40Z'
labels: []
dependencies:
  - TASK-136
ordinal: 140000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Use /quant-research to settle how the signal lab should evaluate a signal across horizons (h = 1, 3, 6, 12 monthly formation dates) when forward returns overlap. Questions: (1) Newey-West with lag max(rule, h-1) vs Hansen-Hodrick, non-overlapping subsamples, or Hodrick (1992) reverse-regression t for overlapping returns: which is standard and which is reliable with about 25 years of monthly data; (2) how to compare horizons fairly (IC term structure, IC on non-overlapping dates, spread per month, cumulative IC by holding month); (3) what IC/ICIR/t thresholds the literature treats as convincing, including multiple-testing hurdles (Harvey-Liu-Zhu); (4) whether small-sample corrections beyond n/(n-1) are expected. Compare against the current implementation (kernels/cross_section.py rank_ic, forward_returns; kernels/inference.py nw_lag, newey_west_t; evaluation/metrics.py tstats) and the M9 results in documentation/research/signal-lab-momentum.md. Output: a research note in documentation/research/ with a verdict per question, where our method departs from best practice, and proposed changes (not implemented). The lens-research skill wraps quant-research for exactly this kind of implemented-method check and may fit better. Related: TASK-143 (NW t vs spike; spread t next to IC t).
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
