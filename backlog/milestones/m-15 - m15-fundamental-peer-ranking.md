---
id: m-15
title: "M15 Fundamental peer ranking"
---

## Description

Planned in TASK-179 (2026-12-10) from documentation/research/sector-relative-quality.md (Recommendation for TASK-179). Ranks ten fundamentals ratios of a candidate among its sector peers as descriptive evidence for `quality_value`. It reuses the M10 contracts and helpers unchanged (`PeerDistribution`, `PeerGroup`, `PeerRankResult`, `rank_in_chain`, `percentile_among`, `quartile_of`, `MIN_PEERS_DEFAULT`).

- **Fields ranked:** `op_margin_mean`, `op_margin_min`, `roic_pretax_mean`, `roe_mean`, `capex_to_revenue_mean`, `fcf_conversion`, `revenue_cagr_3y`, `earnings_yield`, `owner_earnings_yield`, `debt_to_equity`. Solvency, dilution, stability and currency fields stay absolute.
- **Peer set:** the canonical sector within the UN region of the listing country (`Industrials@Europe`), then the sector across the whole screen (only when the screen spans more than one UN region), then no rank. Minimum 30 peers with a value. Banks, insurers and investment funds are left out.
- **Point in time:** each peer's latest annual period known at the effective date, computed by the same calc nodes the candidate uses (parity test). A peer whose latest period ended more than 18 months earlier is excluded. Valuation yields use each peer's price on the effective date.
- **Role:** evidence the lens cites. The stance rule and flags do not change, and no valuation step comes back.

Design: design/finance/lenses.md, Fundamental peer ranking (M15).

**Demo gate:** on the M7 screen, a `quality_value` dossier citing e.g. "op_margin_mean 0.18, 72nd percentile (Q3) of 41 Industrials@Europe peers". The report gives the fundamentals fetch time for the whole screen, peer counts per sector group, how often a field gets no rank, and the peer period-age spread.
