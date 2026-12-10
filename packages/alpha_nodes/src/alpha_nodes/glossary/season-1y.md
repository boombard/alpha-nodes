---
id: season-1y
name: Same-month return one year ago
abbreviations: []
aliases: [return seasonality lag 12, season_1y]
kind: ratio
fields: []
implemented_by: [alpha_nodes.kernels.returns.seasonal_return, alpha_nodes.evaluation.signals.SIGNALS]
related: [season-2-5, ltrev-60-13, momentum-12-1, rank-ic]
status: draft
sources: []
summary: "The return of the calendar month one year before the month being forecast; a signal-lab candidate that predicts that single month."
category: price
---

## Definition

A stock's return in the same calendar month a year earlier than the month we are forecasting. A high value is the predicted winner: stocks that did well in that calendar month last year have tended to do well in it again. It is a signal for one month ahead only.

## How we calculate it

On the total-return index, take each stock's level at the last session of every calendar month (its last own bar on or before that date, absent if that bar is more than the bar tolerance earlier (7 calendar days by default) or the stock has no bar yet). With the formation month `m` and the month-end level `L[j]`, the value is `L[m-11] / L[m-12] - 1`: the return of month `m-11`, which is the month `m+1` being forecast, twelve months earlier. It is absent when either level is absent, so a stock needs 13 month-ends of history. The month-end grid is built over the whole panel history, not only from the first formation date. It is a lab signal (`SIGNALS`), not a calculation node.

## Why it matters

It is one of the few price-only signals that is nearly unrelated to the others the lab tests, so a result adds information instead of repeating one. The month it uses lies inside the window of [12-1 momentum](momentum-12-1.md), and the two rank at about 0.29 correlation, so the evidence is partly shared and must not be counted twice.

## Shortcomings and pitfalls

It predicts a single month, so longer horizons carry no information about it. It re-ranks every month, so a standalone portfolio on it trades a lot (the lab shows about 0.75 of the top quartile replaced each month, and negative net spreads after assumed costs); as one ranking input among others it does not carry that turnover. The lab result is mixed: in the pre-registered primary test (rank IC at one month, whole window, Holm over three markets) GB passes (IC 0.029, EWC t 3.99) while DE (0.010, t 1.50) and US_broad (0.0085, t 1.41) do not. Every other cell of that run is exploratory.

## Similar terms

See [same-month return two to five years ago](season-2-5.md), [long-term reversal](ltrev-60-13.md), [12-1 momentum](momentum-12-1.md) and [rank information coefficient](rank-ic.md).

## Sources

Draft: defined from our code and the pre-registration. Registration and evidence: `documentation/research/signal-lab-candidates.md` (sections 3 and 4). Lab result: `documentation/research/signal-lab-candidates-run.md` (sections 4, 5.1 and 7).

## Prompt note

Total-return of the calendar month one year before the forecast month, from month-end levels; high means predicted winner. Absent without 13 month-ends. A one-month signal, partly shared with 12-1 momentum. Context, not a verdict; do not weigh it as confirmed outside the one market where the lab found it.
