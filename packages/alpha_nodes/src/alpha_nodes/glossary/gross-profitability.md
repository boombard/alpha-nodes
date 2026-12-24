---
id: gross-profitability
name: Gross profitability
abbreviations: []
aliases: [gross_profitability, gross profits-to-assets]
kind: ratio
fields: []
implemented_by: [alpha_nodes.evaluation.signals.SIGNALS]
related: [gross-profit, total-assets, roic-pretax]
status: draft
sources: []
summary: "Gross profit as a share of total assets; a signal-lab candidate."
category: profitability
---

## Definition

How much gross profit (revenue less the direct cost of what was sold) the company earns per unit of everything it owns. A high value is a productive business. It is the "gross profits-to-assets" measure of the academic profitability papers.

## How we calculate it

On each formation date `d` the lab takes the newest of the last three known annual periods that holds both `gross_profit` and `total_assets` (`latest_complete`) and divides the first by the second. A filing counts only from the day it is known: `filed_at <= d`, else `period_end + 90 days <= d`, so a restatement changes the value only from its filing date. Periods are the production annual periods (`annual_periods`; mixed reporting currencies give no value). Unlike the value signals there is no market cap, so price, shares and fx play no part and a price move does not change it. It is absent when `total_assets <= 0`, when an input is missing, for the Financials sector, and when the period ended more than 15 months before the price date. It is a lab signal (`SIGNALS`), not a calculation node; it changes no production field.

## Why it matters

Gross profit sits above most accounting choices (overheads, depreciation, interest), so it compares businesses more cleanly than earnings, and the papers found that profitable firms earned higher returns than their value ratios alone suggested.

## Shortcomings and pitfalls

Gross profit is defined differently across industries and countries (what counts as cost of revenue), and banks and insurers have none, so Financials are left out. Total assets include cash and goodwill, so an acquisitive or cash-rich company looks less productive than it is.

## Similar terms

See [gross profit](gross-profit.md), [total assets](total-assets.md), [pre-tax ROIC](roic-pretax.md).

## Sources

Draft, written from model knowledge; not yet researched.

## Prompt note

Gross profit over total assets of the latest complete annual period; lab-only, not used by any lens.
