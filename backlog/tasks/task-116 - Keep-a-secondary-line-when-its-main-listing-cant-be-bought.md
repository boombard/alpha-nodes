---
id: TASK-116
title: Keep a secondary line when its main listing can't be bought
status: To Do
assignee: []
created_date: '2026-12-06T03:34:22Z'
labels:
  - finance
  - sketch
dependencies:
  - TASK-115
references:
  - documentation/design/finance/universe.md
priority: low
type: feature
ordinal: 112000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Sketch, parked indefinitely (user, 2026-12-06). Plan it only when the user asks.

TASK-115 always excludes secondary lines (`secondary_of <SYMBOL>`). Later, the rule should depend on the campaign's broker: London MSFT -> its main listing is MSFT -> can the broker buy MSFT? If yes, leave the London line out. If no, keep it, because it is the only way to hold the company.

Ideas to weigh when this is planned:
- Ask the broker, not the screen. In a UK campaign `MSFT` is never screened, so whether it is in the screen says nothing about whether it can be bought.
- Two levels of answer:
  - Venue-level, cheap: `broker_allows(broker, <main listing's MIC>)` from the existing venue lists in `brokers.py`. This needs the main listing's exchange, which TASK-115 does not store.
  - Share-level, exact: needs a per-share instrument list (the planned broker overlay). IG doesn't offer some large companies even on venues it covers.
- With no broker set, keep TASK-115's behaviour (exclude).
- Make the decision visible: `secondary_of <SYMBOL>` when excluded, and a member note such as `kept: primary <SYMBOL> not offered by <broker>` when kept.
- Depends on TASK-115, and in practice on the broker overlay.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
