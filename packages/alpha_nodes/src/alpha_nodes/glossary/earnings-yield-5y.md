---
id: earnings-yield-5y
name: Five-year average earnings yield
abbreviations: []
aliases: [earnings_yield_5y]
kind: ratio
fields: []
implemented_by: [alpha_nodes.kernels.fundamentals.mean_tail, alpha_nodes.evaluation.signals.SIGNALS]
related: [market-cap, net-income, earnings-yield]
status: draft
sources: []
summary: "Mean net income of the last five years as a share of market capitalisation; a signal-lab candidate."
category: valuation
---

## Definition

The earnings yield with the profit averaged over five years, so one good or bad year moves it less. A high value is cheap.

## How we calculate it

On each formation date `d` the lab builds the market cap as `valuation_on` does: the close of the stock's last bar on or before `d` (absent when that bar is more than the bar tolerance earlier, 7 calendar days by default) times the latest complete `shares_outstanding`, with the price's trading currency converted to the statements' reporting currency on the price date (a GBp series is already GBP). A missing or older-than-7-day fx rate gives an absent value, never a rate of 1. A filing counts only from the day it is known: `filed_at <= d`, else `period_end + 90 days <= d`, so a restatement changes the value only from its filing date. Periods are the production annual periods (`annual_periods`: field-by-field merge, split basis known on `d`, rejected rows dropped; mixed reporting currencies give no value). The numerator is the mean `net_income` of the last five known periods (kernel `mean_tail`), taken over the known periods directly, not through `latest_complete`. The value is that mean over market cap. It is absent when fewer than five periods are known, when the five are not consecutive years (the first and last period ends more than 4 years and 6 months apart), or when any of the five has no `net_income`: there is no partial mean. It is absent when the newest of the five periods ended more than 15 months before the price date, or when the market cap is absent. It is a lab signal (`SIGNALS`), not a calculation node; the lab computes it with a numpy mirror of the production selections, pinned to them by parity tests.

## Why it matters

Averaging over a cycle damps the swings of annual profit, which is the usual objection to the plain earnings yield.

## Shortcomings and pitfalls

It needs five years of filings, so young listings and names with gaps in their statements are absent, and the signal covers fewer names than the one-year yield. The average mixes profits from before and after changes in the business or in the share count, while the market cap is today's.

## Similar terms

See [earnings yield](earnings-yield.md), [net income](net-income.md) and [market capitalisation](market-cap.md).

## Sources

Draft: defined from our code. It is a signal-lab candidate; the lab has not yet established that it predicts returns.

## Prompt note

Mean net income of the last five consecutive known years over market cap. Absent with fewer than five, a gap, a year without net income, or a newest period over 15 months old. Context, not a verdict.
