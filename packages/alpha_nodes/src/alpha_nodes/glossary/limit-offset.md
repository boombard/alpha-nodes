---
id: limit-offset
name: Limit offset
abbreviations: []
aliases: []
kind: ratio
fields: []
implemented_by: []
related: [marketable-limit, worst-case-cash]
status: draft
sources: []
summary: "How far a limit level sits from the close, in basis points, set from the name's recent daily range."
category: portfolio
---

## Definition

The distance between an order's limit level and the close the trade was sized at, in basis points.

## How we calculate it

The offset is the mean daily range over the last sessions times a multiplier, clipped between a minimum and a maximum (defaults 20 sessions, 0.5, 20 bps and 200 bps). A name with too few usable bars gets the maximum offset and the flag "no range".

## Why it matters

A wider range needs a wider offset to fill, and a narrow one keeps the cost of the limit low.

## Shortcomings and pitfalls

The range looks backwards; a day with an unusual move can still miss the level.

## Similar terms

See marketable limit for how the level is built from the offset.

## Sources

Draft; the rule is in `design/finance/portfolio.md`, Orders.

## Prompt note

Distance of the limit level from the close in basis points, from recent daily range, clipped. Deterministic, never from an AI lens.
