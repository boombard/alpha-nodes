---
id: market-constituents
name: Market constituents
abbreviations: []
aliases: []
kind: count
fields: [MarketStateResult.constituents]
implemented_by: []
related: [peer-set]
status: draft
sources: []
summary: How many stocks the peer-group index was built from on its last date.
category: price
---

## Definition

How many stocks the peer-group index was built from on its last date.

## How we calculate it

Count of group symbols with a price on the index's last date.

## Why it matters

A thin index is a poor market gauge.

## Shortcomings and pitfalls

Survivors only.

## Similar terms

See [peer-set](peer-set.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Number of stocks behind the peer-group index on its last date.
