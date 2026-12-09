---
id: hac-t-tests
name: Significance tests of a mean (EWC, Newey-West)
abbreviations: [EWC, NW, HAC]
aliases: [fixed-b t]
kind: ratio
fields: []
implemented_by: [alpha_nodes.kernels.inference.ewc_t, alpha_nodes.kernels.inference.ewc_dof, alpha_nodes.kernels.inference.newey_west_t, alpha_nodes.kernels.inference.llsw_nw_lag, alpha_nodes.kernels.inference.nw_fixed_b_crit, alpha_nodes.kernels.inference.naive_t]
related: [rank-ic]
status: verified
sources:
  - "Lazarus, E., Lewis, D. J., Stock, J. H. and Watson, M. W. (2018), HAR Inference: Recommendations for Practice, Journal of Business & Economic Statistics 36(4), 541-559 (manuscript of July 14, 2018 checked), https://discovery.ucl.ac.uk/10160486/1/har_JBES_v8.pdf"
  - "Kiefer, N. M. and Vogelsang, T. J. (2005), A New Asymptotic Theory for Heteroskedasticity-Autocorrelation Robust Tests, Econometric Theory 21(6), 1130-1164, https://econpapers.repec.org/RePEc:cup:etheor:v:21:y:2005:i:06:p:1130-1164_05"
  - "Hodrick, R. J. (1992), Dividend Yields and Expected Stock Returns: Alternative Procedures for Inference and Measurement, Review of Financial Studies 5(3), 357-386, https://econpapers.repec.org/RePEc:oup:rfinst:v:5:y:1992:i:3:p:357-86"
summary: "t-statistics of the mean of a monthly series whose neighbours overlap: an equal-weighted cosine t (headline) and a Newey-West t with simulated critical values."
category: price
---

## Definition

A t-statistic says how many standard errors a mean is from zero. When the monthly values overlap, as returns over 3 to 12 months do, neighbouring values move together and the ordinary standard error is too small. These tests estimate the standard error allowing for that dependence (HAC: robust to heteroskedasticity and autocorrelation) and compare the t against a reference that allows for the estimate being noisy (fixed-b).

## How we calculate it

The headline is the equal-weighted cosine (EWC) t: with `n` dates, the long-run variance comes from the projections of the demeaned series on `nu = floor(0.4 n^(2/3))` cosine waves, and the t is compared with Student's t with `nu` degrees of freedom. Beside it sits the Newey-West t (Bartlett weights) with bandwidth `S = max(ceil(1.3 sqrt(n)), h)` for horizon `h`, compared with a critical value simulated once per `(n, S)` from 20,000 independent normal series. The classical t (no overlap allowance) is printed only as a foil. Dates with no value are dropped first.

## Why it matters

Without the correction a true zero looks significant far too often, and the more the values overlap the worse it gets.

## Shortcomings and pitfalls

The rules were derived for a simple autoregressive dependence, not for the overlap structure of returns; simulations show near-nominal size, not optimality. Small samples (under about 150 dates, for instance one half of a split sample) leave all of them noisy. They say nothing about how many signals, horizons and periods were tried: with hundreds of cells in a run, a single-test threshold of about 2 is far too lenient.

## Similar terms

The series they are applied to is usually a [rank IC](rank-ic.md) per date.

## Sources

- Lazarus, E., Lewis, D. J., Stock, J. H. and Watson, M. W. (2018), HAR Inference: Recommendations for Practice, Journal of Business & Economic Statistics 36(4), 541-559, https://discovery.ucl.ac.uk/10160486/1/har_JBES_v8.pdf. The bandwidth rule, the cosine count and the Student reference were checked against the July 14, 2018 manuscript; the entry stays verified on that manuscript. Comparing the constants with the published version is parked, as no copy is accessible (research note, section 9.6); the entry is demoted to draft if any differ.
- Kiefer, N. M. and Vogelsang, T. J. (2005), A New Asymptotic Theory for Heteroskedasticity-Autocorrelation Robust Tests, Econometric Theory 21(6), 1130-1164, https://econpapers.repec.org/RePEc:cup:etheor:v:21:y:2005:i:06:p:1130-1164_05. Read in part (Section 3.3 and Table I, not the proofs). Table I (Bartlett critical values) agrees with the lab's simulated values within 0.04.
- Hodrick, R. J. (1992), Dividend Yields and Expected Stock Returns: Alternative Procedures for Inference and Measurement, Review of Financial Studies 5(3), 357-386, https://econpapers.repec.org/RePEc:oup:rfinst:v:5:y:1992:i:3:p:357-86

Research note, with the evidence and our departures from it: `documentation/research/signal-lab-inference.md`.

## Prompt note

t-statistics of a mean over dates, corrected for overlapping returns; the EWC t is the headline and the classical t is a foil. A t near 2 is weak evidence once many signals were tried.
