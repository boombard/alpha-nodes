---
id: TASK-157
title: Signal-aware delisting in the synthetic panel
status: To Do
assignee: []
created_date: '2026-12-09T02:18:33Z'
labels:
  - finance
  - sketch
dependencies: []
references:
  - documentation/research/signal-lab-survivorship.md
  - packages/alpha_nodes/src/alpha_nodes/evaluation/synthetic.py
type: feature
ordinal: 153000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Sketch, parked (user, 2026-12-09). From TASK-145, proposed task 3.

**Problem.** `synthetic.py` delists names at random, independently of past return. The synthetic panel therefore cannot show survivorship bias: dropping its delisted names changes nothing in expectation.

**Sketch.** Make the hazard of delisting rise with a name's trailing loss, and give delisted names a negative terminal return. Then add tests showing that a lab run on survivors only moves in the direction the TASK-145 note predicts: the spread is understated by dropped losers, and the top bucket is overstated.

This validates the direction of the bias and any fix for it, such as a terminal-return rule or a sensitivity grid. It does not measure the size of the bias on real data.

**Unpark when** the terminal-return rule or a delisting sensitivity grid is planned; it is their test bed.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
