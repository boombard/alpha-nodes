---
id: TASK-195
title: 'Flaky test: test_samples_mode_mean_spread fails ~1 in 3 runs'
status: To Do
assignee: []
created_date: '2026-12-11T06:02:02Z'
labels:
  - tests
  - flaky
dependencies: []
priority: medium
ordinal: 191000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
`packages/lensgraph/tests/test_ai_lens.py::test_samples_mode_mean_spread` fails intermittently. It passes when run alone, but fails in about 1 run in 3 when its whole file runs. It also failed once in 4 runs on main without any branch changes. It showed up when TASK-193 was landed on 2026-12-11: the first `OPS land` failed on it and a rerun passed.

Suspected cause, not verified: the 5 samples are run concurrently, so the scripted answers (-2, -2, -1, -2, -1) can be consumed in a nondeterministic order. The mode, mean and spread don't depend on order, but `provenance.stance_samples == [-2, -2, -1, -2, -1]` does. The scripted profile might also leak state between tests under xdist.

Task: reproduce it, for example with `uv run pytest packages/lensgraph/tests/test_ai_lens.py -n0 -p no:randomly --count` or a loop, and note the failing assertion. Then fix the root cause:
- Make the order deterministic in the code, if the order of stance_samples is meant to match sample order.
- Otherwise make the assertion order-independent, if order is not a guarantee.

Don't just add a retry. Check the sibling samples tests (`test_samples_tie_toward_median`, `test_majority_abstain`, `test_minority_abstain_uses_ok_samples`) for the same issue.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Root cause identified and stated in the task notes
- [ ] #2 test_samples_mode_mean_spread passes 30 consecutive full-file runs
- [ ] #3 Sibling samples-mode tests checked for the same issue
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
