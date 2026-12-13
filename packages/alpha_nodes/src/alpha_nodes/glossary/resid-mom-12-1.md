---
id: resid-mom-12-1
name: Residual momentum (12-1)
abbreviations: []
aliases: [idiosyncratic momentum, resid_mom_12_1]
kind: ratio
fields: []
implemented_by: [alpha_nodes.kernels.returns.residual_momentum, alpha_nodes.kernels.returns.rolling_residual_momentum, alpha_nodes.evaluation.signals.SIGNALS]
related: [momentum-12-1, beta-252, season-1y, rank-ic]
status: draft
sources:
  - "Blitz, D., Huij, J. and Martens, M. (2011), Residual momentum, Journal of Empirical Finance 18(3), 506-521"
summary: "The past year's return that is not explained by the market, scaled by its own variability; a signal-lab candidate that follows Blitz, Huij and Martens with a market-only model."
category: price
---

## Definition

How much a stock gained over the past year (leaving out the latest month) **beyond what the market's moves explain**, divided by how variable that unexplained part has been. It is [12-1 momentum](momentum-12-1.md) with the market's contribution taken out, so a stock that only rose because the market did, or because it has a high beta, scores low. A high value is the predicted winner.

## How we calculate it

On month-end total-return levels (each stock's last bar of the calendar month, absent past the bar tolerance): regress the stock's 36 monthly log returns, ending one month before the formation month, on the market's, **with an intercept**; the residuals leave out the fitted average (alpha). The value is the sum of the last 11 residuals (months m-11 to m-1) divided by the standard deviation of all 36. It needs 38 month-ends of history, with no gap in the window, else it is absent. An asset equal to the market has no residual and is absent, not a ratio of rounding noise. The market is the equal-weight average return of the lab panel's own members. It is a lab signal (`SIGNALS`), not a calculation node.

## Why it matters

Residual momentum is documented to earn a return similar to total-return momentum at lower risk, and to avoid some of momentum's market-driven crashes. Its ranking differs from raw 12-1 momentum (rank correlation 0.73 to 0.77 in the lab, against 0.92 for the no-intercept proxy that was first rejected as a duplicate), so a result is partly new information.

## Shortcomings and pitfalls

Departs from the paper: the regression uses the market only (CAPM), not market, size and value, because no free daily GB size and value factors are stored; the market is an equal-weight, survivor-only average, not a cap-weighted index. The paper's evidence is US, mostly long-short and before 2010. In the lab run (one month ahead, whole window): GB IC 0.024 and DE 0.038 both pass Holm over the six registered tests, US_broad 0.010 does not; each is below the IC of raw 12-1 momentum in the same market (0.039, 0.048, 0.018), and after 2009 only DE keeps a clear value (0.024; GB 0.015, US_broad 0.003). It shares much of its information with momentum, so the two are not independent confirmations.

## Similar terms

See [12-1 momentum](momentum-12-1.md), [market beta](beta-252.md), [same-month return one year ago](season-1y.md) and [rank information coefficient](rank-ic.md).

## Sources

- Blitz, D., Huij, J. and Martens, M. (2011), Residual momentum, Journal of Empirical Finance 18(3), 506-521

Registration and evidence: `documentation/research/signal-lab-lowrisk.md` (sections 2 to 4) and `documentation/research/factor-regression.md` (section 6). Lab result: `documentation/research/signal-lab-lowrisk.md` (sections 5 to 9).

## Prompt note

Past-year return not explained by the market (market-model residuals, 11 months, scaled by the residuals' standard deviation), skipping the latest month. Absent under 38 month-ends. Related to 12-1 momentum (rank correlation about 0.75). Context about the price path, not a verdict.
