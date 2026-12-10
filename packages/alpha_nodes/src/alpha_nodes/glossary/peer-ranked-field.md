---
id: peer-ranked-field
name: Ranked field
abbreviations: []
aliases: []
kind: category
fields: [PeerRankResult.field]
implemented_by: []
related: [peer-percentile]
status: draft
sources: []
summary: Which price field the candidate was ranked on among its peers.
category: price
---

## Definition

Which price field the candidate was ranked on among its peers, for example 12-1 month momentum.

## How we calculate it

The name of the field passed to the peer-rank node; the percentile and quartile are of this field.

## Why it matters

A percentile means nothing without the measure it ranks.

## Shortcomings and pitfalls

A field name, not a description; see the glossary entry of the field itself.

## Similar terms

See [peer-percentile](peer-percentile.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

The field the rank is on, for example mom_12_1.
