---
id: TASK-284
title: 'Research: macroeconomic context for a long-only monthly Europe + US book'
status: To Do
assignee: []
created_date: '2026-12-19T10:00:40Z'
updated_date: '2026-12-20T01:47:14Z'
labels:
  - research
  - macro
milestone: m-21
dependencies: []
priority: medium
ordinal: 269000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Research task (M21, user 2026-12-19). Write it with the project skill `/lens-research` (which wraps `quant-research`). Follow documentation/research/README.md, "Writing a research task": answer the questions first, then compare with our implementation.

## Context

- **The strategy:** long-only, about 20 names, rebalanced monthly by hand, a GBP 40k sleeve on IG UK share dealing (costs in research/ig-dealing-costs.md). Universe: large and mid caps in GB, continental Europe (DE, NL, AT) and the US.
- **How the book is built today:** an IC-weighted blend of signals (`signal_scores`) gives the draw order and `mu`. A lens panel and reviewer accept or reject names. Mean-variance then builds the book under `max_weight` 0.10, `sector_cap` 0.25 and region caps of 30/30/40 (runs/mvp_live.yaml). Nothing in the pipeline uses macro data.
- **The user's idea:** let macro conditions shape the book. Examples given:
  - avoid growth or long-duration stocks given the yield curve and GDP;
  - cap tech at 10 % when the curve is steep;
  - cut exposure to a country whose government debt looks unstable (Austria was the example).
- **Data:** free only. Macro series come out late and are revised, so any historical test needs point-in-time vintages (for example ALFRED for the US; Europe less clear). Free factor returns exist (Ken French regional factors, AQR) for quick checks. The M13 backtest has arms and is price-only.
- **Related:** research/value-signals.md (TASK-272) covers value premia since 2007, the duration argument for value against growth, and the look-ahead problem of replaying a model over history (its question 6).
- **Design rules that bound the answer:**
  - AI never calculates financial figures (ROIC, P/E, yields and the like come from deterministic calcs). AI judgement may set allocation parameters such as a sector or country cap, with its reasons and cited inputs recorded (user ruling 2026-12-20).
  - Lenses never see the brief, and assess the candidate rather than the market.
  - The reviewer can demote but never promote, and can read run-level context inputs.

## Questions

1. What does credible evidence say about whether macroeconomic or market-wide conditions predict the relative returns of equity styles, sectors or countries (for example value against growth, or long against short duration)? Cover the US, the UK and continental Europe, and say how robust the evidence is (number of independent episodes, data mining, publication decay, real-time data).
2. Which conditions, if any, hold up out of sample, measured with data available at the time? How large and how reliable is the effect next to the costs of acting on it?
3. Is the evidence stronger for forecasting returns, or for managing risk (limiting exposure to a sensitivity such as interest rates, or to a country or sector)? What does each require?
4. How should a macro view enter a long-only book of about 20 names rebalanced monthly, if at all? Any mechanism is in scope, including none. Examples: expected returns, position or group limits, risk estimates, reporting only, or a human decision. How does each interact with turnover, concentration and the existing caps?
5. How well can a stock's or the book's sensitivity to macro factors (rates, growth, country risk) be measured from free data? How does where a company is listed compare with where it earns its revenue, as a measure of country exposure?
6. Should AI judgement of macro conditions play any role, for example proposing or setting caps or proportions from macro data? How can such a judgement be audited and evaluated, given the look-ahead problem of replaying a model over history?

## Then, our implementation (after the questions)

- Where each supported mechanism would sit in the pipeline:
  - `signal_scores` blend and `mu`;
  - portfolio caps (`sector_cap`, `region_caps`, `max_weight`) and possible dated user overrides;
  - covariance and risk;
  - reviewer context inputs (design/core/review.md);
  - brief priorities;
  - M13 backtest arms;
  - reporting.
- What it would cost to test each candidate rule fairly: a backtest arm fixed in advance, on point-in-time macro data, out of sample, after costs.

## Deliverable

- `documentation/research/macro-context.md`, with a verdict per mechanism for this book and a research index row.
- Proposed backlog tasks (in M21) for the user to approve. Candidates from the discussion, to be confirmed or dropped by the evidence:
  - a report of the book's exposure to rate changes and other macro sensitivities;
  - dated user cap overrides with reason, source and expiry, plus reporting of each binding cap's cost in `mu`;
  - a backtest arm for a macro overlay;
  - a reviewer macro context input.

No code, config or backlog change in this task.

## Files

- Create: `documentation/research/macro-context.md` (note in the research README template shape; the proposed M21 tasks go in a final section: title, what to change, which files)
- Modify: `documentation/research/README.md` (index row)

No code, config, run, glossary or backlog changes. Free sources and free data only. No sign-ins, and no personal details in searches. No investor or fund names in anything meant for lens prompts.

## Steps

1. Read documentation/research/README.md (Writing a research task, Note template), research/value-signals.md (sections 3.6 and 4, and its sources), research/expected-returns.md, research/ig-dealing-costs.md, design/finance/portfolio.md (caps and the optimiser) and design/core/review.md (reviewer context inputs).
2. Run `/lens-research`. Answer Questions 1-6 from the evidence first, using quant-research: credible sources, reliability judged per source, quick checks on free data where useful. Do the checks with data available at the time, or say why that was not possible.
3. Then map each mechanism onto our pipeline, with `file:line` references, and estimate what a fair test of each would need.
4. Write the note with a verdict per mechanism and the proposed M21 tasks, and add the README index row.
5. Run `uv run pytest`, `uv run ruff check` and `uv run pyright`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Research note answers questions 1-6 from credible sources, each source's reliability judged, before comparing with our implementation
- [ ] #2 Verdict per mechanism (expected returns, caps, risk, reviewer context, reporting, human ruling) for a long-only monthly retail Europe + US book
- [ ] #3 Research index row added
- [ ] #4 Follow-up tasks proposed in M21; no code or config changed
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
