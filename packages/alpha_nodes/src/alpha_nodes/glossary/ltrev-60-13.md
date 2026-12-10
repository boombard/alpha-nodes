---
id: ltrev-60-13
name: Long-term reversal (60 to 13 months)
abbreviations: []
aliases: [multi-year reversal, ltrev_60_13]
kind: ratio
fields: []
implemented_by: [alpha_nodes.kernels.returns.long_term_reversal, alpha_nodes.evaluation.signals.SIGNALS]
related: [season-1y, season-2-5, momentum-12-1, max-drawdown, rank-ic]
status: draft
sources: []
summary: "Minus the total return from five years ago to thirteen months ago; past losers are the predicted winners. A signal-lab secondary candidate."
category: price
---

## Definition

How badly a stock did over the long window that ends a year before the as-of date: minus that return, so a high value means a past loser, which the signal predicts will do better. It is the opposite sign to [12-1 momentum](momentum-12-1.md) and uses a much older window.

## How we calculate it

On the total-return index, `1 - TR[t-273] / TR[t-1260]` over the stock's own bars, where 273 bars is 13 months and 1,260 bars is 60 months (21 bars to a month, as for the other lab signals). It needs 1,261 bars of history, else it is absent. Unlike the seasonal signals it uses bar offsets, not calendar month-ends. It is a lab signal (`SIGNALS`), not a calculation node.

## Why it matters

It is the one multi-year mean-reversion signal the lab tests, and its ranking is nearly unrelated to momentum and to the one-month return, so a result would be new information.

## Shortcomings and pitfalls

The evidence for it is the weakest of the candidates, and in large-company universes it is expected to be small. Its ranking overlaps with the three-year drawdown (rank correlation about -0.3 in the lab, the same long price history). In the lab run it is exploratory only: the one-month IC is negative in all three markets (the registered sign was positive; DE -0.023, EWC t -2.16), and the positive 6- and 12-month spreads in GB and US_broad come with a rank IC near zero, which points to a few extreme names. It carries no weight on this evidence.

## Similar terms

See [12-1 momentum](momentum-12-1.md), [maximum drawdown](max-drawdown.md), [same-month return one year ago](season-1y.md) and [rank information coefficient](rank-ic.md).

## Sources

Draft: defined from our code and the pre-registration. Registration and evidence: `documentation/research/signal-lab-candidates.md` (sections 3 and 4). Lab result: `documentation/research/signal-lab-candidates-run.md` (sections 5.3 and 9).

## Prompt note

Minus the total return from 60 months to 13 months ago (past losers score high), on the total-return index. Absent under 1,261 bars. Weak evidence; in the lab its one-month rank IC was not at the expected sign. Context, not a verdict.
