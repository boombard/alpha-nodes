---
id: pct-above-ma
name: Index vs moving average
abbreviations: []
aliases: []
kind: ratio
fields: [TrendResult.pct_above_ma]
implemented_by: [alpha_nodes.nodes.price_calcs.Trend]
related: [moving-average, ma-slope]
status: draft
sources: []
summary: How far the latest total-return index sits above (positive) or below (negative) its 200-bar moving average.
category: price
---

## Definition

The distance of the total-return index from its moving average, as a fraction of the average.

## How we calculate it

$\text{TR}_{t} / \text{MA}_{t} - 1$ at the last bar, where $\text{TR}$ is the [total-return index](total-return-index.md) and $\text{MA}$ its 200-bar simple average.

## Why it matters

It measures how stretched the holder's cumulative return is relative to its trend. Dividends are included, so a high payer is not read as weaker than its momentum.

## Shortcomings and pitfalls

A large value can mean strength or an overextended move; it does not say which.

## Similar terms

See [200-bar moving average](moving-average.md), [moving-average slope](ma-slope.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Fraction of the moving average that the latest total-return index (dividends reinvested) is above it; negative means below. A stretched value can mean strength or overextension. Null when history is too short.
