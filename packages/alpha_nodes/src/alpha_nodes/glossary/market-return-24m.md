---
id: market-return-24m
name: Market 24-month return
abbreviations: []
aliases: []
kind: ratio
fields: [MarketStateResult.market_return_24m]
implemented_by: []
related: [market-return-12m, crash-conditions]
status: draft
sources: []
summary: The peer-group index's return over two years.
category: price
---

## Definition

The peer-group index's return over two years.

## How we calculate it

Index level now over its level 504 bars ago, minus 1.

## Why it matters

A negative two-year return marks a bear market.

## Shortcomings and pitfalls

Survivor-only index; overstates past returns.

## Similar terms

See [market-return-12m](market-return-12m.md), [crash-conditions](crash-conditions.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Return of the equal-weight peer-group index over about 24 months. Null when history is short.
