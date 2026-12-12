---
id: signal-score
name: Signal score
abbreviations: []
aliases: []
kind: ratio
fields: []
implemented_by: []
related: [composite-score, rank-ic]
status: draft
sources: []
summary: "A signal's peer percentile rescaled to zero mean and unit variance: (percentile - 0.5) times the square root of 12."
category: portfolio
---

## Definition

One signal's standing of a stock among its peers, centred so that the average stock scores zero.

## How we calculate it

For stock $i$ and signal $k$: $z_{k,i} = (\text{pct}_{k,i} - 0.5)\sqrt{12}$, where the percentile comes from the peer distribution. A stock with no rank scores 0 and is flagged, never filled by a model.

## Why it matters

A common scale lets signals with different units be added with weights.

## Shortcomings and pitfalls

A percentile discards how far apart stocks are; ranks in a small peer group are coarse.

## Similar terms

See the portfolio design, `design/finance/portfolio.md`, for the whole pipeline.

## Sources

Draft, written from model knowledge; not yet researched. Method: documentation/research/expected-returns.md.

## Prompt note

A signal's peer percentile rescaled to zero mean. Zero means neutral or unranked. Not a return forecast.
