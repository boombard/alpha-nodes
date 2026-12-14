---
id: marketable-limit
name: Marketable limit
abbreviations: []
aliases: [limit order level]
kind: ratio
fields: []
implemented_by: []
related: [limit-offset, worst-case-cash]
status: draft
sources: []
summary: "A limit order priced just beyond the last close, so it fills like a market order but cannot fill at a much worse price."
category: portfolio
---

## Definition

A limit order whose level sits a little above the last close for a buy and a little below it for a sell.

## How we calculate it

Buy level = close x (1 + offset) rounded up; sell level = close x (1 - offset) rounded down, to 2 decimals of the broker's display unit (pence for a sterling listing). The expiry is Day: an unfilled order lapses at the end of the day.

## Why it matters

In a normal session it fills like a market order, and it protects against an opening gap or a bad quote.

## Shortcomings and pitfalls

The level comes from the last close, so a fast move can leave the order unfilled. No stop or resting order is used.

## Similar terms

See limit offset for the distance from the close.

## Sources

Draft; the rule is in `design/finance/portfolio.md`, Orders.

## Prompt note

Limit level slightly beyond the last close so the order fills like a market order. Deterministic, never from an AI lens.
