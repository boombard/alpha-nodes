---
id: momentum-12-1
name: 12-1 momentum
abbreviations: [MOM]
aliases: []
kind: ratio
fields: [MomentumResult.total_return]
implemented_by: [alpha_nodes.nodes.price_calcs.Momentum, alpha_nodes.kernels.returns.skip_return]
related: [trend-tr-index, pct-above-ma, total-return-index]
status: verified
sources:
  - "Jegadeesh, N. and Titman, S. (1993), Returns to Buying Winners and Selling Losers: Implications for Stock Market Efficiency, Journal of Finance 48(1), 65-91, https://econpapers.repec.org/RePEc:bla:jfinan:v:48:y:1993:i:1:p:65-91"
  - "Ken French Data Library, 6 Portfolios Formed on Size and Prior (12-2) Returns and the Momentum factor (prior months 2 to 12), https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html"
  - "Novy-Marx, R. (2012), Is momentum really momentum?, Journal of Financial Economics 103(3), 429-453, https://econpapers.repec.org/RePEc:eee:jfinec:v:103:y:2012:i:3:p:429-453"
summary: Total return from twelve months ago to one month ago, skipping the most recent month.
category: price
---

## Definition

The classic cross-sectional momentum signal: how much the stock gained over the past year, leaving out the latest month to avoid short-term reversal.

## How we calculate it

On the total-return index $TR$ (dividends reinvested on their ex-date; closes are already split-adjusted): $TR_{t-21} / TR_{t-252} - 1$ over bars. It needs at least 253 bars, else it is null. This is the signal Ken French's library calls prior 12-2 (the return over months 12 to 2 before the as-of date, skipping the latest month); we count 21 bars as one month rather than using calendar month-ends.

## Why it matters

Stocks that rose over the past year have, on average, tended to keep outperforming for some months.

## Shortcomings and pitfalls

It is a statistical tendency, not a reason by itself to buy; it says nothing about the business and crashes in sharp market reversals.

## Similar terms

See [trend total-return index](trend-tr-index.md), [index vs moving average](pct-above-ma.md).
Also [total-return index](total-return-index.md).

## Sources

- Jegadeesh, N. and Titman, S. (1993), Returns to Buying Winners and Selling Losers: Implications for Stock Market Efficiency, Journal of Finance 48(1), 65-91, https://econpapers.repec.org/RePEc:bla:jfinan:v:48:y:1993:i:1:p:65-91
- Ken French Data Library, 6 Portfolios Formed on Size and Prior (12-2) Returns and the Momentum factor (prior months 2 to 12), https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html
- Novy-Marx, R. (2012), Is momentum really momentum?, Journal of Financial Economics 103(3), 429-453, https://econpapers.repec.org/RePEc:eee:jfinec:v:103:y:2012:i:3:p:429-453

Research note, with the evidence on whether the signal works: `documentation/research/price-behaviour.md`.

## Prompt note

Total return with dividends reinvested from twelve months ago to one month ago, skipping the latest month. Null under 253 bars. Context about the price path, not a verdict on the business.
