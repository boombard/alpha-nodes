---
id: max-drawdown
name: Maximum drawdown
abbreviations: [MDD]
aliases: []
kind: ratio
fields: [DrawdownResult.max_drawdown]
implemented_by: [alpha_nodes.nodes.price_calcs.Drawdown, alpha_nodes.kernels.risk.max_drawdown]
related: [drawdown-dates, volatility, total-return-index]
status: verified
sources:
  - "Wikipedia, Drawdown (economics): maximum drawdown is the largest peak-to-valley decline of a level series, scaled by the running peak, https://en.wikipedia.org/wiki/Drawdown_(economics)"
summary: The largest peak-to-trough fall of the total-return index in the window.
category: price
---

## Definition

The worst loss an investor would have suffered buying at a peak and selling at the following trough.

## How we calculate it

Over the last at most 756 bars of the total-return index: $\min_t (TR_t / \max_{s \le t} TR_s) - 1$, a non-positive fraction. Needs at least 252 bars, else null. 0 when the series never fell.

## Why it matters

It shows the depth of pain in the price history that volatility averages away.

## Shortcomings and pitfalls

It depends on the window chosen and on one episode; it says nothing of how long recovery took.

## Similar terms

See [drawdown peak and trough dates](drawdown-dates.md), [realised volatility](volatility.md).
Also [total-return index](total-return-index.md).

## Sources

- Wikipedia, Drawdown (economics): maximum drawdown is the largest peak-to-valley decline of a level series, scaled by the running peak, https://en.wikipedia.org/wiki/Drawdown_(economics)

Research note, with the evidence on whether the signal works: `documentation/research/price-behaviour.md`.

## Prompt note

Largest peak-to-trough fall of total return in the window, at or below zero. Zero means it never fell. Null under 252 bars.
