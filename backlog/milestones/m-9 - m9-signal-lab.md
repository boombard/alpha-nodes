---
id: m-9
title: "M9 Signal lab"
---

## Description

Sketch (restructured 2026-12-08; plan: TASK-15). A research layer for testing whether a signal, computed with our own kernels, predicts returns: a point-in-time price panel per market from the source store, forward returns, per-date ranking within peer groups (market, optionally sector), and metrics (rank IC with Newey-West t-stats, quantile spreads, decay over horizons, period and market splits, turnover with an assumed cost). It reuses `alpha_nodes.kernels` and the source store but bypasses lensgraph: no plans, lenses or dossiers. Lives in its own package or optional dependency group so the app does not carry research dependencies.

**First task: library evaluation.** A deeper dive into factor-research tooling before anything is built: candidates (e.g. alphalens-reloaded, which looks thinly maintained, and whatever else the survey turns up) against writing our own, judged on maintenance and activity, licence, pandas 3 / Python 3.13 support, dependency weight, statistical correctness (overlapping-return t-stats), group-wise ranking, and fit with our numpy-kernel and pydantic/pandera conventions. Ends in a recommendation for the user, with a spike that reproduces a known result (positive pre-2009 momentum spread in US large caps).

**Demo gate:** 12-1 momentum IC and quartile spreads for the UK, one European market and the US (D24), before and after 2009, with an assumed cost, from one CLI command or notebook. The research note documentation/research/price-behaviour.md lists the open questions it should answer.
