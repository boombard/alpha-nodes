---
id: TASK-223
title: 'Research: limit vs market execution for retail-size monthly orders'
status: To Do
assignee: []
created_date: '2026-12-13T03:48:20Z'
updated_date: '2026-12-13T04:04:34Z'
labels:
  - research
milestone: m-17
dependencies:
  - TASK-220
priority: low
ordinal: 216000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Deferred research (TASK-219, user 2026-12-13). The execution layer's v1 order rule is a marketable limit with expiry Day: a buy limit at the last close plus an offset scaled by the mean daily range, a sell limit the same distance below (design/finance/portfolio.md, Orders). It was chosen from general knowledge, not from a review of the evidence. Run it through `/lens-research` (quant-research) and write a note in `documentation/research/`.

## Context
- Orders: about 15 to 30 per month, each roughly GBP 1,000 to 5,000, in large-cap GB, US and EU listings, placed by hand on IG UK share dealing. The orders are placed days after the formation date, from a monthly, slow signal.
- The order types available are market, limit and stop, with expiry Day, Immediate or Cancel, or Good 'til Cancelled. Orders can be placed outside market hours.
- IG publishes no spread or execution-quality figures (research/ig-dealing-costs.md, section 5).

## Questions
1. What does the evidence say about the cost of market orders against limit orders for retail-size orders in liquid large caps, once non-execution and adverse selection are counted?
2. How should a limit level be set relative to recent prices for an order meant to fill the same day? Is a range-scaled offset sensible, and at what size?
3. Does the time of day matter for retail execution cost (the open, the close, auctions, outside hours)? What does that imply for when and how the user should place the batch?
4. Does the answer change for a slow monthly signal, where a missed fill only delays a position, against a fast one?
5. What should M13's backtest assume about fills and execution cost given the rule chosen?

## Deliverable
- A research note, compared against the implemented rule only after the questions are answered (research/README.md, Writing a research task).
- Proposed changes to `ExecutionSpec` defaults or the order rule, as backlog tasks for the user to approve.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
