---
id: TASK-272
title: 'Research: value signals for a long-only monthly Europe + US book'
status: Done
assignee: []
created_date: '2026-12-16T02:15:53Z'
updated_date: '2026-12-20T01:50:44Z'
labels:
  - research
  - valuation
milestone: m-18
dependencies: []
priority: medium
ordinal: 257000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Research task (M18, user 2026-12-16). Write it with the project skill `/lens-research` (which wraps `quant-research`);
follow documentation/research/README.md, Writing a research task: answer the questions first, compare with our
implementation after.

## Context

- The strategy: long-only, about 20 names, rebalanced monthly by hand, GBP 40k sleeve, IG UK share dealing (costs in
  research/ig-dealing-costs.md). Universe: large and mid caps in GB, continental Europe (DE, NL, AT) and the US.
- Data: free only (no paid fundamentals). yfinance gives about 4 annual periods, not point-in-time and with restatement
  look-ahead outside the US; EDGAR gives US point-in-time history (TASK-180). Free factor returns exist (Ken French
  regional factors, AQR) for quick checks.
- No evidence review of value signals has been done. research/sector-relative-quality.md touched valuation only as
  "read the yields within sector" and research/expected-returns.md covers turning scores into `mu`, not which value
  measure to score.

## Questions

1. What does credible evidence say about value premia in equities in the US, the UK and continental Europe, and how have
   they behaved over time, in particular since about 2007? How robust is the evidence (data mining, publication decay,
   regime dependence)?
2. Which ways of measuring "cheapness" hold up, and why? Any approach is in scope, including changing what is measured
   (for example how intangibles, leverage, sector composition or the choice of earnings, cash flow or book are handled).
3. How does value interact with profitability or quality and with momentum: overlap, diversification, conditional
   effects? What does that imply for a book that already scores momentum and return on capital?
4. Over what horizon does value predict returns, and what does that mean for monthly rebalancing, turnover and costs for
   a long-only retail book of about 20 names?
5. Which of these can be measured with free data for our markets, and how reliable would that measurement be? Run quick
   checks on free factor data where useful.
6. Should AI judgement of valuation play any role (for example a lens reading valuation against the business), given the
   look-ahead problems of replaying a model over history?

## Then, our implementation (after the questions)

- `earnings_yield` and `roic_pretax_mean` are `signal_scores` signals on **prior** ICs (runs/mvp_live.yaml evidence
  block); `earnings_yield` therefore moves `mu` without measured support.
- Calc fields: `valuation` (`earnings_yield`, `pe`, `owner_earnings_yield`, `value_low/high`, `price_to_value`) in
  `alpha_nodes.nodes.valuation_calcs`; sector ranks of the two yields (M15).
- `quality_value` reads valuation as context only; the no-growth value band and `price_to_value` are unvalidated
  (design/finance/lenses.md, `quality_value`, Stance rule).
- Glossary entries `earnings-yield`, `owner-earnings-yield`, `pe`, `price-to-value` are `draft`.

## Deliverable

- `documentation/research/value-signals.md` with a tradability verdict per value measure for this book, and the
  research index row.
- Glossary entries upgraded to `verified` where the sources support the definition.
- Proposed backlog tasks (in M18) for the user to approve: for example signal changes, lab runs, the prior IC for
  `earnings_yield`, or dropping fields. No code or config change in this task.

## Files

- Create: `documentation/research/value-signals.md` (note in the research README template shape; the proposed M18 follow-up tasks go in a final section: title, what to change, which files)
- Modify: `documentation/research/README.md` (index row)
- Modify: `packages/alpha_nodes/src/alpha_nodes/glossary/earnings-yield.md`, `owner-earnings-yield.md`, `pe.md`, `price-to-value.md` (status `verified` and sources only where the evidence supports the definition)

No code, config, run or backlog changes. Free sources and free factor data only (Ken French, AQR); no sign-ins, no personal details in searches.

## Steps

