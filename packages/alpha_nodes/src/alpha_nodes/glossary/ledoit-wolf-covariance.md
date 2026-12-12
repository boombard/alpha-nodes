---
id: ledoit-wolf-covariance
name: Ledoit-Wolf covariance
abbreviations: []
aliases: []
kind: ratio
fields: []
implemented_by: []
related: [ex-ante-volatility]
status: draft
sources: []
summary: "A shrunk covariance estimate that pulls the sample covariance towards a constant-variance target."
category: portfolio
---

## Definition

A covariance matrix of returns that is stable with few observations per stock.

## How we calculate it

Weekly returns over 104 weeks, mean-centred, shrunk towards a constant-variance target with the Ledoit-Wolf intensity; converted to monthly for the optimiser.

## Why it matters

A raw sample covariance of many stocks over two years is unreliable and the optimiser exploits its errors.

## Shortcomings and pitfalls

Shrinkage reduces but does not remove estimation error; correlations can change in a crisis.

## Similar terms

See the portfolio design, `design/finance/portfolio.md`, for the whole pipeline.

## Sources

Draft, written from model knowledge; not yet researched. Method: documentation/research/expected-returns.md.

## Prompt note

Shrunk covariance of weekly returns over 104 weeks. Used for risk, never for return forecasts.
