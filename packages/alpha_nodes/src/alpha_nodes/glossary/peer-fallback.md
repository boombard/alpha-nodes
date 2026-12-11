---
id: peer-fallback
name: Peer fallback
abbreviations: []
aliases: []
kind: flag
fields: [PeerRankResult.fallback]
implemented_by: []
related: [peer-set, peer-rank-note]
status: draft
sources: []
summary: Whether a broader group was used because the home group (listing country, or sector within a region) had too few peers.
category: price
---

## Definition

Whether a broader group was used because the home group (listing country, or sector within a region) had too few peers.

## How we calculate it

True when the home group (the listing country, or the sector within its region for fundamentals) had fewer than the minimum peers with a value and the wider group (the pool, or the sector across the screen) was used instead.

## Why it matters

Avoids ranking against a handful of stocks.

## Shortcomings and pitfalls

The wider group mixes markets or regions, so the rank is less like-for-like.

## Similar terms

See [peer-set](peer-set.md), [peer-rank-note](peer-rank-note.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

True when the home group (listing country, or sector within a region) had too few peers and a wider group was used instead.
