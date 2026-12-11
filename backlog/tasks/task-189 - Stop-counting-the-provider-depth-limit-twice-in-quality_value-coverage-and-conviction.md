---
id: TASK-189
title: >-
  Stop counting the provider depth limit twice in quality_value (coverage and
  conviction)
status: To Do
assignee: []
created_date: '2026-12-11T04:27:18Z'
labels: []
dependencies: []
ordinal: 185000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Live run pilot 1 (campaign-0610b8f7bf94): the acceptance evidence_share took only two values over 29 candidates, 0.600 and 0.483. price_behaviour always contributes 0.5 (conviction low by design); quality_value coverage is 0.933 for every candidate because yfinance supplies 4 annual periods against desired=8 (lenses/quality_value.py depth), and its conviction (medium 0.75 / low 0.5) decides the rest. The prompt also tells the model to lower conviction for the depth shortfall (DATA_LIMIT_RULE, quality_value.md.j2), so the same known provider limit is counted twice: in coverage and in conviction. Low vs medium came from near-identical data notes.

User ruling: the live run uses min_evidence_share 0.45 (was 0.5). This task removes the double count: a depth shortfall that is a known provider maximum ("the data source supplies at most 4") should not also lower the model's conviction (or desired depth follows the provider, as price_vs_fundamentals does). Document the structural shares in documentation/design/finance/universe.md where the acceptance floor is described.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
