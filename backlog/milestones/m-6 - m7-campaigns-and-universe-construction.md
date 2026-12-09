---
id: m-6
title: "M7 Campaigns and universe construction"
---

## Description

Sketch. Generic campaign loop (population snapshot, strata, quotas, staged gates, adaptive allocation with Beta prior, budget, shortfall report) in lensgraph; yfinance screen population + universe campaign in alpha_nodes.

**Demo gate:** UK+Europe sector-balanced campaign reaches >=50 accepted or reports an honest shortfall within budget.

**Signed off 2026-12-06** by the user, on pilot 7 rather than the full >=50 run: `campaign-d78ff0933b03`, snapshot `3f04a66ecafa` (607 members; 42 secondary lines and 27 duplicates excluded), `runs/m7_universe.yaml` pilot values with stage 2 `quality_value` alone (price_vs_fundamentals removed, user ruling), AI memo deleted first so every verdict was a fresh dev/Haiku call. Stop reason `quotas_met`: 10 accepted of 45 evaluated, $0.05, no node failures. Before it, profiles were renormalised to v8 and the 42 sector-less order-book lines re-fetched (pilot 6, `campaign-eb823bcd822e`, still ran on stale profiles: 9/10 at the $0.10 cap). Projection for the full config: about $0.001 per candidate, so 400 evaluated is about $0.50. Details: documentation/research/m7-pilots.md, Pilot runs, price_vs_fundamentals review and profile refresh 6 and 7. Open M7 follow-ups: investment trusts that Yahoo gives a sector (FEML.L, GCP.L) are scored, not abstained on; the 4 sector-less funds without a fund word; non-sector-less foreign lines (e.g. 0QF.DE Moderna on Xetra) are not checked for a primary listing; threshold messages round (`direction 0.30 < 0.3`).
