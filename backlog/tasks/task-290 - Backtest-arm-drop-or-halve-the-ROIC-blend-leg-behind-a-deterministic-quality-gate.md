---
id: TASK-290
title: >-
  Backtest arm: drop or halve the ROIC blend leg behind a deterministic quality
  gate
status: To Do
assignee: []
created_date: '2026-12-21T01:12:09Z'
labels:
  - finance
  - sketch
  - backtest
dependencies:
  - TASK-271
  - TASK-285
  - TASK-180
ordinal: 275000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Sketch, from TASK-287 (documentation/research/blend-gate-diagnostics.md, follow-up 1 and candidate task A; user 2026-12-21). Needs planning before a worker starts it (no Files or Steps yet).

## Problem

ROIC is counted twice in the live method. The `signal_scores` blend gives `roic_pretax_mean` about 19 to 27 % of its coefficient mass. The `quality_value` gate (needs +2) then acts as a hard profitability cut on top: pass rates by ROIC rank quintile are 0/0/5/17/39 %, and gate passers have a mean ROIC rank of 0.84 against 0.57 for the drawn set. Their momentum and earnings-yield ranks are unchanged. If the gate already selects on ROIC, the blend's ROIC leg may be redundant, and its weight would do more good on another signal.

## Idea

A walk-forward backtest arm (design/finance/backtest, arms) comparing:
- the live blend with the gate;
- the same blend with the ROIC leg dropped, or halved, with the gate.

The AI gate cannot be replayed historically without look-ahead, so in both arms the gate is the deterministic quality screen from TASK-271 (a ROIC and ROE rule plus vetoes). Report the usual arm-vs-base tests (TASK-283).

## Constraints

- Needs point-in-time fundamentals for the screen's inputs. Free history is point-in-time only for the US (EDGAR, TASK-180); planning decides whether the arm is US-only.
- Use the blend as it stands after TASK-285 (earnings-yield evidence unmeasured), and TASK-286's measured ICs if they exist by then.
- The screen is a gate only, never a score or `mu` input (AI-figures rule; TASK-271 out of scope).

## Output

A research note with the arm results, and a recommendation on the ROIC weight. No config change without a user ruling.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
