---
id: rank-ic
name: Rank information coefficient
abbreviations: [IC, rank IC]
aliases: [Spearman IC]
kind: ratio
fields: []
implemented_by: [alpha_nodes.kernels.cross_section.rank_ic, alpha_nodes.kernels.cross_section.peer_percentile, alpha_nodes.kernels.cross_section.forward_returns]
related: [hac-t-tests, momentum-12-1]
status: draft
sources: []
summary: "On one date, the rank correlation between a signal and the returns that followed, across the stocks in the cross-section."
category: price
---

## Definition

How well a signal ordered the stocks on one formation date: the correlation between each stock's rank on the signal and its rank on the return earned over the next `h` months. It runs from -1 to 1. Zero means the signal's order told us nothing about the order of returns. The signal lab computes one per month-end and then studies the series of them.

## How we calculate it

On each formation date, over the stocks that have both a signal value and a forward return, both are converted to percentile ranks among peers (the whole market, or within sector for sector ranking) and the Pearson correlation of the two rank vectors is taken. For market ranking this is the Spearman rank correlation; for sector (grouped) ranking it is a pooled within-group correlation, not a plain Spearman over the market. The date is left empty (null) when fewer than `min_names` (default 20) stocks have both values, or when either side has zero variance. The forward return is the simple total-return change from the formation date to `h` months later, so returns for successive months overlap when `h` is more than 1. The mean of the per-date series is reported with its significance tests (see [significance tests of a mean](hac-t-tests.md)).

## Why it matters

It judges a signal by how it orders all the names, not by the top and bottom few, and it is unaffected by outliers and by the scale of the returns.

## Shortcomings and pitfalls

A single date is noisy: with 100 stocks its standard error is about 0.1, so only the mean over many dates means anything. A rank IC gives no amount of return and says nothing about costs, and an IC over `h` months is not comparable with one over a different `h`. The size of an IC that counts as economically meaningful has no agreed threshold in the research read so far; read it with its t-statistic, the horizon and the number of stocks.

## Similar terms

See [significance tests of a mean](hac-t-tests.md). The signal it is often applied to: [12-1 momentum](momentum-12-1.md).

## Sources

Draft: defined from our code and the standard rank-correlation definition; no tier 1-3 source for the definition has been read in full. Background read: Zhang, F., Guo, R. and Cao, H. (2020), Information Coefficient as a Performance Measure of Stock Selection Models, arXiv:2010.08601, https://arxiv.org/abs/2010.08601 (an unrefereed practitioner paper: realised ICs are small and volatile).

Research note, with the evidence on how the lab tests it: `documentation/research/signal-lab-inference.md`.

## Prompt note

Rank correlation between a signal and the following return across stocks on one date; mean over dates is the headline. Null under `min_names` stocks (default 20) or with zero variance; sector ranking pools within groups. Not a return, not a verdict.
