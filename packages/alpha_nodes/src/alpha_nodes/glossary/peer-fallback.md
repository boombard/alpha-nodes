---
id: peer-fallback
name: Peer fallback
abbreviations: []
aliases: []
kind: flag
fields: [PeerRankResult.fallback, RiskProfileResult.fallback]
implemented_by: []
related: [peer-set, peer-rank-note]
status: draft
sources: []
summary: Whether the broader pool was used because the home market had too few peers.
category: price
---

## Definition

Whether the broader pool was used because the home market had too few peers.

## How we calculate it

True when the country group had fewer than the minimum peers with a value and the pool was used instead.

## Why it matters

Avoids ranking against a handful of stocks.

## Shortcomings and pitfalls

The pool mixes markets, so the rank is less like-for-like.

## Similar terms

See [peer-set](peer-set.md), [peer-rank-note](peer-rank-note.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

True when the home market had too few peers and the wider pool was used instead.
