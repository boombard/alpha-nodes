---
id: market-return-12m
name: Market 12-month return
abbreviations: []
aliases: []
kind: ratio
fields: [MarketStateResult.market_return_12m]
implemented_by: []
related: [market-return-24m]
status: draft
sources: []
summary: The peer-group index's return over the last year.
category: price
---

## Definition

The peer-group index's return over the last year.

## How we calculate it

Index level now over its level 252 bars ago, minus 1.

## Why it matters

Shows the market backdrop the candidate sits in.

## Shortcomings and pitfalls

Equal-weight over survivors only; not a published index.

## Similar terms

See [market-return-24m](market-return-24m.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Return of an equal-weight index of the peer group over about 12 months. Null when history is short.
