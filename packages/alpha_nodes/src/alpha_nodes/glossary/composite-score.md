---
id: composite-score
name: Composite score
abbreviations: []
aliases: []
kind: ratio
fields: []
implemented_by: []
related: [signal-score, expected-return-mu, information-coefficient-prior]
status: draft
sources: []
summary: "The weighted sum of a stock's signal scores, one number per stock for ranking and for expected return."
category: portfolio
---

## Definition

One number summarising all admitted signals for a stock.

## How we calculate it

The blend $s_i = \sum_k b_k z_{k,i}$ with blend coefficients $b_k$ from each signal's information coefficient, shrunk towards equal weights, with prior-IC signals capped at 40% of the weight.

## Why it matters

It is the single score the ranked draw and the expected-return step read.

## Shortcomings and pitfalls

The weights rest on short and noisy IC estimates; a weak signal still moves the score.

## Similar terms

See the portfolio design, `design/finance/portfolio.md`, for the whole pipeline.

## Sources

Draft, written from model knowledge; not yet researched. Method: documentation/research/expected-returns.md.

## Prompt note

Weighted sum of signal scores for one stock. Deterministic, never from an AI lens. Higher means better expected return rank.
