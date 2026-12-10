---
id: peer-set
name: Peer set
abbreviations: []
aliases: []
kind: category
fields: [PeerRankResult.peer_set, RiskProfileResult.peer_set, MarketStateResult.peer_set]
implemented_by: []
related: [peer-fallback, peer-count]
status: draft
sources: []
summary: Which group of stocks the candidate was compared with.
category: price
---

## Definition

Which group of stocks the candidate was compared with.

## How we calculate it

The candidate's listing country when it has enough peers, otherwise the pool of every stock passing the same screen; "none" when no group qualified.

## Why it matters

Comparing like with like keeps a rank from reflecting a market's level.

## Shortcomings and pitfalls

A country code names a market, not a business similarity.

## Similar terms

See [peer-fallback](peer-fallback.md), [peer-count](peer-count.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Which comparison group was used: a listing country code, "pool" (all screened markets) or "none".
