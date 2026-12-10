---
id: risk-peer-set
name: Risk peer set
abbreviations: []
aliases: []
kind: category
fields: [RiskProfileResult.peer_set]
implemented_by: []
related: [risk-peer-fallback, risk-peer-count]
status: draft
sources: []
summary: Which group of stocks the risk percentiles compare the candidate with.
category: price
---

## Definition

Which group of stocks the risk percentiles compare the candidate with.

## How we calculate it

The peer set of the volatility rank (a listing country code or "pool"); the drawdown rank's set only when the volatility rank gave no percentile; "none" when neither qualified.

## Why it matters

Comparing like with like keeps the risk level from reflecting a market's level.

## Shortcomings and pitfalls

It names the volatility rank's group; the drawdown percentile is compared within its own rank's group, which may differ.

## Similar terms

See [risk-peer-fallback](risk-peer-fallback.md), [risk-peer-count](risk-peer-count.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Which group the risk percentiles compare against: a listing country code, "pool" or "none". Taken from the volatility rank (the drawdown rank only when volatility could not be ranked).
