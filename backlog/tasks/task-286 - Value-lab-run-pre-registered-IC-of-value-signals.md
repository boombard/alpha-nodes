---
id: TASK-286
title: 'Value lab run: pre-registered IC of value signals'
status: To Do
assignee: []
created_date: '2026-12-19T10:03:40Z'
updated_date: '2026-12-21T01:12:07Z'
labels:
  - research
  - valuation
  - signal-lab
milestone: m-18
dependencies:
  - TASK-272
priority: medium
ordinal: 271000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
From TASK-272 (research/value-signals.md, section 8 tasks 2 and 8; user 2026-12-19). Measure the value signals' rank IC before any of them carries weight in `mu`. This is a pre-registered lab run in the shape of research/signal-lab-candidates-run.md:

- **Signals:** `earnings_yield` and `owner_earnings_yield`, plus candidates where data allows: an EBIT/EV yield, book-to-market, and a 5-year averaged earnings yield (Arnott et al. use one; note section 3.1).
- **Setup:** sector-within-region ranking, horizons of 1, 3, 6 and 12 months, pre and post 2009, Holm correction over the family.
- **UK:** report the GB value IC next to the two disagreeing UK factor series (AQR GBR and Northumbria; note section 3.5).

**Needs planning before a worker starts it.** Free fundamentals have point-in-time history only for the US (EDGAR, TASK-180). The yfinance history for Europe is about 4 annual periods and subject to restatement look-ahead. Planning must decide the panel per market, or limit the run to the US and say so. It must also decide which candidate fields need new calcs, and whether the lab's panel loader can take fundamentals at all (design/finance/evaluation.md says the backtest is price-only).

Results set the `earnings_yield` evidence row (measured or still unmeasured). They also gate note tasks 3, 7, 9 and 10 (EV field, value horizon in the blend, Ep conventions, composite arms).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Pre-registration fixed before results: signals, markets, horizons, periods, Holm family
- [ ] #2 IC per value signal per market and horizon, pre and post 2009, with the data limits stated
- [ ] #3 GB value IC reported next to the AQR and Northumbria UK series
- [ ] #4 Verdict per signal: enter mu (measured), lab-only, or drop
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
2026-12-21, from TASK-287 (documentation/research/blend-gate-diagnostics.md, section 5.3 and follow-up D): a correlation-aware (ridge) live blend is parked until this run measures the ROIC and earnings-yield ICs. On the current priors, ridge changes at most 3 of the top 20 per market, and per-market rank correlations of the signals are -0.28 to +0.38. Once this run has measured ICs, rerun the TASK-287 correlation and ridge comparison (script in its section 8) with them, and record whether `weighting: ic` still fits.
<!-- SECTION:NOTES:END -->
