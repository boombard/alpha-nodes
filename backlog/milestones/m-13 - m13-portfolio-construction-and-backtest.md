---
id: m-13
title: "M13 Portfolio construction and backtest"
---

## Description

Sketch (2026-12-08). The goal the universe serves: from an accepted universe to a long-only portfolio, and a backtest of that over time. Covariance estimated from trailing returns (with shrinkage); expected-return tilts from deterministic ranked scores and the ICs measured in M9/M12 (no AI numbers, per the hard rule); a constrained optimiser (mean-variance or Black-Litterman; position caps, long-only); a rebalance loop with turnover and costs, measured against a benchmark.

**First task: library evaluation.** A deeper dive into optimisation and portfolio-backtest libraries (e.g. skfolio, riskfolio-lib, PyPortfolioOpt, bt, and others the survey finds) against writing our own, on the same criteria as M9's evaluation (activity, licence, versions, dependency weight, correctness, fit), ending in a recommendation for the user.

**Demo gate:** a backtested portfolio report (return, volatility, drawdown, turnover, costs vs benchmark) built from monthly as-of universes.
