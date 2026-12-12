---
id: TASK-188
title: Per-sector threshold for the deterministic quality pre-gate (Real Estate)
status: Done
assignee: []
created_date: '2026-12-11T04:27:17Z'
updated_date: '2026-12-11T08:43:39Z'
labels: []
dependencies: []
ordinal: 184000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Live run pilot 1 (campaign-0610b8f7bf94, runs/live_full.yaml, 2026-12-11): the stage metric_gate on capital_returns.roic_pretax_mean < 0.05 rejected 24 of 30 Real Estate members (0 accepted, shortfall). Property companies' pretax ROIC is operating income over fair-valued invested capital, i.e. roughly the rental yield: sector median about 3.6% (SGRO.L 2.8%, LAND.L 3.9%, VNA.DE 0.7%); every other sector's median is 9-18%. MetricGate (packages/lensgraph/src/lensgraph/campaign/policies.py) has one global threshold, and the node-gate path does not pass the candidate's stratum attrs (campaign/loop.py). A rank-based gate would not help: Real Estate@Europe has 30 members, so 29 peers, below MIN_PEERS_DEFAULT.

User ruling: drop the pre-gate from the live run for now; this task adds a per-stratum (sector) threshold or exemption to the metric gate (generic in lensgraph: keyed on a candidate attr, no finance concepts), and re-measures the pre-gate with a Real Estate row before choosing its floor (documentation/design/finance/universe.md, Deterministic quality pre-gate; research/m7-pilots.md).

**User ruling (planning, 2026-12-11): mechanism and measurement only.** `runs/live_full.yaml` keeps no pre-gate, and `runs/m7_universe.yaml` is unchanged. The user picks the Real Estate floor from the measurement and decides later whether to restore the gate.

## Decisions taken in planning (coordinator)

- **Generic override keyed on any candidate attr.** `MetricGate` gains `by_attr` (a candidate attr name, e.g. `sector`) and `overrides` (attr value to thresholds). An override replaces both default thresholds for candidates whose attr value matches (compared as `str`). An override with both thresholds None exempts: the value passes. A candidate without the attr, or with a value not in `overrides`, uses the defaults. `overrides` without `by_attr` is a `ParamsError`.
- **The candidate reaches the gate.** `NodePolicy.decide_nodes(values, candidate)` takes the `CandidateRef`. `MetricGate` is the only subclass; update its call in `_node_stage`.
- **Reasons name the override:** `capital_returns.roic_pretax_mean 0.012 < 0.01 (sector=Real Estate)`, and `... exempt (sector=Real Estate)` for a pass by exemption. Default-threshold reasons are unchanged, so existing decisions read the same.
- **Identity stability.** A config without the new params must keep its campaign id and policy hash. Pin this in a test, the way existing configs are pinned (find how the campaign id is derived first). If it can't be kept, `ask`.
- **Measurement (offline first, no LLM spend without asking).** Build a Real Estate row for the pre-gate table in research/m7-pilots.md (Pre-gate offline measurement): the `roic_pretax_mean` of every Real Estate member of live_full's snapshot (pilot 1's stage[1] decisions hold the value in their reason for the 24 rejected; compute the other 6 from stored node results or an offline calc-only run), next to the `quality_value` stance of every Real Estate name that has one (pilot 1 survivors, pilot 2, which ran without the pre-gate). For candidate floors (for example exempt, 0.01, 0.02, 0.03), give drops / caught / false drops in the table's columns. If fewer than 5 Real Estate names have a stored `quality_value` verdict, `ask` the coordinator before a live run (it would cost about $0.003 per name on `dev`).
- **The floor is the user's call.** When the table is done, `ask` the coordinator with it and a recommendation. Don't write a floor into any config.

## Files

- Modify: `packages/lensgraph/src/lensgraph/campaign/policies.py` (`NodePolicy.decide_nodes` signature; `MetricGate` `by_attr`, `overrides`, a `MetricThresholds` pydantic model, validation, reasons)
- Modify: `packages/lensgraph/src/lensgraph/campaign/loop.py` (`_node_stage` passes the candidate)
- Test: `packages/lensgraph/tests/test_campaign_policies.py`, `packages/lensgraph/tests/test_campaign_loop.py` (one loop test: an override reaches the gate through candidate attrs); `packages/alpha_nodes/tests/test_risk_gate.py` only if the signature change breaks it
- Modify docs: `documentation/design/core/campaigns.md` (metric_gate params), `documentation/design/finance/universe.md` (Deterministic quality pre-gate: the override exists, Real Estate is measured, the floor is pending a user ruling; one yaml example in a comment or the text, not in a shipped config), `documentation/research/m7-pilots.md` (Real Estate row and method)

