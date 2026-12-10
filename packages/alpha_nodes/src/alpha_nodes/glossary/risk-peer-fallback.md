---
id: risk-peer-fallback
name: Risk fallback
abbreviations: []
aliases: []
kind: flag
fields: [RiskProfileResult.fallback]
implemented_by: []
related: [risk-peer-set, peer-rank-note]
status: draft
sources: []
summary: Whether the risk percentiles use the broader pool because the home market had too few peers.
category: price
---

## Definition

Whether the risk percentiles use the broader pool because the home market had too few peers.

## How we calculate it

The fallback flag of the volatility rank; the drawdown rank's flag only when the volatility rank gave no percentile.

## Why it matters

Tells the reader the risk level is less like-for-like than a home-market comparison.

## Shortcomings and pitfalls

It reports the volatility rank's group; the drawdown rank may have fallen back separately.

## Similar terms

See [risk-peer-set](risk-peer-set.md), [peer-rank-note](peer-rank-note.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

True when the risk percentiles use the wider pool because the home market had too few peers. Taken from the volatility rank (the drawdown rank only when volatility could not be ranked).
