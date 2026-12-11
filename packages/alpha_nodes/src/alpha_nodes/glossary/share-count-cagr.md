---
id: share-count-cagr
name: Share-count trend
abbreviations: []
aliases: []
kind: growth
fields: [CashGenerationResult.share_count_cagr]
implemented_by: [alpha_nodes.nodes.fundamental_calcs.CashGeneration, alpha_nodes.kernels.fundamentals.cagr]
related: [shares-diluted, shares-outstanding]
status: draft
sources: []
summary: The compound annual change in diluted shares (period-end shares outstanding when diluted is not reported) from the first to the last period of the window.
category: cash generation
---

## Definition

How fast the number of shares has been growing (dilution) or shrinking (buybacks).

## How we calculate it

$(\text{shares}_{last} / \text{shares}_{first})^{1/y} - 1$ on weighted-average diluted shares, with $y$ the years between the two `period_end`s. Needs at least 2 periods. When `shares_diluted` has fewer than 2 periods, it uses period-end `shares_outstanding` over its own periods instead, and `field_notes` says `basis: shares_outstanding`. One basis per window, never mixed; the window span follows the basis used.

## Why it matters

Dilution shares the same profit among more owners; buybacks do the opposite.

## Shortcomings and pitfalls

Splits not adjusted by the provider show up as huge changes; stock-based pay dilutes quietly. Split restatements are detected from diluted shares only, so on the outstanding basis an unrestated split shows as a split-sized step and the result is null. Period-end counts can move with year-end timing of issues and buybacks, unlike the weighted average.

## Similar terms

See [diluted shares](shares-diluted.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Compound annual change in diluted share count across the window; positive means dilution, negative means buybacks. Needs 2 or more periods. Uses period-end shares outstanding when diluted is not reported; `field_notes` then says so. An unadjusted split can distort it.
