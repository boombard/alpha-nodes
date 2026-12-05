---
id: pe-change
name: P/E change
abbreviations: []
aliases: []
kind: ratio
fields: [ValuationChangeResult.pe_change, ValuationChangeResult.period_end_now, ValuationChangeResult.period_end_then]
implemented_by: [alpha_nodes.nodes.valuation_calcs.ValuationChange]
related: [pe, valuation-dates, earnings-yield]
status: draft
sources: []
summary: The relative change of the P/E ratio between two dates a year apart.
category: valuation
---

## Definition

Whether the market is paying more or less for each unit of earnings than a year ago (re-rating or de-rating), measured only when new earnings were filed in between.

## How we calculate it

$\text{pe}_{now} / \text{pe}_{then} - 1$, with each P/E computed at its own date from the periods known then. `then` is 252 bars before `now`. A P/E is null when its period is more than 15 months before that date's price or the profit is tiny; the "now" side's reason is in `field_notes` under `pe_now` or `earnings_yield_now` (the "then" side has none: a null `pe_then` or `pe_change` may mean the older period was stale). `period_end_then` and `period_end_now` give the fiscal period behind each P/E. When they are equal no filing came between the two dates, so the move is price alone: `pe_change` is null and `field_notes` says "same fiscal period: price move only".

## Why it matters

A price rising faster than earnings shows as a rising P/E: the market's view changed, not just the profit.

## Shortcomings and pitfalls

Needs positive earnings on both dates, and a change in accounting year can drive it.

## Similar terms

See [P/E](pe.md), [valuation comparison dates](valuation-dates.md), [earnings yield](earnings-yield.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Relative change in P/E between now and about a year earlier; positive means re-rating up, negative means de-rating. Null when either P/E is null, or when both P/Es use the same fiscal period (`period_end_then` equals `period_end_now`): then the move is price alone, not a re-rating.
