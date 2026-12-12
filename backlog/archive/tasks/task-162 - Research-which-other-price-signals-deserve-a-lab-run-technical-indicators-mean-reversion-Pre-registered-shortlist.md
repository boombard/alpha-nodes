---
id: TASK-162
title: >-
  Research: which other price signals deserve a lab run (technical indicators,
  mean reversion)? Pre-registered shortlist
status: Done
assignee: []
created_date: '2026-12-09T09:10:10Z'
updated_date: '2026-12-10T03:36:12Z'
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
- [x] #1 documentation/research/signal-lab-candidates.md answers open questions 1-5 with sourced evidence
- [x] #2 A pre-registered shortlist with exact definitions, expected sign, horizons and rankings, plus rejected candidates with reasons
- [x] #3 Comparison with the lab as built: kernels and data each signal needs; proposed config for the lab-run task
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
Worker: dispatch ctx_302b6840322a, worktree task-162

round 1 sent: 7 findings

round 2 sent: 3 findings (round 1 all resolved); TASK-164 needs amending to match the registration

round 3: 3 findings fixed, delta checked

round 4 sent (user ruling): full-text check of seasonality against Heston-Sadka 2008/2010, Medhat-Schmeling, Novy-Marx-Velikov

round 5 sent: user ruling season_2_5 demoted (P = season_1y x 3 markets, Holm over 3); 6 findings (season_2_5 IC derivation, Q5 range, power bounds, US discount window, placebo, cost evidence in run proposal)

round 5 fixed; delta checked, no stale counts
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-162 review summary

Worker summary: documentation/research/signal-lab-candidates.md answers open questions 1-5 with marked sources: full text, abstract, search summary or memory. It pre-registers 3 signals:
- season_1y (Heston-Sadka lag 12) is the primary family P: 3 tests over GB, DE and US_broad at h = 1, market ranking, read with Holm over 3 (bar t about 2.6-2.65; power about 16% at IC 0.015, 30% at 0.02).
- season_2_5 (demoted by user ruling in round 5) and ltrev_60_13 are registered secondaries.

The proposed runs/lab_candidates.yaml has N = 1,134 and D ≈ 360. Expected ICs are derived from the papers' FM slopes and spreads: season_1y 0.010-0.026, season_2_5 0.005-0.02. A null is registered as a result. NMV cost evidence (91% turnover, net negative in every design) is a registered expectation that no standalone net spread appears; this does not bear on use as lens evidence. TA-Lib indicators are rejected as short-return proxies (rank corr 0.4-0.9 with rev_1m). Deferred candidates:
- Residual momentum: rank corr 0.89/0.90 with mom_12_1 using the equal-weight universe mean as the market series. It joins P if a stored index series per market gives a correlation below 0.8.
- Frog-in-the-pan: deferred, not evaluated.
The 52-week high is rejected on weak replication plus cost failure. Volume signals are rejected on replication evidence; stored bars carry OHLCV, but the lab's PricePanel keeps only tr and close. pytest -m '' 2351 passed; ruff and pyright clean.

Rounds: 5.
- Round 1 (7 findings, all fixed): ltrev demoted from P. Signal definitions made implementable (absent rules, calendar, first valid months, index arithmetic). Residual momentum feasibility checked and deferred with a join condition. Frog-in-the-pan searched and deferred. 52-week-high reason strengthened. Volume wording corrected. Registered power statement and null rate of the "supportive" rule added.
- Round 2 (3 small findings, all fixed): output note name aligned with TASK-164 (signal-lab-candidates-run.md); join-condition statistic named; bar_tolerance_days named.
- Round 3: delta checked.
- Round 4 (user ruling): full-text check against Heston-Sadka 2008/2010, Jacobs-Müller, Medhat-Schmeling, Novy-Marx-Velikov. Definitions unchanged; figures verified against the PDFs by the reviewer.
- Round 5: user demoted season_2_5; 6 review findings fixed (season_2_5 IC derived for the 4-lag average, Q5 ranges, power bounds, window-weighted US discount, placebo for both signals, cost evidence in the run proposal). Delta checked for stale counts.

Verdict: ready for human review; the Heston-Sadka hold is cleared.

Open points:
- TASK-164 contradicts the registration. It uses GB, DE and US pinned 99 rather than US_broad, reruns mom_12_1 and rev_1m as references, and doesn't name the shortlist, P = 6 or Holm over 6. User ruling: amend TASK-164 during converge, after TASK-162 lands. P is now season_1y x 3 (Holm over 3). Also add: tiered vs exploratory labels for the M11 lens; season_1y overlaps mom_12_1's window; report net and turnover without a standalone-strategy verdict.
- Worker judgement: the US post-publication discount takes the 2008 JFE print as the publication date (about 59% of the window post-publication).
- The Heston-Sadka 2008 copy is the 2006 working paper (NYSE/AMEX 1965-2002); the note says so.
- ltrev_60_13 stays a secondary (user kept the demotion).
- Index row in documentation/research/README.md added by the coordinator (fix commit 2f2fb02).
- The throwaway computations (French factors, rank correlations on stored panels) are not committed.

Landed 4167bdf..4167bdf on main
<!-- SECTION:FINAL_SUMMARY:END -->