Not in Files: runs/*.yaml (user ruling), lensgraph/review.py, any finance lens.

## Interfaces

```python
# lensgraph/campaign/policies.py
class MetricThresholds(BaseModel):
    """Thresholds for one attr value; both None exempts (the value passes)."""
    model_config = ConfigDict(extra="forbid")
    reject_below: float | None = None
    reject_at_or_above: float | None = None

class NodePolicy(BaseModel):
    def decide_nodes(self, values: Mapping[str, Any], candidate: CandidateRef) -> Decision: ...

class MetricGate(NodePolicy):
    ...  # existing fields unchanged
    by_attr: str | None = None                       # candidate attr that selects an override
    overrides: dict[str, MetricThresholds] = {}      # attr value (as str) -> thresholds
```

Config shape (for docs and tests only):
```yaml
gate: {name: metric_gate, params: {node: capital_returns, field: roic_pretax_mean, reject_below: 0.05,
       by_attr: sector, overrides: {"Real Estate": {reject_below: 0.02}}}}
```

## Steps

1. Read design/core/campaigns.md (Campaigns, node stages), universe.md (Deterministic quality pre-gate), research/m7-pilots.md (Pre-gate offline measurement), `MetricGate`, `_node_stage`, and how the campaign id and policies are hashed.
2. Tests first (policies): an override applies to the matching attr value only; an exemption passes and its reason says so; a missing attr and an unlisted value use the defaults; `overrides` without `by_attr` is rejected at setup; a None value still passes; the default reasons are unchanged; the identity of a config without the new params is stable. Loop: a node stage with an override rejects or passes by the candidate's stratum attr.
3. Implement.
4. Measurement (offline; one DuckDB reader at a time, so `ask` for a store turn if another run may be using the shared store). Write the research section, then `ask` the coordinator with the table and your recommended floor or exemption.
5. Docs.
6. Full run (`uv run pytest -m ""`), ruff, pyright.

## Out of scope

Rank-based gates; per-stratum thresholds for other policies (`lens_gate`, acceptance); restoring the pre-gate in shipped configs; finance-specific code in lensgraph.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 MetricGate accepts by_attr and overrides (per attr value thresholds; both None exempts); NodePolicy.decide_nodes receives the candidate (tests)
- [x] #2 Override and exemption reasons name the attr value; default reasons and the identity of configs without the new params are unchanged (tests)
- [x] #3 Real Estate row of the pre-gate measurement recorded in research/m7-pilots.md, with drops / caught / false drops per candidate floor
- [x] #4 Floor recommendation sent to the coordinator; no shipped config changed
- [x] #5 design/core/campaigns.md and design/finance/universe.md describe the override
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
Worker: dispatch ctx_89fbb9f44610, worktree task-188

round 2 sent: 1 findings (user ruled RE floor 0.03; docs only)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-188 summary

Worker: metric_gate gains generic per-attribute overrides (`by_attr`, `overrides`: a per-value threshold, or `{}` to exempt). decide_nodes takes the candidate, so the node-gate path sees stratum attrs. Reasons name the override ('sector=Real Estate', 'exempt'). The stage config keeps the raw params, so campaign ids are unchanged. MetricThresholds is exported from lensgraph.campaign. Docs: campaigns.md, universe.md. Real Estate measurement in research/m7-pilots.md: 30 names, floors exempt and 0.01 to 0.05, with drops / caught / false / unknown.

User ruling (2026-12-11): the Real Estate floor is 0.03, recorded in universe.md and m7-pilots.md. No runs/*.yaml changed; whether to restore the pre-gate in a live run is a later decision.

Checks: pytest -m '' 2626 passed (round 1); ruff and pyright clean; round 2 was docs only.

Rounds: 2 (round 1: reviewer NO FINDINGS; round 2: recorded the floor ruling). Verdict: ready.

Open points / rulings:
- Overrides without by_attr raise ParamsError in check(), not a pydantic ValidationError.
- A pass under an override also names it in the reason.
- campaign/__init__.py (export of MetricThresholds) is outside the Files list; the reviewer judged it a justified minimal touch.
- The evidence is thin: 8 of 30 names have verdicts on the live snapshot, 18 when pilots 3 and 4 (older prompts) are included; no live LLM run was made.
- The 0.03 floor is in no shipped config yet.

Landed ae8818f..ae8818f on main
<!-- SECTION:FINAL_SUMMARY:END -->
