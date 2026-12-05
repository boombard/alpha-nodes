---
id: owner-earnings
name: Owner earnings
abbreviations: []
aliases: []
kind: money
fields: [CashGenerationResult.owner_earnings]
implemented_by: [alpha_nodes.nodes.fundamental_calcs.CashGeneration, alpha_nodes.kernels.fundamentals.owner_earnings]
related: [fcf, fcf-conversion, owner-earnings-yield, net-income]
status: draft
sources: []
summary: "Net income less capex above depreciation, as a three-year median: a steady estimate of cash a business could pay out while staying as it is."
category: cash generation
---

## Definition

A proxy for the cash earnings left to the owners after the investment needed to sustain the business.

## How we calculate it

Per year: $\text{net income} + \text{D\&A} - \max(\text{capex}, \text{D\&A})$. Maintenance capex is proxied by depreciation and amortisation, floored at actual capex, so spending below D&A never adds to earnings (it equals net income) and spending above D&A is deducted. The value is the median of this over the last three years that hold all inputs, ending at the latest complete period. With fewer than three such years it is the latest year's figure and `field_notes` says so. (Ruling, TASK-90: the earlier form added back D&A minus capex, which made capex-light or impairment-hit years look rich, e.g. ENQ.L at 94.7m against net income of 1.6m.)

## Why it matters

It is closer to economic earnings than reported profit when depreciation differs from real reinvestment needs.

## Shortcomings and pitfalls

Maintenance capex is an assumption, not a reported number; growth capex is not separated; working-capital changes are ignored. The median damps a single bad or lucky year but lags a genuine change in earnings power, and an impairment still lowers net income in the years it falls in.

## Similar terms

See [free cash flow](fcf.md), [fcf conversion](fcf-conversion.md), [owner earnings yield](owner-earnings-yield.md), [net income](net-income.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Proxy for owner earnings in the reporting currency: per year net income less any capex above D&A (capex below D&A adds nothing), then the median of the last three years. With fewer than three years it is the latest year alone, see field_notes. An estimate, not reported. May come from an older period, see field_periods.
