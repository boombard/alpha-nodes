---
id: risk-peer-count
name: Risk peer count
abbreviations: []
aliases: []
kind: count
fields: [RiskProfileResult.peer_count]
implemented_by: []
related: [risk-peer-set]
status: draft
sources: []
summary: How many peers had a value behind the risk percentiles, the candidate excluded.
category: price
---

## Definition

How many peers had a value behind the risk percentiles, the candidate excluded.

## How we calculate it

The peer count of the volatility rank; the drawdown rank's count only when the volatility rank gave no percentile.

## Why it matters

A small count makes both risk percentiles, and the level built from them, coarse and unreliable.

## Shortcomings and pitfalls

It describes the volatility rank's group, so the drawdown percentile may rest on fewer peers (those with three years of history).

## Similar terms

See [risk-peer-set](risk-peer-set.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Number of peers behind the risk percentiles (the volatility rank's group; the drawdown rank's only when volatility could not be ranked), the candidate excluded. A small number means a coarse level.
