# Method research

Evidence reviews of the methods alpha-nodes implements: calc fields, lens components,
scoring rules and campaign gates. Each note asks whether our exact implementation is
supported by credible research, and where it departs from it. Notes are written with the
project skill `/lens-research` (`.claude/skills/lens-research/SKILL.md`), which wraps the
user-level `quant-research` skill.

How this fits with the rest of the docs:

- **Glossary entries** (`packages/alpha_nodes/src/alpha_nodes/glossary/`) hold the one
  definition of each term. A note's sources are what lets an entry move from `draft` to
  `verified` (see design/core.md, Glossary), and the entry's Sources section links back
  to its note. `verified` means the definition is standard and sourced; whether the signal
  is worth using is the note's verdict.
- **Design docs** (design/finance.md) keep the policy and the reasons for it. When a
  note leads to a change, the task that makes it updates the design doc.
- **Names stay here.** Papers, authors and investors are cited in notes and glossary
  Sources sections, never in prompt notes or lens prompts (no priming).

## Note template

`<slug>.md`, named after the method (e.g. `momentum-12-1.md`, `roic-pre-gate.md`):

1. **Header**: date, the method, the glossary ids and code paths covered, and the use
   case assumed. The default is a long-only personal account in liquid listed equities
   across the broker's countries, with retail costs and no shorting or leverage.
2. **Spec as implemented**: signal definition, basis, windows, minimum history, data
   handling, parameters, scoring and cadence, each with a `file:line` reference, and how
   it compares with the TA-Lib reference (`../reference/ta-lib/`) for technical indicators.
3. **Evidence**: the concept, key papers, replications and reviews, credibility and
   trust rating, any quick check that was run (quant-research's answer shape, condensed).
4. **Ours vs evidence**: the gap table (aspect, ours, evidence, gap, severity). Gaps that
   follow only from the use case are marked **use case:**.
5. **Verdict**: first in general, then for the use case in the header (marked
   **use case:**), and for the method's role as one lens input.
6. **Glossary changes**: entries upgraded to `verified`, or left as `draft` and why.
7. **Proposed tasks**: one per gap worth acting on, with the files involved.
8. **Sources**: full citations with links.

## Index

| Note | Method | Covers | Date | Verdict |
|---|---|---|---|---|
| [price-behaviour.md](price-behaviour.md) | price_behaviour lens: 12-1 momentum, price vs 200-day average and slope, volatility, max drawdown, absolute scoring | `momentum-12-1`, `moving-average`, `volatility`, `max-drawdown`, `drawdown-dates` verified; 5 price entries left draft | 2026-12-08 | Definitions standard, no wrong gaps. Momentum real but flat since 2009; 2/3 of weight on one factor; thresholds uncalibrated; absolute scoring where evidence is relative |
