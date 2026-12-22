---
id: TASK-295
title: >-
  Rule for not-applicable names: financials accepted on momentum_context alone
  (floor retune or minimum lenses)
status: To Do
assignee: []
created_date: '2026-12-22T09:22:02Z'
labels:
  - plan
  - design
milestone: m-18
dependencies:
  - TASK-294
ordinal: 280000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Why

After TASK-291 and TASK-294, a name in an excluded industry (banks, insurers: `quality_value`
abstains `not_applicable`) passes the lens gate, and `quality_value` leaves the floor's `W_max`.
The replay of campaign-63cadca9b6cd (research/abstention-kinds-replay.md) shows the effect:
accepted names go from 67 to 116 (+49), and all 49 are accepted on `momentum_context` alone,
with share 0.50 or 0.75 and stance +1. The 0.45 floor never binds for them. So for financials,
acceptance reduces to "momentum is positive", and no lens sees their fundamentals.

The floor was not retuned (user ruling 2026-12-22). The user asked (2026-12-22, at the TASK-294
review) for a follow-up to decide a rule for not-applicable names.

## To decide (plan task: coordinator and user, then refine into worker tasks)

- Option A: retune the evidence floor for names with a not-applicable lens.
- Option B: require at least two lenses with a view (ok verdicts) before a name can be accepted. This
  would be a generic lensgraph rule, e.g. a minimum count of delivering lenses on the aggregator or the
  stage policy.
- Option C: a finance lens or fundamentals for financials (bank-specific metrics), so they are not
  judged on momentum alone.
- Evidence: research/abstention-kinds-replay.md. Check the same counts on the next live campaign.

## Files

To be set when refined.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
