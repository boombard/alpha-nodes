---
id: m-9
title: "M9 Signal lab"
---

## Description

Detailed 2026-12-08 (plans: TASK-15, TASK-127; tasks TASK-126, TASK-128 to TASK-136). A research layer for testing whether a signal, computed with our own kernels, predicts returns: a point-in-time price panel per market from the source store, forward returns, per-date ranking within peer groups (market, optionally sector), and metrics (rank IC with Newey-West t-stats, quantile spreads, decay over horizons, period and market splits, turnover with an assumed cost). It reuses `alpha_nodes.kernels` and the source store but bypasses lensgraph: no plans, lenses or dossiers. Library decision (user, 2026-12-08, after TASK-126): our own code inside `alpha_nodes` (kernels plus `alpha_nodes.evaluation`, which the lens path never imports), no new runtime dependency, statsmodels in `dev` as a test oracle. Design: design/finance/evaluation.md, Evaluation, Signal lab.

**First task: library evaluation.** A deeper dive into factor-research tooling before anything is built: candidates (e.g. alphalens-reloaded, which looks thinly maintained, and whatever else the survey turns up) against writing our own, judged on maintenance and activity, licence, pandas 3 / Python 3.13 support, dependency weight, statistical correctness (overlapping-return t-stats), group-wise ranking, and fit with our numpy-kernel and pydantic/pandera conventions. Ends in a recommendation for the user, with a spike that reproduces a known result (positive pre-2009 momentum spread in US large caps).

**Demo gate (TASK-136):** 12-1 momentum IC and quartile spreads for the UK, one European market (Germany) and the US (D24), before and after 2009, with an assumed cost, from one CLI command or notebook. The research note documentation/research/price-behaviour.md lists the open questions it should answer.

**Demo follow-ups (from TASK-136's note, planned 2026-12-08):** TASK-139 (store cleanup, DE merged back; done), TASK-143 (NW t vs spike, summary block; done), TASK-144 (research: inference with overlapping returns; done), then TASK-140 (broad US screen), TASK-141 (total-return trend signals), TASK-142 (GB cost study), TASK-145 (research: survivorship).

**Inference follow-up (TASK-146, planned 2026-12-09, after TASK-144):** TASK-147 (EWC and fixed-b Newey-West kernels) → TASK-148 (the lab reports them) → TASK-149 (one-month-return horizon profile) → TASK-150 (multiple-testing tiers, top-excess t in the summary) → TASK-151 (rerun the configs and rewrite the signal-lab notes) → TASK-152 (research follow-up and glossary entries); TASK-153 (the signal lab guide, a marimo notebook kept current with the lab) after TASK-150. Decision: overview D29. M9 closes with TASK-151, which TASK-122 (plan M10) waits on.
