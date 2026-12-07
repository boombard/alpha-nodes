---
id: TASK-118
title: 'Per-fiscal-year valuation series: missing P/E and earnings-yield points'
status: To Do
assignee: []
created_date: '2026-12-07T00:18:09Z'
labels:
  - follow-up
milestone: m-8
dependencies: []
ordinal: 114000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Found while browser-checking TASK-104's company page. On the replayed m7 campaign, BP.L's Price tab has "P/E at each fiscal year end" with no value in any of the 4 fiscal years (2022 to 2025), and "Earnings yield at each fiscal year end" with 1 of 4. The page now says "not enough values to draw a line" instead of drawing an empty chart.

Known so far:
- For 2025, P/E is null by design: valuation.py (around line 140) sets it to None when net income is non-positive or below 1% of revenue (BP.L: USD 54m net income on USD 189bn revenue), and records a note.
- For 2022 to 2024, the likely cause is that the price history covers only about 2 years, so there is no close at those fiscal year ends. This is not confirmed.

Investigate:
- Should the price fetch window reach back to the first fiscal year end of the statements, so the per-year valuation series has a price for every period? Weigh the provider cost and the source-store size.
- Should the per-year series carry the "not meaningful" note through to the chart, so the UI can say why a point is missing (e.g. "P/E not meaningful: earnings below 1% of revenue") instead of just counting the points?

Files: packages/alpha_nodes/src/alpha_nodes/valuation.py, nodes/valuation_calcs.py, web/finance/price.py, and the price-history fetch config.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
