---
id: volatility
name: Realised volatility
abbreviations: [vol]
aliases: []
kind: ratio
fields: [VolatilityResult.annualised]
implemented_by: [alpha_nodes.nodes.price_calcs.Volatility, alpha_nodes.kernels.risk.realised_volatility]
related: [max-drawdown, total-return-index]
status: verified
sources:
  - "Wikipedia, Volatility (finance): realised volatility as the standard deviation of logarithmic returns, annualised by the square root of 252 trading days, https://en.wikipedia.org/wiki/Volatility_(finance)"
  - "TA-Lib, STDDEV (population standard deviation, divisor N); our sample (ddof=1) version differs by sqrt(N/(N-1)); reference copy in documentation/reference/ta-lib/functions/stddev.md"
summary: The annualised standard deviation of daily returns over the last year.
category: price
---

## Definition

How much the price has swung day to day, scaled to a year.

## How we calculate it

Standard deviation (sample, $ddof = 1$) of daily log total returns over the last 252 returns, times $\sqrt{252}$. Needs at least 63 returns, else null. TA-Lib's `STDDEV` is the population version (divisor N); ours is the sample version, so a TA-Lib value is rescaled by $\sqrt{N/(N-1)}$ to match.

## Why it matters

It is the usual measure of how risky the price path has been.

## Shortcomings and pitfalls

It treats up and down moves alike and looks only backwards; calm periods understate later risk.

## Similar terms

See [maximum drawdown](max-drawdown.md).
Also [total-return index](total-return-index.md).

## Sources

- Wikipedia, Volatility (finance): realised volatility as the standard deviation of logarithmic returns, annualised by the square root of 252 trading days, https://en.wikipedia.org/wiki/Volatility_(finance)
- TA-Lib, STDDEV (population standard deviation, divisor N); our sample (ddof=1) version differs by sqrt(N/(N-1)); reference copy in documentation/reference/ta-lib/functions/stddev.md

Research note, with the evidence on whether the signal works: `documentation/research/price-behaviour.md`.

## Prompt note

Annualised standard deviation of daily log total returns over about the last year; not directional: high means large swings either way. Null under 63 returns.