1. Read documentation/research/README.md (Writing a research task, Note template), research/sector-relative-quality.md, research/expected-returns.md, research/ig-dealing-costs.md, and the `quality_value` section of design/finance/lenses.md.
2. Run `/lens-research` on the value measures. Answer Questions 1-6 from the evidence first (quant-research: credible sources, reliability judged per source, quick checks on free factor data where useful), before reading our implementation.
3. Then extract the spec as implemented (`alpha_nodes.nodes.valuation_calcs`, the sector ranks, `runs/mvp_live.yaml` evidence block, the `quality_value` stance rule) with `file:line` references, and write the gap table.
4. Write the note with a tradability verdict per value measure for this book and a verdict on the prior IC `earnings_yield` carries in `mu`; add the README index row.
5. Upgrade the glossary entries the sources support, then run `uv run pytest packages/alpha_nodes/tests/test_glossary_finance.py packages/lensgraph/tests/test_glossary.py`.
6. List the proposed M18 follow-up tasks in the note (the coordinator creates them after the user approves). Run `uv run pytest`, `uv run ruff check`, `uv run pyright`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Research note answers questions 1-6 from credible sources, each source's reliability judged, before comparing with our implementation
- [x] #2 Verdict per value measure for a long-only monthly retail Europe + US book, and on the prior IC `earnings_yield` carries in `mu`
- [x] #3 Glossary entries upgraded where supported; research index row added
- [x] #4 Follow-up tasks proposed in M18; no code or config changed
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [x] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_94c8a5835359, worktree task-272

round 1 sent: 7 findings

round 2 sent: 3 findings

user round sent: add Q7 on cross-value-measure interactions

Q7 round review sent: 4 findings

user round sent: read 6 full-text papers from Zotero

full-text round review sent: 4 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-272 summary: value-signals research note

Worker summary: wrote documentation/research/value-signals.md. It answers questions 1-7 from the evidence, rates each source's credibility, and then compares the evidence with our implementation (sections 6 and 6.1). It gives a verdict per value measure and lists 11 proposed M18 follow-up tasks (section 8). It also adds the research README index row. The glossary entries earnings-yield, owner-earnings-yield, pe and price-to-value all stay draft, because no source supports our single-year net income / market-cap convention. No code, config or backlog changes. Checks: pytest -m "" 3476 passed, ruff and pyright clean (full-text round); the later rounds were docs-only and passed the quick run.

Key findings:
- Value since 2007 is about zero on Ken French data. Europe HML: 7.7%/yr (t 2.6) before, 1.1% (t 0.45) after. US HML: 6.0% before, -0.9% after.
- UK value since 2007 is not established: AQR HML FF +4.58% (t 1.74), HML Devil +3.20% (t 0.93), Northumbria -2.09% (t -0.70).
- The earnings_yield prior IC is unsupported: its values are copies of the roic_pretax_mean priors (runs/mvp_live.yaml:51-60).
- Ep is one of the weaker price ratios in Hou et al. Table 4 (the ratios were not tested against each other). In Loughran-Wellman, EM is on a par with B/M, not better, and beats E/P only in the US.
- Costs (Novy-Marx-Velikov Table 3): value 0.47 gross, 0.42 %/m net. Value plus profitability: 0.82 gross, 0.77 net (net alpha 0.49, t 3.93). These are US spreads only; stamp duty and FX are not covered.
- Arnott et al.: revaluation explains two-thirds of HML variance. After 2007 every value definition underperformed: B/P -5.4%/yr, 5-year averaged E/P -2.2% (t -0.93, indistinguishable from zero). It is not shown that our single-year earnings_yield is less exposed.
- Q7, added at the user's request (comparing value measures against each other): averaging value ratios buys stability only. The ratios correlate 0.73-0.92; the composite has 8% lower volatility than B/M over the full sample and 15% lower after 2007, and none of it is significant after 2007. Conditioning value on profitability or quality is supported in the US and moderately in Europe: Novy-Marx 2013 finds a value spread of 0.68 %/m among profitable firms against 0.41 unconditionally; the value plus profitability strategy survives costs; the evidence uses gross profits-to-assets, not roic_pretax_mean. Proposed task 4 (value within quality) is now the best-evidenced follow-up.
- Fama-French international, 1990-2015: Europe HML 0.33 %/m (t 2.40), RMW 0.40 (t 4.70); big-stock value in Europe is weaker (t 1.14).

Rounds: 3 initial rounds; a user round on Q7 (4 findings, then 0); a user round on six full-text papers (4 findings, then 0). Verdict: approved by review.

Open points for the human:
- The 11 proposed follow-up tasks (note section 8): the user chose not to create any yet.
- Still read only from abstracts or summaries: Lev-Srivastava, Sloan, Piotroski-So, Walkshaeusl, FF1998. No paper gives a Europe-only after-cost test.
- The French checks are portfolio-level, not a stock-level earnings_yield test.
- The AQR workbook has no explicit research licence. The data was kept in /tmp; only the code is embedded in the note.

Landed 09d2cad6..09d2cad6 on boom/value-research
<!-- SECTION:FINAL_SUMMARY:END -->
