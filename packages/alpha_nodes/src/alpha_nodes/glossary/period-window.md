---
id: period-window
name: Period window
abbreviations: []
aliases: []
kind: count
fields: [PeriodWindow, SkippedPeriod.period_end, SkippedPeriod.reason]
implemented_by: [alpha_nodes.metrics.PeriodWindow]
related: [price-window, statement-row]
status: draft
sources: []
summary: "The annual periods a metric used: count, period ends, currency, suspect count, older-period and thin fields, notes on empty fields, and skipped rejected periods."
category: window
---

## Definition

Every fundamentals result reports its window: `periods`, `first_period_end`, `last_period_end`, `suspect_periods`, `currency`, `field_periods`, `field_depth`, `field_notes` and `skipped_periods`. A field that cannot be computed is null, never 0.

## How we calculate it

At most 10 known annual periods are used (a period is known once filed, or 90 days after its period end when the provider has no filing dates). A latest-point field (leverage, coverage, net debt, owner earnings, FCF) takes the newest of the last three periods that hold all of its inputs. When that is older than `last_period_end`, `field_periods` records the field and the `period_end` it came from; only such older fields are listed. The window of a result spans from the oldest row any field used to the latest period. A `Profitability` or `CapitalReturns` field computed over fewer periods than `periods` (its inputs exist in fewer years, e.g. ROIC needs debt, equity and cash) is listed in `field_depth` with the number of periods it used; fields on the full window are not listed. `field_notes` maps a field to the reason it is null or rests on less than it could: a ratio whose denominator was non-positive or below 1% of revenue, a valuation field whose period is more than 15 months before the price date, or owner earnings taken from the latest year only. `skipped_periods` lists periods (`period_end`, `reason`) the provider's checks rejected and the calc left out, so a gap in the years is visible rather than silent.

## Why it matters

It shows how much history a metric rests on and flags stale fields, so a verdict can be less confident when key numbers are old.

## Shortcomings and pitfalls

A field listed in `field_periods` is not wrong, only older, and a ratio is never mixed across periods. A field in `field_depth` is not wrong, only thin: a mean or minimum over two periods is not a long record, whatever `periods` says. A short window makes means and spreads unreliable.

## Similar terms

See [price window](price-window.md), [statement row](statement-row.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

`periods` counts annual periods used (`first_period_end` to `last_period_end`); `suspect_periods` are unreliable. `field_periods` maps fields from older periods to their end; `field_depth` maps thin fields to their period count; `field_notes` says why a field is null; `skipped_periods` lists rejected years left out. Null is never zero.
