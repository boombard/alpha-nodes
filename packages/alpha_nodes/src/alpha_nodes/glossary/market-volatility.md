---
id: market-volatility
name: Market volatility
abbreviations: []
aliases: []
kind: ratio
fields: [MarketStateResult.market_vol_126, MarketStateResult.market_vol_756]
implemented_by: []
related: [crash-conditions, volatility]
status: draft
sources: []
summary: How much the peer-group index has swung recently and over three years.
category: price
---

## Definition

How much the peer-group index has swung recently and over three years.

## How we calculate it

Annualised standard deviation of daily index log returns over the last 126 and 756 returns.

## Why it matters

Recent volatility above the long-run level signals stress.

## Shortcomings and pitfalls

Equal-weight survivor index; short windows are noisy.

## Similar terms

See [crash-conditions](crash-conditions.md), [volatility](volatility.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Annualised volatility of the peer-group index over the last 126 and 756 days. Null when history is short.
