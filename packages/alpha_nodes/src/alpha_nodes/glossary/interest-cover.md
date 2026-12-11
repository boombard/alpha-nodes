---
id: interest-cover
name: Interest cover
abbreviations: []
aliases: []
kind: ratio
fields: [BalanceSheetResult.interest_cover]
implemented_by: [alpha_nodes.nodes.fundamental_calcs.BalanceSheet, alpha_nodes.kernels.fundamentals.safe_ratio]
related: [debt-to-equity, operating-income, interest-expense]
status: draft
sources: []
summary: How many times operating income (EBIT) covers interest expense at the latest period.
category: leverage
---

## Definition

A measure of how comfortably the company can pay the interest on its debt out of operating profit.

## How we calculate it

$\text{operating income (EBIT)} / \text{interest expense}$ at the latest complete point; null when interest expense is missing or not positive.

## Why it matters

Thin cover means a small drop in profit can threaten payments.

## Shortcomings and pitfalls

The basis is EBIT, not EBITDA. Rating-agency bands are on EBITDA (S&P's corporate methodology: 3-6 significant, 2-3 aggressive, below 2 highly leveraged), so an EBIT cover of 3 is stricter than the same EBITDA cover. Interest expense can be missing or netted against interest income by the provider, which flatters or hides the figure.

## Similar terms

See [debt to equity](debt-to-equity.md), [operating income](operating-income.md), [interest expense](interest-expense.md).

## Sources

Draft. The EBIT basis versus the EBITDA rating bands is in `documentation/research/sector-relative-quality.md`, Evidence 7 (interest cover).

## Prompt note

Operating income (EBIT, not EBITDA) divided by interest expense at the latest complete period; 8 means eight times. Rating-agency bands are on EBITDA, so this reads stricter than the same number there. Null when interest expense is missing or zero (not the same as infinite cover). May come from an older period.
