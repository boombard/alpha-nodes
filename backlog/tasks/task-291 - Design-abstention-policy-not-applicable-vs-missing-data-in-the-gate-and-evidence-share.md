---
id: TASK-291
title: >-
  Design: abstention policy (not-applicable vs missing data) in the gate and
  evidence share
status: To Do
assignee: []
created_date: '2026-12-22T02:14:24Z'
labels:
  - plan
  - design
milestone: m-18
dependencies: []
ordinal: 276000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Split out of TASK-288 (user, 2026-12-22): only its abstention question, which already affects the live book. TASK-288's style-lens parts are deferred until a growth or income signal has a measured IC. Plan this in detail before any build task.

## Problem

Today an abstaining lens acts as a hard reject. In campaign-63cadca9b6cd (documentation/research/blend-gate-diagnostics.md, sections 3 and 6, follow-up 2):
- 88 of 532 drawn names (17 %) had no earnings-yield rank, and 65 of those are not in the fundamentals distribution at all.
- The draw treats such names as a neutral 0 on the ROIC and earnings-yield legs. `quality_value` then abstains on 62 of them, and the gate's `reject_abstained: true` drops them, so 2 of 88 pass.
- The evidence floor (`min_evidence_share` 0.45) also rejected AMC.L when `momentum_context` abstained.

As a result, the live book is limited to names with fundamentals. The aggregator (design/core/verdicts.md, Aggregation; lensgraph/aggregate.py) treats every abstention the same: weight 0, still counted in `W_max`. That covers both a lens that does not apply (`Lens.not_applicable`, e.g. `quality_value` on banks) and one that lacked data.

## Questions to settle

- **What an abstaining lens does, per kind:** reject, be ignored, or lower the evidence share.
  - Kinds: not applicable (the `not_applicable` hook) and thin or missing data (unmet critical input, low coverage).
  - Should the verdict record which kind it is? It does not today: both are `status="abstained"` with a reason string.
- **Gate:** whether `reject_abstained` should stay true for `quality_value`, given that it removes almost every name without fundamentals. Decide this together with the guard-rail view that a name the blend cannot rank should not reach the book.
- **Evidence floor:** whether a not-applicable lens should leave `W_max`. This is generic core behaviour; lensgraph stays finance-free.
- **Fallout:** whether any change needs the evidence floor or the gate threshold retuned (TASK-287 follow-up 3: loosening the gate makes the floor the binding AND filter).

## Output

- A design update to design/core/verdicts.md (Aggregation, Verdicts and dossiers) and design/finance/universe.md or lenses.md where the gate config is described.
- Build tasks with Files and Steps for the user to approve. No config change without a user ruling.

Hard rules: lensgraph stays generic; lenses never depend on other lenses' verdicts; AI never produces numbers used in scoring.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
