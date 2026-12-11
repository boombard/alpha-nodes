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
summary: Where the candidate's value stands among its peers on one field, from 0 (lowest value) to 1 (highest value); a position, not a grade.
category: price
---

## Definition

Where the candidate's value stands among its peers on one field, from 0 (lowest value) to 1 (highest value). Peers are a listing country (price fields) or a sector within a region (fundamentals). It is a position, not a grade: 0 is the lowest value, not the worst.

## How we calculate it

Rank of the candidate among its peers plus itself, scaled so the lowest is 0 and the highest 1: $(r-1)/(n-1)$. Fundamentals peers each use their latest annual period known on the day.

## Why it matters

Peer-relative ranks, not absolute levels, are what the signal evidence supports.

## Shortcomings and pitfalls

Percentiles say nothing about how large the gap to peers is, and a high one is not better for fields where less is better (debt to equity, capex to revenue). Null when too few peers have a value.

## Similar terms

See [peer-quartile](peer-quartile.md), [peer-count](peer-count.md), [peer-ranked-field](peer-ranked-field.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Position among peers on the named field: 0 is the lowest value, 1 the highest. A position, not a grade: a high percentile is not automatically good. Peers are a listing country or a sector within a region, on each one's latest annual period known on the day. Null when it could not be ranked; see the note.
