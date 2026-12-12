---
id: ex-ante-volatility
name: Ex-ante volatility
abbreviations: []
aliases: []
kind: ratio
fields: []
implemented_by: []
related: [target-weight, ledoit-wolf-covariance]
status: draft
sources: []
summary: "The annualised volatility the target weights would have under the estimated covariance."
category: portfolio
---

## Definition

A forward-looking risk figure for the target portfolio.

## How we calculate it

$\sigma = \sqrt{w^\top \Sigma_m w \cdot 12}$ with $\Sigma_m$ the monthly covariance.

## Why it matters

It checks the optimiser did not take more risk than intended.

## Shortcomings and pitfalls

It trusts the covariance estimate, which is noisy and backward looking.

## Similar terms

See the portfolio design, `design/finance/portfolio.md`, for the whole pipeline.

## Sources

Draft, written from model knowledge; not yet researched. Method: documentation/research/expected-returns.md.

## Prompt note

Estimated annual volatility of the target weights from the covariance. Not realised risk.
