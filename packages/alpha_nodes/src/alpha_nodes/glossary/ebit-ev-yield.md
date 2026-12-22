---
id: ebit-ev-yield
name: Operating income over enterprise value
abbreviations: []
aliases: [ebit_ev_yield]
kind: ratio
fields: []
implemented_by: [alpha_nodes.kernels.fundamentals.ev_yield, alpha_nodes.evaluation.signals.SIGNALS]
related: [market-cap, operating-income, total-debt, cash, earnings-yield]
status: draft
sources: []
summary: "Operating income as a share of market capitalisation plus debt minus cash; a signal-lab candidate."
category: valuation
---

## Definition

The operating profit you get per unit of price paid for the whole business, debt included and cash netted off. A high value is cheap. Unlike [earnings yield](earnings-yield.md) it does not depend on how the company is financed.

## How we calculate it

On each formation date `d` the lab builds the market cap as `valuation_on` does: the close of the stock's last bar on or before `d` (absent when that bar is more than the bar tolerance earlier, 7 calendar days by default) times the latest complete `shares_outstanding`, with the price's trading currency converted to the statements' reporting currency on the price date (a GBp series is already GBP). A missing or older-than-7-day fx rate gives an absent value, never a rate of 1. A filing counts only from the day it is known: `filed_at <= d`, else `period_end + 90 days <= d`, so a restatement changes the value only from its filing date. Periods are the production annual periods (`annual_periods`: field-by-field merge, split basis known on `d`, rejected rows dropped; mixed reporting currencies give no value). The numerator is `operating_income` of the newest of the last three known periods that holds `operating_income`, `total_debt` and `cash` together (`latest_complete`). The value is `operating_income / (market cap + total_debt - cash)` (kernel `ev_yield`, a safe ratio). It is absent when the period behind the numerator ended more than 15 months before the price date, or when the market cap is absent. It is also absent when any of the three inputs is missing, when the enterprise value is zero or negative, and always for the canonical sector Financials, where debt is not a financing choice and no enterprise value is defined. It is a lab signal (`SIGNALS`), not a calculation node; the lab computes it with a numpy mirror of the production selections, pinned to them by parity tests.

## Why it matters

It is a value measure that ignores capital structure, so a heavily indebted and a debt-free company can be compared. It is the lab's candidate for an operating-profit alternative to the earnings yield.

## Shortcomings and pitfalls

It uses the last annual figures, not trailing ones. Cash held for operations is netted in full, and `total_debt` has no lease adjustment other than what the statements report. A negative operating income gives a negative yield. Financials are left out, so the signal covers fewer names than the other value signals.

## Similar terms

See [earnings yield](earnings-yield.md), [operating income](operating-income.md), [total debt](total-debt.md), [cash](cash.md) and [market capitalisation](market-cap.md).

## Sources

Draft: defined from our code. It is a signal-lab candidate; the lab has not yet established that it predicts returns.

## Prompt note

Operating income over market cap plus total debt minus cash, annual figures known on the formation date. Absent for enterprise value of zero or less, a missing input, Financials, or a period over 15 months old. Context, not a verdict.
