---
id: TASK-112
title: Deterministic quality pre-gate before the AI quality lens
status: Done
assignee: []
created_date: '2026-12-05T23:04:01Z'
updated_date: '2026-12-06T07:30:02Z'
labels:
  - finance
dependencies: []
references:
  - documentation/design/finance/universe.md
  - documentation/design/core/campaigns.md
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
2. **If ruled in.** Add a generic campaign policy that gates on a calc node's field, or a deterministic "lens" over the calc outputs (whichever fits the campaign model in design/core/campaigns.md, Campaigns). Add it as a stage before quality_value in `runs/m7_universe.yaml`.

## Files
- Modify: `packages/lensgraph/src/lensgraph/campaign/policies.py` (generic policy, if chosen), `packages/alpha_nodes/src/alpha_nodes/campaigns.py`, `runs/m7_universe.yaml`, `documentation/design/core/campaigns.md`, `documentation/design/finance/universe.md`
- Tests: the campaign policy tests, `packages/alpha_nodes/tests/test_m7_e2e.py`

## Steps
- [ ] Offline measurement and `ask` (Approach 1).
- [ ] If ruled in: failing tests first, implement, update docs.
- [ ] `uv run pytest -q`, ruff, pyright.
- [ ] Commit: `feat: deterministic quality pre-gate (TASK-112)`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The user rules, from offline pilot data, whether a deterministic pre-gate is worth adding and on which metrics
- [x] #2 If ruled in: a campaign stage gate on deterministic quality metrics runs before quality_value and rejects without an LLM call, with tests and the M7 config updated
- [x] #3 design/finance/universe.md records the decision and the measured effect
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_3bcd17d3ba53, worktree task-112

user ruling: pre-gate rule B (roic_pretax_mean < 0.05, None passes), decision to be documented in design/finance/universe.md

round 1 sent: 8 findings, head 408b9bd

round 3 sent (user feedback): 2 findings, stale stage wording, head 1ce62db
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary:
- Offline measurement over the stored pilot 3 and pilot 4 runs. Per the user's ruling, it adds a deterministic pre-gate with rule B: roic_pretax_mean < 0.05 rejects, and a missing value passes.
- Generic core: a campaign Stage takes either `nodes` or `lenses`. A node stage runs only those nodes, with no panel, gated by a NodePolicy. The new MetricGate takes node, field, reject_below and reject_at_or_above; a missing value passes; the node and field are checked at setup, and the field must be numeric. The last stage must be a lens stage. A failed node rejects with run_failed. The calc nodes are memo cache hits in later lens stages, and a test proves it.
- runs/m7_universe.yaml: a new stage before quality_value, with a header comment marking the user ruling. Stage labels shift, so the quality gate is now stage[2].
- design/finance/universe.md "Deterministic quality pre-gate":
  - both pilots' tables and the rule comparison (A-D);
  - why B and not D (a false drop in pilot 3), and that B vs C is not separated by the data;
  - missing-value handling and its outcome;
  - that the measurement was offline;
  - the cost saving and the trade-off (no AI commentary or reviewer for pre-gated names).
- design/core/campaigns.md (Campaigns, loop steps) and frontend.md (stage attribution) are updated.

Rounds: 2. Round 1 had 8 findings: a cache-reuse test, the B vs C rationale, missing-value and offline notes, design/core/campaigns.md Loop steps, the frontend.md attribution rule, a numeric-field check at setup, decide_nodes simplification, and the error message wording. All resolved; round 2 found nothing.

Round 3 (user feedback): stale stage wording. Docs only, commits 6703de7 and 69f41f1. The m7 yaml header said "second stage", which is now stage[2]. design/core/campaigns.md now reads "A lens stage is a cumulative lens set". The cache-reuse claim is now qualified: capital_returns has memoize = False, so it is recomputed (cheaply) in the AI stage. All resolved.

Backlog follow-up done by the coordinator: TASK-98, TASK-99 and TASK-104 specs, tests and ACs were updated for the new stage numbering. Fundamentals are now attributed to stage[1] (capital_returns), the quality lenses are not_run at stage[2], and new pre-gate-reject cases were added. TASK-98 now depends on TASK-112.

Verdict: ready to land. Worker reports pytest 1797 passed, ruff and pyright clean.

Rulings / open points:
- Files beyond the list (accepted): lensgraph campaign __init__/loop/models/registry, test_campaign_loop.py, test_campaign_policies.py and frontend.md. This is a core API addition (node stages, NodePolicy).
- The B-over-C reason in design/finance/universe.md is the coordinator's recommendation, which the user accepted, not a reason the user stated. Nit: the doc says "Claude's recommendation"; "the coordinator's" may read better.
- The frontend.md stage-attribution rule (not_fetched sections) has no implementation yet. Apply node stages when the viewer builds it.
- The pre-gate has not been exercised in a live campaign yet; the next M7 run will be the first.
- Overlaps with TASK-111 (landed) in design/core/ and design/finance/, and with TASK-115 in design/finance/universe.md. It is 11 commits behind main; expect doc-only rebase conflicts at most.

Landed b984e0e..b984e0e on main
<!-- SECTION:FINAL_SUMMARY:END -->
