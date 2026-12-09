---
id: TASK-127
title: M9.2 Plan the rest of M9 after the library decision
status: Done
assignee: []
created_date: '2026-12-08T03:35:02Z'
updated_date: '2026-12-08T04:53:12Z'
labels:
  - plan
  - sketch
milestone: m-9
dependencies:
  - TASK-126
references:
  - documentation/design/finance/evaluation.md
ordinal: 123000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Detail the rest of M9 (signal lab) once the user has approved the library evaluation (the M9.1 task this depends on). TASK-15 planned M9 up to that decision; this task finishes the plan.

Expected shape (from TASK-15, to be confirmed against the approved recommendation): a `contracts` task if new shared interfaces appear (panel frame schema, forward-return and metric result models); shared foundations (point-in-time price panel loader from the source store, forward returns, peer-rank kernel, metrics: rank IC with overlap-robust t-stats, quantile spreads, decay, turnover with an assumed cost); the lab CLI or notebook; the demo (12-1 momentum IC and quartile spreads for the UK, one European market and the US, before and after 2009, with an assumed cost). The peer-rank kernel and metrics live in `alpha_nodes` proper (reused by M10 and M12); research-only dependencies stay out of the app (own workspace package or optional dependency group, as the evaluation recommends). The open questions in documentation/research/price-behaviour.md section 7 (task 1, backtest calibration) are what the demo should be able to answer; that calibration itself is M10 or later.

Design refs: design/finance/evaluation.md (Evaluation, Calculation layers, Prices and point-in-time), overview.md D9, D20, D24, the evaluation report in documentation/research/.

## How to do this task (coordinator/Opus, not a worker)
1. Re-read the milestone file, the approved evaluation report (its recommendation and proposed task list), the design sections listed, and the code as it now stands.
2. Create this milestone's tasks with `backlog task create` in the format of task-1 to task-9:
   - Description sections: Files, Interfaces (Consumes/Produces with exact signatures), Steps (TDD, with test names and assertions), Out of scope.
   - Single-line ACs, `--dep` edges, the milestone, and labels.
   - The first task is a `contracts` task when the milestone introduces new shared interfaces.
   - Tasks that run concurrently touch disjoint files.
3. Record the library decision in design/finance/evaluation.md (Evaluation) and the decision log in overview.md.
4. Re-point TASK-122 (Plan M10) at this milestone's final task.
5. Get the human's approval of the new tasks before starting any of them.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
From TASK-126's spike (report: documentation/research/library-evaluation-signal-lab.md): plan fixes for three source-store gaps: (1) store calendar starts 2006-12-08 (markets._calendar), so it can't serve earlier history; (2) a ticker with no bars in a batch trips the circuit breaker and aborts ensure; (3) renamed tickers lose their history.

TASK-126's recommendation was approved 2026-12-08: build our own signal lab in alpha_nodes, with statsmodels in dev as the oracle. spikes/m9-signal-lab/ lands with it; plan a final M9 cleanup step that deletes it once the real lab and its oracle and speed tests exist (record the last commit that had it in the report).

2026-12-08 planned: TASK-128 to TASK-136 created (waves: {128 contracts, 129 calendars, 130 kernels} -> {131 signals, 132 panel loader, 133 metrics} -> 134 runner+bench -> 135 CLI+report+runs/m9_lab.yaml -> 136 demo gate + spike deletion). Spike findings: (1) calendar -> TASK-129; (2) no-bars streak -> TASK-132 clips each request to the profile listing_date and falls back per symbol; (3) renamed tickers -> design/finance/providers.md Known data limitations + late-start count in every report. Library decision recorded in finance.md (Evaluation, Signal lab) and overview D28; Calculation layers gets the 2-D cross-section exception. TASK-122 re-pointed at TASK-136. Awaiting user approval of the new tasks; not committed yet.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Planned the rest of M9: TASK-128 (contracts), TASK-129 (calendars from 1990), TASK-130 (cross-section and inference kernels), TASK-131 (signals), TASK-132 (panel loader), TASK-133 (metrics), TASK-134 (runner and speed benchmark), TASK-135 (lab CLI, text report, runs/m9_lab.yaml), TASK-136 (demo gate GB/DE/US, spike deletion). Library decision recorded in design/finance/evaluation.md (Evaluation, Signal lab) and overview.md D28; Calculation layers has the 2-D cross-section exception; renamed tickers added to Known data limitations. TASK-122 re-pointed at TASK-136; plan doc and milestone m-9 updated. User approved the tasks and the open rulings (DE as European market, cost assumptions, NaN-as-absent 2-D kernels, top-excess metric, speed budget as a script) on 2026-12-08.
<!-- SECTION:FINAL_SUMMARY:END -->
