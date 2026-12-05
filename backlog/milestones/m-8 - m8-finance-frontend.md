---
id: m-8
title: "M8 Finance frontend"
---

## Description

Detailed by TASK-93 (2026-12-05): TASK-94 to TASK-107. Design: documentation/design/frontend.md (approved 2026-12-05; planning decisions F19-F23: DuckDB stays, live data only from events logs, log-backed readers, no TS reducer). A served, view-only finance app in `alpha_nodes` (`packages/alpha-nodes-ui` + `alpha_nodes.web`): home listing campaigns, campaign page (brief, funnel, shortfall, sector x country grid, finance table of every drawn company), company pages (header + tabs: Overview, Financials, Price, Verdicts & claims, Review, Data) showing only what the campaign gathered ("not fetched at this stage" otherwise), the run view carried over, glossary page and term links, live progress from an events log via a no-op observer hook in lensgraph. `lensgraph-ui` and `lensgraph.view` are removed last, once the new app reaches run-view parity. Absorbs TASK-23 (live view) and TASK-65 (glossary in the browser), both archived.

**Demo gate:** `uv run alpha-nodes serve`; home lists past campaigns, including one recorded before this milestone, which opens; a campaign started with `alpha-nodes campaign` fills in live; an accepted company shows header with business summary, statements, charts and claims; a company rejected at the price gate shows header and Price, with Financials "not fetched at this stage"; a claim drills to its cited number and a metric label to its glossary entry.
