---
id: peer-count
name: Peer count
abbreviations: []
aliases: []
kind: count
fields: [PeerRankResult.peer_count]
implemented_by: []
related: [peer-set]
status: draft
sources: []
summary: How many peers had a value for the field, the candidate excluded.
category: price
---

## Definition

How many peers had a value for the field, the candidate excluded.

## How we calculate it

Count of peers in the peer set (a listing country, or a sector within a region for fundamentals) with a computed value.

## Why it matters

A small count makes a percentile coarse and unreliable.

## Shortcomings and pitfalls

Peers without a value for the field (no full price window, or no recent annual period) are not counted.

## Similar terms

See [peer-set](peer-set.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Number of peers in the group (a listing country or a sector within a region) that had a value, the candidate excluded. A small number means a coarse rank.
