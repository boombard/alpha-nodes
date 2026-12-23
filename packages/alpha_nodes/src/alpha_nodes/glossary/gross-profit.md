---
id: gross-profit
name: Gross profit
abbreviations: []
aliases: []
kind: money
fields: [FundamentalsSchema.gross_profit]
implemented_by: [alpha_nodes.datasets.FundamentalsSchema]
related: [revenue, operating-income]
status: draft
sources: []
summary: Revenue less the direct cost of the goods or services sold, for the year.
category: statement
---

## Definition

What is left of a year's revenue after the direct costs of producing what was sold (materials, direct labour, delivery), before overheads, interest and tax.

## How we calculate it

An ingested line item of the annual fundamentals frame, in the reporting currency's major unit: provider-neutral, nullable (a missing item is null, never 0), taken from the filing known on the as-of day. EDGAR uses the tagged gross profit; when untagged it is revenue minus cost of revenue from the same period and filing, recorded as `derived:gross_profit`. yfinance uses its "Gross Profit" row. Filers with neither (banks, insurers) have null.

## Why it matters

It is the numerator of gross profits-to-assets, the profitability measure in the research on value working better among profitable firms.

## Shortcomings and pitfalls

Firms classify costs differently (what counts as cost of revenue), so levels are not comparable across industries or accounting regimes. Not reported by many financial firms.

## Similar terms

See [revenue](revenue.md), [operating income](operating-income.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Gross profit for the annual period: revenue less direct costs of sales. Null when unreported or not applicable.
