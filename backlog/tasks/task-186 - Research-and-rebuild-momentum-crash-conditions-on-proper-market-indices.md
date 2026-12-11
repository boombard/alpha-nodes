---
id: TASK-186
title: Research and rebuild momentum crash conditions on proper market indices
status: To Do
assignee: []
created_date: '2026-12-11T01:17:40Z'
labels:
  - research
milestone: m-12
dependencies: []
references:
  - documentation/design/finance/lenses.md
  - packages/alpha_nodes/src/alpha_nodes/glossary/crash-conditions.md
ordinal: 182000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The `market_state` node's `crash_conditions` flag (24-month market return below zero and 126-day volatility above 756-day volatility) is a rule of thumb from model knowledge. Its glossary entry (`glossary/crash-conditions.md`) is a draft and has not been researched. The market it is measured on is the candidate peer group's equal-weight total-return index. That index is built from today's screen members only, so it has survivorship bias and its levels overstate history. The AI lens `momentum_context` uses the flag to cap its stance and lower conviction. M12 backtests that lens as of past dates, where this bias matters most. The TASK-176 demo never raised the flag, and its leakage probe found the market-state inputs date-informative.

Raised by the user on 2026-12-11 after the TASK-176 review.

Scope: research first, then the implementation the user approves. Free data only (see the project constraints); index sources stay behind the provider abstraction, with any quirks handled in the adapter.

Open questions (the research must answer them; this task proposes no answers):
1. What does the evidence say defines a momentum-crash state: which market variable, which window, binary or continuous? Is the effect found outside the US, in GB and continental Europe?
2. Which market series should the state be measured on? Consider published broad or total-return indices per market, available for free and point-in-time, and compare them with the peer equal-weight index. How do the survivorship bias and the equal weighting of our current index change the state's history?
3. Can free sources give a long enough history (24 months plus 3 years of daily data before the earliest as-of date) for GB, DE, NL, AT and the US?
4. Should the lens see a binary flag at all, or the underlying measures only? How does the choice interact with the leakage finding that market-state numbers hint at the year?
5. Do the other `market_state` fields (12m and 24m return, volatility, distance from the 200-day average) need the same change of index?

Deliverables: a research note in documentation/research/ (via /lens-research crash_conditions); the glossary entry upgraded to verified or rewritten; proposed follow-up implementation tasks for the user to approve. If the lens inputs change, the leakage probe (TASK-175 script) has to be rerun.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
