---
id: peer-percentile
name: Peer percentile
abbreviations: []
aliases: []
kind: ratio
fields: [PeerRankResult.percentile]
implemented_by: []
related: [peer-quartile, peer-count, peer-ranked-field]
status: draft
sources: []
summary: Where the candidate stands among its peers on one field, from 0 (lowest) to 1 (highest).
category: price
---

## Definition

Where the candidate stands among its peers on one field, from 0 (lowest) to 1 (highest).

## How we calculate it

Rank of the candidate among its peers plus itself, scaled so the lowest is 0 and the highest 1: $(r-1)/(n-1)$.

## Why it matters

Peer-relative ranks, not absolute levels, are what the signal evidence supports.

## Shortcomings and pitfalls

Percentiles say nothing about how large the gap to peers is. Null when too few peers have a value.

## Similar terms

See [peer-quartile](peer-quartile.md), [peer-count](peer-count.md), [peer-ranked-field](peer-ranked-field.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Position among peers on the named field: 0 is the lowest peer, 1 the highest. Null when it could not be ranked; see the note.
