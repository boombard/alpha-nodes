---
id: TASK-145
title: >-
  Research: survivorship bias in the signal lab, delisted-data sources and
  bounds
status: In Progress
assignee: []
created_date: '2026-12-08T13:42:19Z'
updated_date: '2026-12-09T02:12:58Z'
labels:
  - research
  - signal-lab
milestone: m-9
dependencies:
  - TASK-136
type: spike
ordinal: 141000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The signal lab's universes are current listings only: `listing_screen` populations, or pinned survivor lists. Yahoo serves no delisted securities, and renamed tickers lose their earlier history (finance.md, Known data limitations: Survivorship bias, Renamed or relisted tickers). So the M9 momentum spreads are overstated by an unknown amount, and the post-2009 US zero can't be trusted until the bias is measured. Follow-up 2 in documentation/research/signal-lab-momentum.md section 7 (TASK-136). Split from TASK-140 (user, 2026-12-08); TASK-140 runs a broad US screen of current listings.

Use /quant-research. This is about data and method, not a lens component, so /lens-research's spec extraction doesn't apply. Start from the problem. Any approach is in scope, including changing what the lab measures or how its universe is built.

Context: markets GB (XLON), DE (XETR) and US (XNYS/XNAS), formation from 1995, monthly. Signals of interest: momentum and trend (signal-lab-momentum.md section 1). Volatility is out of scope: it is a risk input, not a return signal (finance.md, Evaluation; user, 2026-12-08). Use case: a long-only personal account (documentation/research/README.md). Budget: free data preferred. A paid source is in scope if the note states its cost and terms. The provider layer must stay swappable (finance.md, providers).

Questions:
1. How large is survivorship bias in cross-sectional tests of these signal types on current-listing universes, by market and period, and what drives its size?
2. Which data sources give delisted-security prices (with delisting returns) and point-in-time listing or index membership for the US, GB and DE? What are their coverage, cost, access terms and Python access?
3. Without such data, how can the bias in our results be bounded or estimated, and how reliable is each way?

Then compare with what we have:
- `evaluation/panel.py` (universe, late starts, exclusions)
- `evaluation/synthetic.py` (its delisting model)
- the survivorship note every report carries (`evaluation/run.py`)
- TASK-39 (delisted detection in the store)
- TASK-124 (M12 plan: as-of runs)

**Output:** a research note with:
- a verdict per question
- a recommended path for a delisting-aware or point-in-time universe, starting with the US
- what that path costs
- what can be bounded now without new data
- proposed tasks with the files involved

Proposed, not implemented, and not created in the backlog.

## Files
- Create: `documentation/research/signal-lab-survivorship.md`

## Steps
- [ ] Run /quant-research on the three questions. Answer them from the evidence before reading our code.
- [ ] Check the data sources' current pages for cost and terms. Give each source's date and URL.
- [ ] Compare with our panel loader, synthetic model and TASK-39 and TASK-124.
- [ ] Write the note.
- [ ] Run `uv run pytest`, `uv run ruff check`, `uv run pyright` (docs only; quick run is enough).
- [ ] Commit: `docs(research): survivorship bias in the signal lab, sources and bounds (TASK-145)`.
- [ ] `worker_done` with the verdicts, the recommended path and its cost, and the proposed tasks, one line each.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 documentation/research/signal-lab-survivorship.md answers questions 1 to 3 from the evidence before comparing with our code
- [ ] #2 Each data source has coverage, cost, terms and Python access, with date and URL
- [ ] #3 The note recommends a path for a delisting-aware or point-in-time universe (US first), says what can be bounded now, and proposes tasks
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_59adf610766b, worktree task-145

round 1 sent: 4 findings
<!-- SECTION:NOTES:END -->
