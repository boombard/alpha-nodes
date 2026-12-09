---
id: TASK-145
title: >-
  Research: survivorship bias in the signal lab, delisted-data sources and
  bounds
status: Done
assignee: []
created_date: '2026-12-08T13:42:19Z'
updated_date: '2026-12-09T02:46:17Z'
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
The signal lab's universes are current listings only: `listing_screen` populations, or pinned survivor lists. Yahoo serves no delisted securities, and renamed tickers lose their earlier history (design/finance/providers.md, Known data limitations: Survivorship bias, Renamed or relisted tickers). So the M9 momentum spreads are overstated by an unknown amount, and the post-2009 US zero can't be trusted until the bias is measured. Follow-up 2 in documentation/research/signal-lab-momentum.md section 7 (TASK-136). Split from TASK-140 (user, 2026-12-08); TASK-140 runs a broad US screen of current listings.

Use /quant-research. This is about data and method, not a lens component, so /lens-research's spec extraction doesn't apply. Start from the problem. Any approach is in scope, including changing what the lab measures or how its universe is built.

Context: markets GB (XLON), DE (XETR) and US (XNYS/XNAS), formation from 1995, monthly. Signals of interest: momentum and trend (signal-lab-momentum.md section 1). Volatility is out of scope: it is a risk input, not a return signal (design/finance/evaluation.md, Evaluation; user, 2026-12-08). Use case: a long-only personal account (documentation/research/README.md). Budget: free data preferred. A paid source is in scope if the note states its cost and terms. The provider layer must stay swappable (finance.md, providers).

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
- [x] #1 documentation/research/signal-lab-survivorship.md answers questions 1 to 3 from the evidence before comparing with our code
- [x] #2 Each data source has coverage, cost, terms and Python access, with date and URL
- [x] #3 The note recommends a path for a delisting-aware or point-in-time universe (US first), says what can be bounded now, and proposes tasks
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_59adf610766b, worktree task-145

round 1 sent: 4 findings

round 2 sent: user decision, no paid data; free path first, paid path parked as TASK-155..158

round 2 review sent: 4 findings

round 4 sent: user added full papers to Zotero; verify claims, confirm Shumway fills

round 4 review sent: 9 findings (grid on holding-period return, top-bucket rows, share anchors, note text)

round 5 sent: 6 findings (grid share/drift axes, sign convention, Eisdorfer size half-sentence still open)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
## TASK-145 review summary

**Worker summary.** A research note, `documentation/research/signal-lab-survivorship.md` (docs only). It was reworked for the user's decision of 2026-12-09: no paid data for the foreseeable future.

- **Q1, size and direction.** Our universes combine two opposing effects:
  - Dropped delisted losers understate the momentum spread (Eisdorfer: about 40% of US momentum profit comes from delisting returns).
  - Selection on later success overstates it: top N by today's market cap, and the pinned 99 (Henker and Henker).

  The net sign is indeterminate. The long-only winners leg is overstated. No measured number exists for GB or DE.
- **Free workaround: partly.** None of the four items measures the bias. Only the delisting sensitivity grid and the Ken French and AQR benchmark bound it: moderately for the US, moderately to weakly for GB, weakly for DE. The wording fix says nothing about size, and the snapshot archive fixes only the future.
- **Planned in m-9.** TASK-159 (the survivorship wording) and TASK-160 (the delisting grid).
- **Options, not planned.** The benchmark and the archive.
- **Paid route, parked.** It sits under "Later, if paid data is approved", with the cost table:
  - TASK-155: terminal-return rule.
  - TASK-156: delisted-data provider adapter.
  - TASK-157: signal-aware synthetic panel.
  - TASK-158: point-in-time US universe and rerun.

**Code findings, verified by the reviewer.**
- `SURVIVORSHIP_NOTE` (`evaluation/run.py`) says "understates", while signal-lab-momentum.md says "overstated". Both are one-sided; TASK-159 fixes them.
- `forward_returns` gives an ended series NaN, so a delisted loser drops out silently. TASK-155 fixes this, parked.

**Full papers (round 4 on).** The user added Shumway 1997, Shumway-Warther 1999, Eisdorfer 2008, Henker-Henker-Huynh 2010 and Asness-Moskowitz-Pedersen 2013 to Zotero. All five were read in full and every cited figure was verified against them. Key corrections:
- Eisdorfer's effect is mostly the pre-delisting drift, not the delisting return.
- The -55% Nasdaq fill is a liquidity-adjusted change in shareholder wealth.
- The AQR series does not document how it treats delisted stocks.

The sensitivity grid in section 7 item 4 now replaces the whole holding-period return, with per-bucket shares and positive rows for the top bucket. TASK-160 copies it.

**Rounds.** 6 rounds of fixes:
- Round 1: ordering against TASK-148 to 150, the explicit indeterminate sign, clearer wording on missing terminal returns, and the Shumway fills to be confirmed.
- Round 2: the user's free-data rework, plus the correction that top-excess emphasis does not reduce the bias.
- Round 3: consistency fixes and naming TASK-159 and TASK-160.
- Rounds 4 to 6: checking against the full papers and specifying the grid.
- The last grid gaps were fixed by the coordinator after the user's escalation, commit 69a8719: stale section 5 text, tied mixes, row sets and pairing, the universe as an independent assumption, and deciles applied to quartiles.

**Open points**
- Still secondary: Beaver et al., Ince and Porter, Hanauer and Windmüller, Rouwenhorst, Huynh and Smith, and the fund literature.
- The grid's drift axis and its decile-to-quartile anchors are assumptions; the papers give no single value.
- The coordinator's grid edit (69a8719) was not reviewed by a separate pass.
- Vendor prices and terms were not rechecked; they only matter if paid data is ever approved.
- No data quick check was run.

Landed 521f4e7..521f4e7 on main
<!-- SECTION:FINAL_SUMMARY:END -->
