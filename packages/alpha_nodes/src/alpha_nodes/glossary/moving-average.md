---
id: moving-average
name: 200-bar moving average
abbreviations: [MA]
aliases: [200-day moving average, SMA 200]
kind: ratio
fields: [TrendResult.ma]
implemented_by: [alpha_nodes.nodes.price_calcs.Trend, alpha_nodes.kernels.rolling.sma]
related: [trend-tr-index, pct-above-ma, ma-slope]
status: verified
sources:
  - "TA-Lib, Simple Moving Average (SMA): unweighted arithmetic mean of the last N inputs; reference copy in documentation/reference/ta-lib/functions/sma.md"
  - "Faber, M. (2007), A Quantitative Approach to Tactical Asset Allocation, Journal of Wealth Management (Spring 2007): the 10-month simple moving average rule, about 200 trading days; appraised from secondary summaries, https://papers.ssrn.com/abstract=962461"
summary: The simple average of the last 200 levels of the total-return index.
category: price
---

## Definition

A smoothed price level over about ten months of trading.

## How we calculate it

$\text{SMA}_{200}$ of the [total-return index](total-return-index.md) (split-adjusted close with dividends reinvested), taken at the last bar, so it is a level on the index scale (1 at the first bar), not a price. This matches the momentum metrics. Needs 219 bars for the trend metrics, else null.

## Why it matters

Price above a long moving average is read as an uptrend and below it as a downtrend.

## Shortcomings and pitfalls

It lags the price, and it gives false signals in sideways markets.

## Similar terms

See [trend total-return index](trend-tr-index.md), [index vs moving average](pct-above-ma.md), [moving-average slope](ma-slope.md).

## Sources

- TA-Lib, Simple Moving Average (SMA): unweighted arithmetic mean of the last N inputs; reference copy in documentation/reference/ta-lib/functions/sma.md
- Faber, M. (2007), A Quantitative Approach to Tactical Asset Allocation, Journal of Wealth Management (Spring 2007): the 10-month simple moving average rule, about 200 trading days; appraised from secondary summaries, https://papers.ssrn.com/abstract=962461

Research note, with the evidence on whether the signal works: `documentation/research/price-behaviour.md`.

## Prompt note

Simple average of the last 200 levels of the total-return index (dividends reinvested). A slow trend reference. Null when history is too short.
