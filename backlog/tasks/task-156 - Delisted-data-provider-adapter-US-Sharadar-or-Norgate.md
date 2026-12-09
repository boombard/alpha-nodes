---
id: TASK-156
title: 'Delisted-data provider adapter (US: Sharadar or Norgate)'
status: To Do
assignee: []
created_date: '2026-12-09T02:18:29Z'
labels:
  - finance
  - sketch
dependencies: []
references:
  - documentation/research/signal-lab-survivorship.md
  - documentation/design/finance/providers.md
type: feature
ordinal: 152000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Sketch, parked (user, 2026-12-09: will not pay for data for the foreseeable future). From TASK-145, proposed task 7.

**Idea.** Add a second price provider that serves delisted US names. It sits behind the existing dataset contracts, so yfinance stays swappable and the provider's quirks stay in its adapter (the provider-abstraction rule). It would provide:
- prices for delisted names;
- listing history (first and last trade, delisting reason);
- daily market cap, for a point-in-time top-N universe.

**Candidates (prices as of 2026-12-09, recheck before buying).**
- Sharadar Core US Equities Bundle: USD 499 a year, full history from December 1997. Has a REST API and the `nasdaqdatalink` package.
- Norgate Platinum: USD 630 a year, from 1990. Its updater is Windows-only.

Neither covers GB or DE. Read the licence and data-retention terms first; a secondary source says Sharadar data must be deleted within 30 days of ending a subscription.

**Unpark when** the user approves a data subscription.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
