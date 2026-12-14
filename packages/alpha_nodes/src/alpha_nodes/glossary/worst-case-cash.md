---
id: worst-case-cash
name: Worst-case cash
abbreviations: []
aliases: []
kind: ratio
fields: []
implemented_by: []
related: [marketable-limit, limit-offset]
status: draft
sources: []
summary: "The cash left if every order fills at its limit level, costs included; negative means a shortfall."
category: portfolio
---

## Definition

The base-currency cash left after every sell fills at its limit and every buy fills at its limit.

## How we calculate it

Cash after the trades at their sizing prices, plus the change from filling each order at its limit rather than the close, with trading costs from the same cost function as the trade list.

## Why it matters

Sells fund the buys. When this is negative the account could be short of cash if all the buys fill at their limits, and the ticket carries a note naming the shortfall.

## Shortcomings and pitfalls

There is no automatic trimming of the orders; the user decides what to do about a shortfall.

## Similar terms

Cash left uses the sizing prices instead of the limit levels.

## Sources

Draft; the rule is in `design/finance/portfolio.md`, Orders.

## Prompt note

Cash left if every order fills at its limit, costs included. Negative means a shortfall. Deterministic, never from an AI lens.
