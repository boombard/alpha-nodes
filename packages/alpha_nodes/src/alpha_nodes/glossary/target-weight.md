---
id: target-weight
name: Target weight
abbreviations: []
aliases: []
kind: ratio
fields: []
implemented_by: []
related: [ex-ante-volatility]
status: draft
sources: []
summary: "The share of the portfolio a policy wants to hold in a stock; weights and cash sum to one."
category: portfolio
---

## Definition

The desired weight of one stock after optimisation, long only.

## How we calculate it

The output of the policy for one formation date: weights at most the position cap, summing with cash to 1.

## Why it matters

It is what the trade list moves the account towards.

## Shortcomings and pitfalls

Targets ignore execution delay and whole-share rounding until the trade list is built.

## Similar terms

See the portfolio design, `design/finance/portfolio.md`, for the whole pipeline.

## Sources

Draft, written from model knowledge; not yet researched. Method: documentation/research/expected-returns.md.

## Prompt note

Desired portfolio share of a stock after the policy. Long only; with cash sums to one.
