---
id: value-range
name: Intrinsic-value band
abbreviations: []
aliases: []
kind: money
fields: [ValuationResult.value_low, ValuationResult.value_high]
implemented_by: [alpha_nodes.nodes.valuation_calcs.Valuation, alpha_nodes.valuation.valuation_on]
related: [owner-earnings, price-to-value]
status: draft
sources: []
summary: "A crude value range: owner earnings capitalised at a high and a low required return."
category: valuation
---

## Definition

A low and a high estimate of what the business is worth if owner earnings stayed flat forever.

## How we calculate it

$\text{owner earnings} / r$ at the hurdle rates $r$ (default 10% gives the low value, 6% the high one, so the price is fair at a 7.5% yield); null when owner earnings are not positive or the latest period ends more than 15 months before the price date (reason in `field_notes`). Owner earnings are the three-year median. Reporting currency.

## Why it matters

It gives a conservative anchor to compare the market value against.

## Shortcomings and pitfalls

It assumes no growth and a fixed discount rate, and it is only as good as the owner-earnings proxy. A rough band, not a forecast.

## Similar terms

See [owner earnings](owner-earnings.md), [price to value](price-to-value.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

A rough value band in the reporting currency: owner earnings capitalised at 10% (low) and 6% (high). Null when owner earnings are not positive or data is over 15 months old, see field_notes. Assumes no growth, so it is a floor: a price above it is not by itself overpricing.
