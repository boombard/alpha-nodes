---
id: peer-quartile
name: Peer quartile
abbreviations: []
aliases: []
kind: category
fields: [PeerRankResult.quartile]
implemented_by: []
related: [peer-percentile]
status: draft
sources: []
summary: The peer percentile cut into four buckets, 4 being the top.
category: price
---

## Definition

The peer percentile cut into four buckets, 4 being the highest values among a listing country's or a sector region's peers.

## How we calculate it

The percentile is cut into four equal buckets, `min(floor(pct * 4), 3) + 1`.

## Why it matters

Coarser than the percentile and less noisy at the edges.

## Shortcomings and pitfalls

A candidate near a quartile edge may flip bucket on small changes.

## Similar terms

See [peer-percentile](peer-percentile.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Quartile of the peer percentile, 1 to 4; 4 is the quarter of peers with the highest values, a position, not a grade. Null when not ranked.
