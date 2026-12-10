---
id: crash-conditions
name: Crash conditions
abbreviations: []
aliases: []
kind: flag
fields: [MarketStateResult.crash_conditions]
implemented_by: []
related: [market-return-24m, market-volatility]
status: draft
sources: []
summary: Whether the market looks like a rebound-prone crash state.
category: price
---

## Definition

Whether the market looks like a rebound-prone crash state.

## How we calculate it

True when the 24-month market return is below zero and recent volatility exceeds the three-year level.

## Why it matters

Momentum is known to suffer sharp reversals after such states.

## Shortcomings and pitfalls

A rule of thumb; not a forecast.

## Similar terms

See [market-return-24m](market-return-24m.md), [market-volatility](market-volatility.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

True when the market fell over two years and recent volatility is above its three-year level. Null when an input is missing.
