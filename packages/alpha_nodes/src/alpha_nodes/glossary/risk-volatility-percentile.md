---
id: risk-volatility-percentile
name: Volatility percentile
abbreviations: []
aliases: []
kind: ratio
fields: [RiskProfileResult.volatility_pct]
implemented_by: []
related: [risk-drawdown-percentile, risk-level, volatility]
status: draft
sources: []
summary: How volatile the candidate has been against its peers, 1 being the most volatile.
category: price
---

## Definition

How volatile the candidate has been against its peers, 1 being the most volatile.

## How we calculate it

The peer percentile of one-year realised volatility.

## Why it matters

Volatility is a risk input, not a return signal.

## Shortcomings and pitfalls

Past volatility changes; it says nothing about direction.

## Similar terms

See [risk-drawdown-percentile](risk-drawdown-percentile.md), [risk-level](risk-level.md), [volatility](volatility.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Peer percentile of volatility: higher means more volatile than peers. Null when not ranked.
