---
id: TASK-195
title: 'Flaky test: test_samples_mode_mean_spread fails ~1 in 3 runs'
status: Done
assignee: []
created_date: '2026-12-11T06:02:02Z'
updated_date: '2026-12-11T08:44:45Z'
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

## Reproduced in planning (coordinator, 2026-12-11)

`uv run pytest packages/lensgraph/tests/test_ai_lens.py -q -n0 -k "samples or abstain"`, 8 runs: 5 failed, always on the same line:

```
assert verdict.provenance.stance_samples == [-2, -2, -1, -2, -1]
E  assert [-2, -2, -1, -1, -2] == [-2, -2, -1, -2, -1]     (also [-2, -2, -2, -1, -1])
```

The multiset is always right (three -2, two -1), so mode, mean and spread pass. Only the order differs. The cause is in the test double, not in the code:
- `AILensNode._sample_many` runs the samples concurrently (`asyncio.gather`). `combine_samples` keeps gather order (sample order), as designed.
- `ScriptedModel` (`packages/lensgraph/tests/conftest.py`) hands out payload `i` to the i-th call it *receives*. Under concurrency, the order in which the samples reach the model is not sample order, so sample k may get any payload.
- If pydantic-ai's `FunctionModel` runs a sync function in a worker thread, `len(self.calls)` read and `self.calls.append` also race. Two calls could then get the same payload and the multiset would change too. Check this; it would make even the order-free assertions flaky.

Exposed in the same way: `test_claims_from_first_mode_sample`. It assumes the first mode sample got payload "first mode" (conviction high), but either of the two stance-2 payloads can land first. Not exposed: `test_samples_tie_toward_median`, `test_majority_abstain`, `test_minority_abstain_uses_ok_samples` (the ok stances are [1, 1] wherever the abstain lands), `test_tokens_summed`.

## Decisions taken in planning (coordinator)

- Which payload each sample gets is not a guarantee: the samples are independent and concurrent by design (design/core/ai-nodes.md, Repeated sampling). So the assertions become order-independent; the code does not change. No retry, no forcing samples to run serially.
- `ScriptedModel` hands out payloads atomically, so each payload is used exactly once (up to the last, which repeats).

## Files

- Modify: `packages/lensgraph/tests/conftest.py` (`ScriptedModel`: take the payload index and record the call under a `threading.Lock`, if `FunctionModel` can call from threads; docstring says the order across concurrent calls is arbitrary)
- Modify: `packages/lensgraph/tests/test_ai_lens.py` (the repeated-sampling section only)

## Steps

1. Reproduce with a loop over the whole file (`-n0`), and note the failing assertion in the task notes (it should match the one above).
2. Check how pydantic-ai's `FunctionModel` calls a sync function (event loop or thread). If it uses a thread, add the lock. Either way, state the finding in the notes.
3. `test_samples_mode_mean_spread`: compare `sorted(stance_samples)` with `[-2, -2, -2, -1, -1]`.
4. `test_claims_from_first_mode_sample`: assert what is guaranteed. The verdict's stance is 2, and its claims and conviction come from the same stance-2 sample (`("first mode", "high")` or `("second mode", "low")`), never from the stance-1 sample. Rename it if "first" no longer describes the test.
5. Re-read the other sampling tests and confirm none depends on which sample got which payload.
6. 30 consecutive full-file runs (`-n0`) pass, and the file passes under xdist. Record the loop command and result in the notes. Then the full run (`uv run pytest -m ""`), ruff and pyright.

## Out of scope

Changing `_sample_many`, `combine_samples`, or the sampling design; adding retries or `flaky` markers.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Root cause identified and stated in the task notes
- [x] #2 test_samples_mode_mean_spread passes 30 consecutive full-file runs
- [x] #3 Sibling samples-mode tests checked for the same issue
- [x] #4 Sibling test_claims_from_first_mode_sample made order-independent
- [x] #5 ScriptedModel hands out each payload once even under concurrent calls
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_0040da6502c9, worktree task-195
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-195 summary

Worker: root cause was concurrent samples (asyncio.gather) with ScriptedModel giving payload i to the i-th call received, so sample order differed from payload order; FunctionModel also runs sync functions in a thread executor, so the index read and calls.append could race. ScriptedModel now takes the sample index and records calls under a threading.Lock. Repeated-sampling tests (tie_toward_median, majority_abstain, minority_abstain_uses_ok_samples, tokens_summed) made order-independent; test_samples_mode_mean_spread's claims check renamed to test_claims_come_from_one_mode_sample.

Checks: 30 consecutive -n0 runs of test_ai_lens.py all passed (107 each); xdist run passes; pytest -m '' 2617 passed; ruff and pyright clean.

Rounds: 1. Verdict: reviewer NO FINDINGS.

Open points:
- The failure was not reproduced before the fix; the 30-run loop is the evidence it is gone.

Landed 0497f65..0497f65 on main
<!-- SECTION:FINAL_SUMMARY:END -->
