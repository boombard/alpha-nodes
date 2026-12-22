---
id: TASK-289
title: 'Value within quality: conditional value and value-profitability arms'
status: To Do
assignee: []
created_date: '2026-12-19T10:03:47Z'
updated_date: '2026-12-22T02:23:10Z'
labels:
  - research
  - valuation
  - signal-lab
milestone: m-18
dependencies:
  - TASK-286
priority: medium
ordinal: 274000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
From TASK-272 (research/value-signals.md, section 8 task 4, and section 3.3; user 2026-12-19). This is the best-evidenced value follow-up. In Novy-Marx (2013), the value spread among profitable firms is 0.68 %/month against 0.41 % unconditionally. The value plus profitability strategy keeps most of its return after costs in Novy-Marx-Velikov (Table 3: 0.82 gross, 0.77 net). QMJ's quality-at-a-reasonable-price result points the same way.

Add lab arms to the value lab run that test:

- value ranked within names above the profitability median (`roic_pretax_mean`), against unconditional value;
- a value plus profitability rank-sum against each signal alone.

Run them even if unconditional value shows no IC.

Caveats to carry into the pre-registration:

- The evidence uses gross profits-to-assets, not `roic_pretax_mean`. A gross-profitability field is a candidate where data allows.
- The evidence is mainly US. Europe rests on a pooled ex-North America sample (1990-2009).

**Needs planning before a worker starts it.** It depends on the value lab run's panel decisions and shares its config and results note.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Arms pre-registered with the value lab run
- [ ] #2 Conditional value and the rank-sum compared with each signal alone, after costs
- [ ] #3 Measure differences from the literature (gross profitability, US-heavy evidence) stated
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-12-22, from TASK-286 planning: the value lab panel is US_broad on EDGAR (tiered) with GB/DE as an exploratory yfinance appendix, whole window only (EDGAR starts ~FY2009, so no pre/post-2009 split), config runs/lab_value.yaml, lab signals from TASK-292. The fundamentals schema has no gross-profit or COGS line, so a gross profits-to-assets arm needs a new canonical line item first (EDGAR GrossProfit / CostOfRevenue tags, yfinance Gross Profit); until then roic_pretax_mean is the only profitability arm, and the lab needs it as a point-in-time signal too (TASK-292's path).
<!-- SECTION:NOTES:END -->
