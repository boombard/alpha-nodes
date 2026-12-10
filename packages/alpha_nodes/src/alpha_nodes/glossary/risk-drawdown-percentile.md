---
id: risk-drawdown-percentile
name: Drawdown percentile
abbreviations: []
aliases: []
kind: ratio
fields: [RiskProfileResult.drawdown_pct]
implemented_by: []
related: [risk-volatility-percentile, risk-level, max-drawdown]
status: draft
sources: []
summary: How deep the candidate's worst fall was against its peers, 1 being the deepest.
category: price
---

## Definition

How deep the candidate's worst fall was against its peers, 1 being the deepest.

## How we calculate it

One minus the peer percentile of maximum drawdown (drawdowns are negative, so the deepest ranks highest).

## Why it matters

Shows pain that volatility averages away.

## Shortcomings and pitfalls

One episode can dominate.

## Similar terms

See [risk-volatility-percentile](risk-volatility-percentile.md), [risk-level](risk-level.md), [max-drawdown](max-drawdown.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Peer percentile of drawdown depth: higher means a deeper fall than peers. Null when not ranked.
