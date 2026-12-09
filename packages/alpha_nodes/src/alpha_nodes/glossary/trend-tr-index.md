---
id: trend-tr-index
name: Trend total-return index
abbreviations: []
aliases: []
kind: ratio
fields: [TrendResult.tr_index]
implemented_by: [alpha_nodes.nodes.price_calcs.Trend]
related: [moving-average, pct-above-ma, total-return-index]
status: draft
sources: []
summary: The latest level of the total-return index, the series the trend metrics are measured on.
category: price
---

## Definition

The last level of the total-return index in the trend window: a unitless index that starts at 1 on the first bar of the price history.

## How we calculate it

The last value of the [total-return index](total-return-index.md) in the window (split-adjusted close with dividends reinvested). Null when history is too short for the trend.

## Why it matters

It is the level the moving average is compared with, on the same basis as the momentum metrics.

## Shortcomings and pitfalls

It is a single day's level, so one noisy day moves it. Its size has no meaning on its own, only relative to its average.

## Similar terms

See [200-bar moving average](moving-average.md), [index vs moving average](pct-above-ma.md), [total-return index](total-return-index.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Latest level of the total-return index in the trend window (dividends reinvested, starts at 1). The level that the moving average is compared with. Null when history is too short.
