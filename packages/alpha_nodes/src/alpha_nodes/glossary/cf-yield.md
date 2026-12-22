---
id: cf-yield
name: Operating cash flow yield
abbreviations: []
aliases: [cf_yield]
kind: ratio
fields: []
implemented_by: [alpha_nodes.evaluation.signals.SIGNALS]
related: [market-cap, operating-cash-flow, earnings-yield]
status: draft
sources: []
summary: "Operating cash flow as a share of market capitalisation; a signal-lab candidate."
category: valuation
---

## Definition

The cash the operations produced per unit of price paid. A high value is cheap. It is the cash counterpart of [earnings yield](earnings-yield.md).

## How we calculate it

On each formation date `d` the lab builds the market cap as `valuation_on` does: the close of the stock's last bar on or before `d` (absent when that bar is more than the bar tolerance earlier, 7 calendar days by default) times the latest complete `shares_outstanding`, with the price's trading currency converted to the statements' reporting currency on the price date (a GBp series is already GBP). A missing or older-than-7-day fx rate gives an absent value, never a rate of 1. A filing counts only from the day it is known: `filed_at <= d`, else `period_end + 90 days <= d`, so a restatement changes the value only from its filing date. Periods are the production annual periods (`annual_periods`: field-by-field merge, split basis known on `d`, rejected rows dropped; mixed reporting currencies give no value). The numerator is `operating_cash_flow` of the newest of the last three known periods that holds it (`latest_complete`). The value is `operating_cash_flow / market cap`. It is absent when the period behind the numerator ended more than 15 months before the price date, or when the market cap is absent. It is a lab signal (`SIGNALS`), not a calculation node; the lab computes it with a numpy mirror of the production selections, pinned to them by parity tests.

## Why it matters

Cash flow is harder to flatter with accruals than profit, so it can rank a company differently from the earnings yield.

## Shortcomings and pitfalls

It is before capital spending, so a company that must reinvest heavily looks cheaper than it is. It uses the last annual figure and is negative when operations used cash.

## Similar terms

See [market capitalisation](market-cap.md), [operating cash flow](operating-cash-flow.md) and [earnings yield](earnings-yield.md).

## Sources

Draft: defined from our code. It is a signal-lab candidate; the lab has not yet established that it predicts returns.

## Prompt note

Operating cash flow over market cap, annual figure known on the formation date. Absent when it is missing, the period is over 15 months old, or the market cap is absent. Before capex. Context, not a verdict.
