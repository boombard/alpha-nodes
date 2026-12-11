---
id: peer-set
name: Peer set
abbreviations: []
aliases: []
kind: category
fields: [PeerRankResult.peer_set, MarketStateResult.peer_set]
implemented_by: []
related: [peer-fallback, peer-count]
status: draft
sources: []
summary: Which group of stocks the candidate was compared with.
category: price
---

## Definition

Which group of stocks the candidate was compared with: a listing country, or a sector within a region (fundamentals).

## How we calculate it

For price fields, the candidate's listing country when it has enough peers, otherwise the pool of every stock passing the same screen. For fundamentals, its sector within its region (`Industrials@Europe`), otherwise the sector across the whole screen (`Industrials@screen`). "none" when no group qualified.

## Why it matters

Comparing like with like keeps a rank from reflecting a market's level.

## Shortcomings and pitfalls

A country code names a market, not a business similarity; a sector group is as coarse as the sector label.

## Similar terms

See [peer-fallback](peer-fallback.md), [peer-count](peer-count.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Which comparison group was used: a listing country code, "pool" (all screened markets), a sector within a region (Industrials@Europe), a sector across the whole screen (Industrials@screen), or "none".
