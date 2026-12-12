---
id: return-dispersion
name: Return dispersion
abbreviations: []
aliases: []
kind: ratio
fields: []
implemented_by: []
related: [expected-return-mu]
status: draft
sources: []
summary: "The cross-sectional spread of raw one-month returns, averaged over twelve non-overlapping windows."
category: portfolio
---

## Definition

How far apart stocks' monthly returns typically are on one date.

## How we calculate it

The mean over 12 non-overlapping windows of 21 sessions of the cross-sectional standard deviation of raw one-month returns.

## Why it matters

It is the scale that turns a unit-variance score into a monthly return.

## Shortcomings and pitfalls

It replaces each stock's own volatility (Grinold's rule), so calm names are tilted up by the score alone.

## Similar terms

See the portfolio design, `design/finance/portfolio.md`, for the whole pipeline.

## Sources

Draft, written from model knowledge; not yet researched. Method: documentation/research/expected-returns.md.

## Prompt note

Cross-sectional standard deviation of one-month returns, one number per date. Scales scores into returns.
