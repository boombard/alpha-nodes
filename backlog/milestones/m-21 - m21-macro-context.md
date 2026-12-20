---
id: m-21
title: "M21 Macro context"
---

## Description

Planned 2026-12-19 (user). Should macroeconomic conditions (yield curve, GDP, rates, sovereign risk) shape the book, and if so where: in scores, in the portfolio limits, in reviewer context or only in reporting?

Starts with an evidence review (TASK-284 research). Build tasks follow only from its verdicts and the user's approval.

Design constraints from the 2026-12-19 discussion with the user (coordinator session on TASK-272):

- AI never calculates financial figures; those come from deterministic calcs. AI judgement may set allocation parameters such as caps or proportions (user ruling 2026-12-20). Such a setting records its reasons, cited inputs and an expiry, and the report shows what each binding cap costs in `mu`.
- A deterministic macro rule moves `mu` or caps automatically only if a backtest arm over point-in-time macro data improves results out of sample after costs. AI-set parameters cannot be replayed over history without look-ahead, so they are judged on the cost reporting and their record going forward.
- Lenses assess the candidate. Macro is run-level context, so it is not a lens. A candidate-level rate sensitivity component in a deterministic lens would fit.
- A user macro view is an explicit ruling: in the brief priorities, or as a portfolio cap override with reason, source and expiry.

Out of scope until the research reports: any code or config change.
