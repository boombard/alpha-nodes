---
id: m-13
title: "M13 Portfolio construction and backtest"
---

## Description

Sketch (2026-12-08). The goal the universe serves: from an accepted universe to a long-only portfolio, and a backtest of that over time. Covariance estimated from trailing returns (with shrinkage); expected-return tilts from deterministic ranked scores and the ICs measured in M9/M12 (no AI numbers, per the hard rule); a constrained optimiser (mean-variance or Black-Litterman; position caps, long-only); a rebalance loop with turnover and costs, measured against a benchmark.

**First task: library evaluation.** A deeper dive into optimisation and portfolio-backtest libraries (e.g. skfolio, riskfolio-lib, PyPortfolioOpt, bt, and others the survey finds) against writing our own, on the same criteria as M9's evaluation (activity, licence, versions, dependency weight, correctness, fit), ending in a recommendation for the user.

**Demo gate:** a backtested portfolio report (return, volatility, drawdown, turnover, costs vs benchmark) built from monthly as-of universes.

**Scope change (2026-12-12):** the MVP milestone m-16 builds M13.2 (contracts, TASK-203), M13.4 (kernels, TASK-206), the data guard of M13.3 (TASK-207), M13.5 (optimiser, TASK-209) and M13.7 (trade list, TASK-210) as one live formation date. M13 keeps the backtest loop and metrics (M13.6), the backtest CLI/report and the demo (M13.9), and the walk-forward arms from research/expected-returns.md 2.2 and 2.3, all reusing the m-16 contracts. TASK-125 plans M13 after m-16's demo gate.
