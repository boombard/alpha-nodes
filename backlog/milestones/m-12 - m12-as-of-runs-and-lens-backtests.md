---
id: m-12
title: "M12 As-of runs and lens backtests"
---

## Description

Sketch (was M9 until 2026-12-08). As-of run mode end to end (`RunConfig.as_of`, store queries filtered by known_at, AI nodes disabled or `backtest_valid=false` per D9, `pit_reliable` and `level_based` warnings or refusal); monthly as-of panel runs over N years on a fixed universe (survivorship-biased, documented; TASK-39 delistings); the panel's stances evaluated as a signal with the M9 lab's metrics (rank IC, stance-bucket returns, hit rate) rather than a second evaluation module; whether the reviewer's vetoes predict anything; TASK-16 aggregation v2 using this data. Purpose shifts from "do the signals work" (M9 answers that) to "does the pipeline reproduce the lab, with no look-ahead, and does the panel rank".

**Demo gate:** 5-year monthly backtest report of the deterministic lenses on a fixed universe, with lens-level and panel-level IC next to the lab's raw-signal IC.
