---
id: beta-252
name: Market beta (252 days)
abbreviations: []
aliases: [beta, rolling beta, beta_252]
kind: ratio
fields: []
implemented_by: [alpha_nodes.kernels.risk.rolling_beta, alpha_nodes.kernels.risk.rolling_beta_at, alpha_nodes.evaluation.signals.SIGNALS]
related: [volatility, momentum-12-1, resid-mom-12-1, rank-ic]
status: draft
sources: []
summary: "How strongly a stock's daily moves follow the average stock in its market over the last year; a signal-lab low-risk candidate with a registered negative sign."
category: price
---

## Definition

A stock's market beta: the slope of its daily returns on the market's daily returns over the last 252 returns. A beta of 1.5 means the stock has tended to move one and a half times as much as the market on the same day. The lab reads a high value as the predicted winner like every signal, so the low-risk hypothesis (low-beta stocks do better than their beta says) is a **negative** rank IC.

## How we calculate it

On the total-return index, the ordinary-least-squares slope (with an intercept) of the stock's 252 daily log returns on the market's, using the stock's own bars and the market's level on the same dates. It needs 253 own bars, else it is absent. The market is **the equal-weight average return of the lab panel's own members**, per market and per day, over the names with a bar on that day and the day before; the stock itself is one of its members. No index is fetched. It is a lab signal (`SIGNALS`), not a calculation node.

## Why it matters

It is the beta half of the low-risk question: whether calm, low-beta stocks earn more than their risk implies. It overlaps total volatility (rank correlation 0.51 in GB to 0.69 in US_broad) but is a different ranking, and it is nearly unrelated to 12-1 momentum (-0.13 to 0.00).

## Shortcomings and pitfalls

The market is an equal-weight, survivor-only average of the panel, not a cap-weighted index, so the beta is relative to that series: its cross-section is the true betas divided by their mean. The evidence for the effect is for a levered long-short portfolio, and a long-only book gets the lower risk, not a higher return. In the lab run: GB IC -0.017 at one month (EWC t -2.23, not significant after Holm over the six registered tests), about zero after 2009; DE -0.012 (t -0.79); US_broad +0.014, the opposite sign. Exploratory except those three cells.

## Similar terms

See [volatility](volatility.md), [12-1 momentum](momentum-12-1.md), [residual momentum](resid-mom-12-1.md) and [rank information coefficient](rank-ic.md).

## Sources

Draft: defined from our code and the pre-registration. Registration and evidence: `documentation/research/signal-lab-lowrisk.md` (sections 2 to 4) and `documentation/research/expected-returns.md` (5.4). Lab result: `documentation/research/signal-lab-lowrisk.md` (sections 5 to 9).

## Prompt note

Slope of the stock's daily returns on the equal-weight average of its market over 252 returns; high means moves more than the market. Absent under 253 bars. Weak, market-dependent evidence of any return effect. Context, not a verdict.
