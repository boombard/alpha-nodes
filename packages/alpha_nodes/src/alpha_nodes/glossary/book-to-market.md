---
id: book-to-market
name: Book to market
abbreviations: []
aliases: [book_to_market]
kind: ratio
fields: []
implemented_by: [alpha_nodes.evaluation.signals.SIGNALS]
related: [market-cap, common-equity, earnings-yield]
status: draft
sources: []
summary: "Common equity as a share of market capitalisation; a signal-lab candidate."
category: valuation
---

## Definition

The accounting value of the shareholders' stake per unit of the price the market puts on it. A high value is cheap: the market values the company at little more than its books.

## How we calculate it

On each formation date `d` the lab builds the market cap as `valuation_on` does: the close of the stock's last bar on or before `d` (absent when that bar is more than the bar tolerance earlier, 7 calendar days by default) times the latest complete `shares_outstanding`, with the price's trading currency converted to the statements' reporting currency on the price date (a GBp series is already GBP). A missing or older-than-7-day fx rate gives an absent value, never a rate of 1. A filing counts only from the day it is known: `filed_at <= d`, else `period_end + 90 days <= d`, so a restatement changes the value only from its filing date. Periods are the production annual periods (`annual_periods`: field-by-field merge, split basis known on `d`, rejected rows dropped; mixed reporting currencies give no value). The numerator is `common_equity` of the newest of the last three known periods that holds it (`latest_complete`). The value is `common_equity / market cap`. It is absent when the period behind the numerator ended more than 15 months before the price date, or when the market cap is absent. A negative book value is kept as a negative value (it ranks as the most expensive), not dropped. It is a lab signal (`SIGNALS`), not a calculation node; the lab computes it with a numpy mirror of the production selections, pinned to them by parity tests.

## Why it matters

It is the oldest value measure and does not depend on a year's profit, so it still ranks companies whose earnings are negative or erratic.

## Shortcomings and pitfalls

Book value understates companies whose assets are intangible or written down by buybacks, and it mixes accounting conventions across countries. A negative book gives a negative value, which ranks such a company with the most expensive.

## Similar terms

See [market capitalisation](market-cap.md), [common equity](common-equity.md) and [earnings yield](earnings-yield.md).

## Sources

Draft: defined from our code. It is a signal-lab candidate; the lab has not yet established that it predicts returns.

## Prompt note

Common equity over market cap, annual figure known on the formation date; negative book kept. Absent when equity is missing, the period is over 15 months old, or the market cap is absent. Context, not a verdict.
