---
id: expected-return-mu
name: Expected return (mu)
abbreviations: [mu]
aliases: []
kind: ratio
fields: []
implemented_by: []
related: [composite-score, return-dispersion]
status: draft
sources: []
summary: "A stock's monthly expected return as a decimal: the return dispersion times its composite score."
category: portfolio
---

## Definition

Our monthly forecast of a stock's return, used only to tilt the portfolio.

## How we calculate it

$\mu_i = D_t \cdot s_i$, with $D_t$ the [return dispersion](return-dispersion.md) and $s_i$ the [composite score](composite-score.md). Monthly decimal, e.g. 0.01 is one percent.

## Why it matters

It is the return input of the optimiser.

## Shortcomings and pitfalls

A tilt, not a forecast to trust in size: ICs are small and uncertain.

## Similar terms

See the portfolio design, `design/finance/portfolio.md`, for the whole pipeline.

## Sources

Draft, written from model knowledge; not yet researched. Method: documentation/research/expected-returns.md.

## Prompt note

Monthly expected return as a decimal, from dispersion times composite score. A ranking tilt, not a price target.
