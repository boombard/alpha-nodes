---
id: m-16
title: "M16 MVP ranked universe to portfolio weights"
---

## Description

Planned 2026-12-12 (user, coordinator session). A finished end-to-end workflow before backtesting: a ranked lens campaign over Europe (GB, DE, NL, AT: the IG share-dealing venues) and the US (top 500 by market cap) on the cheap `dev` profile, within USD 10, then a portfolio optimisation step that gives weights and a trade list, shown in the finance app.

- **Score, not stances, ranks and weights.** A shared `signal_scores` node turns the peer distributions into a composite score: `mom_12_1` (measured IC), `season_1y` (GB only, measured), `roic_pretax_mean` and `earnings_yield` sector ranks (prior IC = half of momentum's, capped together at 40% of the blend). The lenses only accept or reject. AI output never enters mu.
- **Ranked draw + nested quotas.** The campaign draws best score first within each region x sector cell; quotas are Europe 20 / Americas 20, sectors proportional within each region; about 40 accepted. The optimiser picks up to 20 names (10% cap, 25% sector cap as a backstop).
- **Built as one formation date of M13's backtest.** Method from research/expected-returns.md 2.1 and 9, library-evaluation-portfolio.md 6: score x IC x dispersion, Ledoit-Wolf covariance (weekly, 104 weeks), our own cvxpy mean-variance optimiser with costs; policies swappable (mean-variance, top-N equal). M13 keeps only the backtest loop, metrics and its demo, and reuses these contracts unchanged. Lab work (R1-R8 arms, regression blend, own-volatility scaling, low-risk signals) is deferred and swaps in behind the same interfaces.
- Account value GBP 50,000 (assumption); dealing costs from IG's published numbers (TASK-205).

Tasks: {TASK-201, TASK-203, TASK-204, TASK-205} → {TASK-202 (after 201), TASK-206, TASK-210} → {TASK-207, TASK-208, TASK-209} → TASK-211 → TASK-212 → TASK-213 → TASK-214 (demo gate). Design: design/finance/portfolio.md (created in TASK-203), design/core/campaigns.md.

**Demo gate:** a live ranked campaign (about 40 accepted across region x sector cells, shortfalls named) and a portfolio of up to 20 names with weights, sector and region split, trade list and costs, reviewed in the app; total LLM cost within USD 10.
