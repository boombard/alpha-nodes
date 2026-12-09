---
id: TASK-162
title: >-
  Research: which other price signals deserve a lab run (technical indicators,
  mean reversion)? Pre-registered shortlist
status: In Progress
assignee: []
created_date: '2026-12-09T09:10:10Z'
updated_date: '2026-12-09T09:32:09Z'
labels:
  - research
  - signal-lab
milestone: m-9
dependencies: []
type: spike
ordinal: 158000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The M9 lab tests seven price signals (design/finance/evaluation.md, Signal lab; results in documentation/research/signal-lab-momentum.md, -us-broad.md, -trend-total-return.md, -gb-costs.md, and the summary in signal-lab-inference.md, "Counts under the final methodology"). Before M12 decides which components earn weight in the lenses, the user wants to know whether other price-based signals deserve a lab run. That includes the many momentum-style technical indicators (as in TA-Lib) and classic mean-reversion signals. This task decides what to test, and fixes the exact definitions before any lab run, so the next run tests a list chosen in advance rather than picked after seeing results.

Use /quant-research. Rules for research tasks: documentation/research/README.md (answer the evidence first, then compare with ours; use case: the README default, a long-only personal account). Write a new note `documentation/research/signal-lab-candidates.md`. Papers the user supplies are in Zotero ("finance" collection, `~/Zotero/storage/<KEY>/`; read them in place and never copy them into the repo). If a paper you need isn't there, say so in worker_done and ask the coordinator.

Constraints on any candidate: free daily data only (yfinance close, total-return index, volume; no paid feeds, no fundamentals for this task), computable per ticker or per cross-section at monthly formation dates, and scored by cross-sectional rank IC and quartile spreads, as the lab does. Volatility as a return signal is out (user ruling 2026-12-08: volatility is a risk input).

## Open questions
1. Beyond the signals the lab already tests, which price- or volume-based cross-sectional equity signals have credible (tier 1-3) evidence of predicting returns? How has that evidence held up out of sample, after publication, after 2000 and outside the US?
2. Technical-analysis indicators are mostly designed to time a single instrument. What does the evidence say about their value as a cross-sectional ranking? How much of their ranking information is already in plain past returns over some lookback?
3. What does the evidence say about mean reversion in individual stock returns, over which horizons, and is it distinct from what the lab measures with its one-month return?
4. For each signal the evidence supports, how much does it overlap with the existing seven (`mom_12_1`, `mom_6_1`, `rev_1m`, `pct_above_ma_200`, `ma_slope_200_20`, `max_dd_756`, and their `_tr` twins)? What would a lab run add that the current results don't already say?
5. Given the lab's multiple-testing tiers (Holm over N, BHY over D) and its power (150 to 360 monthly dates; IC standard error about 0.01 to 0.02), how many new signals can a run add before the extra tests cost more power than they are likely to find?

## Then (after the evidence)
- A **pre-registered shortlist**: each signal with an exact definition (input series, windows in bars, skip, sign convention so that a high value is the predicted winner), the source it rests on, the expected sign, and the horizons and rankings to test. Also list what was rejected, with one line each on why.
- Compare with the lab as built (design/finance/evaluation.md, Signal lab; `evaluation/signals.py`): what new kernels each signal needs and whether any needs data the panel doesn't carry.
- Propose the lab-run task's config (markets, signals, horizons) in the note. Don't create tasks.

## Files
- Create: `documentation/research/signal-lab-candidates.md`

## Steps
1. Read documentation/research/README.md, the four M9 research notes above and design/finance/evaluation.md (Signal lab).
2. Research the open questions with /quant-research and record sources in the note.
3. Write the shortlist, the rejections and the comparison with the lab.
4. Commit the note. No code changes.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 documentation/research/signal-lab-candidates.md answers open questions 1-5 with sourced evidence
- [ ] #2 A pre-registered shortlist with exact definitions, expected sign, horizons and rankings, plus rejected candidates with reasons
- [ ] #3 Comparison with the lab as built: kernels and data each signal needs; proposed config for the lab-run task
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
Worker: dispatch ctx_302b6840322a, worktree task-162

round 1 sent: 7 findings

round 2 sent: 3 findings (round 1 all resolved); TASK-164 needs amending to match the registration

round 3: 3 findings fixed, delta checked
<!-- SECTION:NOTES:END -->
