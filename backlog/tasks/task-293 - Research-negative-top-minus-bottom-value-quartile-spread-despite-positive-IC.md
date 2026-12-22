---
id: TASK-293
title: 'Research: negative top-minus-bottom value quartile spread despite positive IC'
status: To Do
assignee: []
created_date: '2026-12-22T06:04:54Z'
labels:
  - signal-lab
  - valuation
milestone: m-18
dependencies:
  - TASK-286
ordinal: 278000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
From TASK-286 review (user ruling 2026-12-22). In the value lab run (`documentation/research/value-lab-run.md`), the sector-ranked top-minus-bottom quartile spreads of `earnings_yield` and `owner_earnings_yield` on US_broad are negative (-7.9 % at h = 12, t -2.3), while the rank IC is positive for every US cell. The results note blames loss-makers among today's winners, but that is untested. This must be explained before any long-only top-quartile value screen is built.

Questions to answer, from the TASK-286 lab report and panel (no new production code):
- Where in the ranking does the return come from? Look at quartile and decile returns and at the place of negative-yield names (negative earnings rank as most expensive).
- Does excluding loss-makers, or ranking within non-loss-makers, flip the spread?
- How much can survivorship explain? The panel is today's top 1,000 by market cap.
- Do `ebit_ev_yield`, `book_to_market` and `cf_yield` show the same pattern?

Output: a short research note in `documentation/research/`, with a README index entry, and a one-line pointer from `value-lab-run.md`. Needs planning (Files/Steps) before a worker starts it.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
