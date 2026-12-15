---
id: TASK-255
title: Universe de-dup misses mixed ISIN/name duplicates (APC.DE beside AAPL)
status: To Do
assignee: []
created_date: '2026-12-15T00:04:39Z'
labels:
  - universe
  - bug
dependencies: []
priority: high
ordinal: 228000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Problem

The live campaign `campaign-9b692f76a07c` accepted APC.DE (Apple's Xetra line) beside AAPL in the screen, and put it in
the portfolio at 2.7% under Western Europe. Both universe guards (design/finance/universe.md, rules 4 and 5) missed it:

- **De-dup (rule 5).** `universe._group_key` keys a listing by ISIN when the profile has one, else by normalised name.
  AAPL has an ISIN, APC.DE has none, so they land in different groups and both survive `dedupe_listings`.
- **Secondary lines (rule 4).** `primary_listing` is only filled by the primary-listing lookup, which runs only for
  sector-less profiles. APC.DE has a sector, so its `primary_listing` stays null.

ADRs have the same gap even with ISINs: a US depositary receipt has a different ISIN from the home share.

## Scope found (2026-12-15, 1054 snapshot members)

Seven companies are listed twice: AAPL/APC.DE, ASML/ASML.AS, BBVA/BVA.L, ING/INGA.AS, IHG/IHG.L, REL.L/REN.AS,
SPCX/0SPC.L. In the live campaign ASML and ASML.AS were both accepted (two slots for one company).

## Proposed fix

Group listings that share either an ISIN or a normalised name (union-find over both keys), then apply the home-listing
rule as now. Every merge is already recorded as an exclusion in the snapshot, so a wrong merge (two companies with the
same normalised name) stays visible.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 dedupe_listings groups listings that share an ISIN or a normalised name, including a listing with an ISIN and one without
- [ ] #2 Test: AAPL (ISIN, XNAS, US) and APC.DE (no ISIN, XETR) keep only AAPL; ASML (US ADR) and ASML.AS keep ASML.AS
- [ ] #3 Test: two listings with different ISINs and different names stay apart
- [ ] #4 design/finance/universe.md rule 5 states the union grouping
- [ ] #5 Full suite passes (uv run pytest -m ""); the live campaign is re-run and APC.DE is gone from the screen
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
