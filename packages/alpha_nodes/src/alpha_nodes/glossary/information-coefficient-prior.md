---
id: information-coefficient-prior
name: Information coefficient prior
abbreviations: [prior IC]
aliases: []
kind: ratio
fields: []
implemented_by: []
related: [rank-ic, composite-score]
status: draft
sources: []
summary: "A ruled stand-in for a signal's IC when none is measured: half of momentum's measured IC in the same market."
category: portfolio
---

## Definition

The assumed IC for a signal the lab has not measured, labelled as a prior in the evidence.

## How we calculate it

Half of the measured IC of $\text{mom\_12\_1}$ in the same market, stated in `SignalEvidence.source` as `prior:<ruling>`. Prior signals together hold at most 40% of the blend weight.

## Why it matters

It lets fundamental signals enter the blend without pretending they were measured.

## Shortcomings and pitfalls

It is a ruling, not data; if wrong, the blend over- or under-weights those signals.

## Similar terms

See the portfolio design, `design/finance/portfolio.md`, for the whole pipeline.

## Sources

Draft, written from model knowledge; not yet researched. Method: documentation/research/expected-returns.md.

## Prompt note

Assumed IC for a signal without measured evidence. Labelled prior and capped. Not an estimate from data.
