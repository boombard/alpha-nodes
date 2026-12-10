---
id: season-2-5
name: Same-month return two to five years ago
abbreviations: []
aliases: [return seasonality years 2 to 5, season_2_5]
kind: ratio
fields: []
implemented_by: [alpha_nodes.kernels.returns.seasonal_return, alpha_nodes.evaluation.signals.SIGNALS]
related: [season-1y, ltrev-60-13, rank-ic]
status: draft
sources: []
summary: "The average return of the forecast month's calendar month over each of the past two to five years; a signal-lab secondary candidate."
category: price
---

## Definition

For the month we are forecasting, the average of the returns in that same calendar month two, three, four and five years earlier. A high value is the predicted winner. Like the one-year version it predicts a single month ahead.

## How we calculate it

On the total-return index, using month-end levels as for [the one-year version](season-1y.md) (with the same bar tolerance, 7 calendar days by default): with formation month `m`, the mean of `L[m+1-12k] / L[m-12k] - 1` for `k` from 2 to 5, which is the four returns at lags 24, 36, 48 and 60 months. Every one of the eight levels must be present: there is no partial mean. A stock needs 61 month-ends of history, so the first values appear about five years after the panel history starts. It is a lab signal (`SIGNALS`), not a calculation node.

## Why it matters

Its ranking is nearly unrelated to the existing lab signals (rank correlation about 0.0 to 0.06) and about -0.25 with [long-term reversal](ltrev-60-13.md), which also uses returns from years ago, so a result would be largely new information. The lab registered it as a secondary because its evidence is weaker than the one-year version's.

## Shortcomings and pitfalls

It averages four noisy returns, so it is weak by construction; it needs five years of history, which excludes recent listings; and it re-ranks every month with high turnover (about 0.73 of the top quartile replaced each month). In the lab run it is exploratory only: GB at one month has IC 0.023 (EWC t 3.37) and DE and US_broad are null (t 0.88 and 1.21). No cell is tiered, so it carries no weight on this evidence.

## Similar terms

See [same-month return one year ago](season-1y.md), [long-term reversal](ltrev-60-13.md) (rank correlation about -0.25, both use returns from years ago) and [rank information coefficient](rank-ic.md).

## Sources

Draft: defined from our code and the pre-registration. Registration and evidence: `documentation/research/signal-lab-candidates.md` (sections 3 and 4). Lab result: `documentation/research/signal-lab-candidates-run.md` (sections 5.2 and 9).

## Prompt note

Average return of the forecast month's calendar month at lags of two to five years, from month-end levels; high means predicted winner. Absent unless all four lags exist (61 month-ends). A one-month signal. Exploratory in the lab, no tiered result; context, not a verdict.
