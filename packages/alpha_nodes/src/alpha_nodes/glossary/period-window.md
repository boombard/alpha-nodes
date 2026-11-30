---
id: period-window
name: Period window
abbreviations: []
aliases: []
kind: count
fields: [PeriodWindow]
implemented_by: [alpha_nodes.metrics.PeriodWindow]
related: [price-window, statement-row]
status: draft
sources: []
summary: "The annual fundamentals periods a metric used: how many, which period ends, currency, suspect count, fields taken from older periods, and fields with less history."
category: window
---

## Definition

Every fundamentals result reports its window: `periods`, `first_period_end`, `last_period_end`, `suspect_periods`, `currency`, `field_periods` and `field_depth`. A field that cannot be computed is null, never 0.

## How we calculate it

At most 10 known annual periods are used (a period is known once filed, or 90 days after its period end when the provider has no filing dates). A latest-point field (leverage, coverage, net debt, owner earnings, FCF) takes the newest of the last three periods that hold all of its inputs. When that is older than `last_period_end`, `field_periods` records the field and the `period_end` it came from; only such older fields are listed. The window of a result spans from the oldest row any field used to the latest period. A `Profitability` or `CapitalReturns` field computed over fewer periods than `periods` (its inputs exist in fewer years, e.g. ROIC needs debt, equity and cash) is listed in `field_depth` with the number of periods it used; fields on the full window are not listed.

## Why it matters

It shows how much history a metric rests on and flags stale fields, so a verdict can be less confident when key numbers are old.

## Shortcomings and pitfalls

A field listed in `field_periods` is not wrong, only older, and a ratio is never mixed across periods. A field in `field_depth` is not wrong, only thin: a mean or minimum over two periods is not a long record, whatever `periods` says. A short window makes means and spreads unreliable.

## Similar terms

See [price window](price-window.md), [statement row](statement-row.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

`periods` counts annual periods used, `first_period_end` to `last_period_end`; `suspect_periods` are unreliable ones. `field_periods` maps fields taken from an older period to its end; `field_depth` maps fields computed over fewer periods than `periods` to their count. Weigh both less. Null means not computable, never zero.
