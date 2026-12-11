---
id: TASK-191
title: Peer distribution memos must change when source facts are renormalised
status: To Do
assignee: []
created_date: '2026-12-11T04:27:19Z'
labels: []
dependencies: []
ordinal: 187000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Live run (2026-12-11): fundamental_peer_distribution was computed at 03:22; the fundamentals were renormalised (TASK-187, normaliser v2, revenue fallback) at 03:57; the campaign at 04:05 hit the same-day memo and ranked against the pre-fix facts, so op_margin_mean/min, capex_to_revenue_mean and revenue_cagr_3y had no rank for every candidate ("Industrials@Europe has 9 peers"). The memo salt (nodes/fundamental_peers.py memo_salt) holds the date, offline flag, screen and params only. A forced --invalidate fundamental_peer_distribution fixed it (116 peers).

Task: make shared distribution memos (fundamental_peer_distribution, and check peer_distribution) change when the underlying source facts change, e.g. salt on the dataset normaliser versions or the store's latest renormalisation seq for the datasets read; keep lensgraph generic (the core may expose a store fingerprint; the finance node chooses the datasets). Document in design/core/nodes.md, Memoization.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
