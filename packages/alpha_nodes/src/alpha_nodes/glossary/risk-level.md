---
id: risk-level
name: Risk level
abbreviations: []
aliases: []
kind: category
fields: [RiskProfileResult.level]
implemented_by: []
related: [risk-volatility-percentile, risk-drawdown-percentile]
status: draft
sources: []
summary: A low, mid or high label for the candidate's risk against peers.
category: price
---

## Definition

A low, mid or high label for the candidate's risk against peers.

## How we calculate it

Tercile of the larger of the volatility and drawdown percentiles: below 1/3 low, up to 2/3 mid, else high.

## Why it matters

One label for a risk gate or a sizing rule.

## Shortcomings and pitfalls

Takes the worse of two measures, so it leans cautious.

## Similar terms

See [risk-volatility-percentile](risk-volatility-percentile.md), [risk-drawdown-percentile](risk-drawdown-percentile.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Risk against peers: low, mid or high, from the worse of volatility and drawdown. Null when neither could be ranked.
