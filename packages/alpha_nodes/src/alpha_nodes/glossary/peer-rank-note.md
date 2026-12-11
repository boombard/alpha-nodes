---
id: peer-rank-note
name: Peer rank note
abbreviations: []
aliases: []
kind: text
fields: [PeerRankResult.note]
implemented_by: []
related: [peer-fallback]
status: draft
sources: []
summary: A short reason a rank is missing, or why a wider peer group was used.
category: price
---

## Definition

A short reason a rank is missing, or why a wider peer group was used.

## How we calculate it

Free text set by the rank node.

## Why it matters

Tells a reader why there is no rank instead of hiding it.

## Shortcomings and pitfalls

Not for scoring.

## Similar terms

See [peer-fallback](peer-fallback.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Why the percentile is missing (for example too few sector peers, or the latest period is too old) or why the fallback applied. Absent when the rank is ordinary.
