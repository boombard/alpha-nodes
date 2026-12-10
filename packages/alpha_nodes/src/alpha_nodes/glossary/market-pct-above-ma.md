---
id: market-pct-above-ma
name: Market vs moving average
abbreviations: []
aliases: []
kind: ratio
fields: [MarketStateResult.market_pct_above_ma]
implemented_by: []
related: [pct-above-ma]
status: draft
sources: []
summary: How far the peer-group index is above its 200-bar average.
category: price
---

## Definition

How far the peer-group index is above its 200-bar average.

## How we calculate it

Index level over its 200-bar simple average, minus 1.

## Why it matters

Shows whether the market is trending up or down.

## Shortcomings and pitfalls

Says nothing of what comes next.

## Similar terms

See [pct-above-ma](pct-above-ma.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Fraction the peer-group index is above its 200-day average; negative means below.
