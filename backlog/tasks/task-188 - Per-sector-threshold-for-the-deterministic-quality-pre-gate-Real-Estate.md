---
id: TASK-188
title: Per-sector threshold for the deterministic quality pre-gate (Real Estate)
status: To Do
assignee: []
created_date: '2026-12-11T04:27:17Z'
labels: []
dependencies: []
ordinal: 184000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Live run pilot 1 (campaign-0610b8f7bf94, runs/live_full.yaml, 2026-12-11): the stage metric_gate on capital_returns.roic_pretax_mean < 0.05 rejected 24 of 30 Real Estate members (0 accepted, shortfall). Property companies' pretax ROIC is operating income over fair-valued invested capital, i.e. roughly the rental yield: sector median about 3.6% (SGRO.L 2.8%, LAND.L 3.9%, VNA.DE 0.7%); every other sector's median is 9-18%. MetricGate (packages/lensgraph/src/lensgraph/campaign/policies.py) has one global threshold, and the node-gate path does not pass the candidate's stratum attrs (campaign/loop.py). A rank-based gate would not help: Real Estate@Europe has 30 members, so 29 peers, below MIN_PEERS_DEFAULT.

User ruling: drop the pre-gate from the live run for now; this task adds a per-stratum (sector) threshold or exemption to the metric gate (generic in lensgraph: keyed on a candidate attr, no finance concepts), and re-measures the pre-gate with a Real Estate row before choosing its floor (documentation/design/finance/universe.md, Deterministic quality pre-gate; research/m7-pilots.md).
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
