---
id: TASK-112
title: Deterministic quality pre-gate before the AI quality lens
status: In Progress
assignee: []
created_date: '2026-12-05T23:04:01Z'
updated_date: '2026-12-06T04:07:27Z'
labels:
  - finance
dependencies: []
references:
  - documentation/design/finance.md
  - documentation/design/core.md
priority: low
type: enhancement
ordinal: 108000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The M7 quality floor (TASK-80: a `lens_gate` on quality_value, stance 0 or better) only rejects after quality_value's LLM call has been paid. In pilot 4 it rejected 20 of 60 candidates. At about 0.0016 USD per candidate the waste is small, so this is low priority: it matters for larger or pricier runs.

A cheaper filter would reject on deterministic calc outputs before the AI lens, for example `loss_years` at or above N, or ROIC below a floor. This must stay a policy on calc outputs; AI numbers are never used in scoring.

## Approach
1. **Offline first.** From pilots 3 and 4 (campaign-45dc4bad6ec1, campaign-03f825ecb88c), measure how many quality-gate rejections a deterministic rule would have caught, and how many accepted names it would wrongly drop. `ask` with two or three candidate rules and their numbers. Do nothing more if the user rules it out.
2. **If ruled in.** Add a generic campaign policy that gates on a calc node's field, or a deterministic "lens" over the calc outputs (whichever fits the campaign model in core.md, Campaigns). Add it as a stage before quality_value in `runs/m7_universe.yaml`.

## Files
- Modify: `packages/lensgraph/src/lensgraph/campaign/policies.py` (generic policy, if chosen), `packages/alpha_nodes/src/alpha_nodes/campaigns.py`, `runs/m7_universe.yaml`, `documentation/design/core.md`, `documentation/design/finance.md`
- Tests: the campaign policy tests, `packages/alpha_nodes/tests/test_m7_e2e.py`

## Steps
- [ ] Offline measurement and `ask` (Approach 1).
- [ ] If ruled in: failing tests first, implement, update docs.
- [ ] `uv run pytest -q`, ruff, pyright.
- [ ] Commit: `feat: deterministic quality pre-gate (TASK-112)`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The user rules, from offline pilot data, whether a deterministic pre-gate is worth adding and on which metrics
- [ ] #2 If ruled in: a campaign stage gate on deterministic quality metrics runs before quality_value and rejects without an LLM call, with tests and the M7 config updated
- [ ] #3 finance.md records the decision and the measured effect
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_3bcd17d3ba53, worktree task-112

user ruling: pre-gate rule B (roic_pretax_mean < 0.05, None passes), decision to be documented in finance.md

round 1 sent: 8 findings, head 408b9bd
<!-- SECTION:NOTES:END -->
