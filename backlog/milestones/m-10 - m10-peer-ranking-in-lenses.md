---
id: m-10
title: "M10 Peer ranking in lenses"
---

## Description

Sketch (2026-12-08). Brings peer ranking into the lens path: a stored peer-distribution dataset per market and as-of date (peer set, liquidity floor, minimum peer count, region fallback, survivorship caveat), a calc node reporting percentile, quartile and peer count for a calc field, and its glossary entries. Generic over fields (momentum first; volatility, ROIC and valuation ratios later). Replaces `price_behaviour` with a deterministic ranked momentum lens (the baseline for M11 and the source of optimiser tilts in M13); volatility and drawdown become a risk profile and gate rather than a stance; trend is dropped as a component and kept only as an index-level market-state calc. Choices (peer set, horizon, thresholds) are taken from the M9 lab results. A parity test keeps the lens ranking consistent with the lab.

**Demo gate:** a dossier showing e.g. "momentum: 81st percentile (Q4) of 212 UK peers" with the peer set cited, and the risk profile on the company page.
