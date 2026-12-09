---
id: TASK-83
title: Mark fundamentals fields with less history than their reported window
status: Done
assignee: []
created_date: '2026-11-30T09:37:53Z'
updated_date: '2026-11-30T10:39:08Z'
labels:
  - finance
dependencies: []
priority: medium
ordinal: 83000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Found with `--dump-prompts` on run 20261130T092354-282dd8 (AAPL, `quality_value`, 2026-11-30). `capital_returns` says `periods: 10` (2017 to 2026), but `roic_pretax_mean`/`_min` came from 2 periods (the only ones with debt and cash). The prompt and the glossary tell the model to read `periods` as the history behind the fields, so it trusts a two-point ROIC as a ten-year record.

Cause: `Profitability` and `CapitalReturns` (`nodes/fundamental_calcs.py`) compute each field over the periods where its own inputs exist, then report the **widest** of those windows (`_widest`). A field over fewer periods is not marked. `field_periods` covers only fields taken from an older period, not fields with less history.

TASK-81 fixes AAPL's case, but the mismatch stays wherever fields really differ in history (for example banks, or yfinance's ~4 years against EDGAR items).

Fix (recommended): add a per-field history marker when a field used fewer periods than the reported window, for example `field_depth: {"roic_pretax_mean": 2, ...}` next to `field_periods`, rendered in the prompt and described in the `period-window` glossary entry with a prompt note ("weigh such fields as thin history"). Alternatives: report the narrowest window, or None any stat with too few periods (`std` already needs 3). Ask before implementing, since it changes the result contracts and the glossary.

**Also in scope: incremental ROIC blow-up.** In the TASK-81 live run (20261130T095623-0949c6) AAPL's `incremental_roic_pretax` was **1222%**. `kernels/fundamentals.py` `incremental_return` divides the change in operating income by the change in invested capital and only returns nan when capital did not grow (change <= 0). Apple's buybacks keep invested capital nearly flat, so a small positive change gives a huge ratio that the AI lens sees as fact. Fix (recommend in the same `ask`): nan when the capital change is below a minimum share of starting capital (a named constant in `conventions.py`, e.g. 10%), documented in the glossary entry for incremental ROIC. Alternative: keep the value and mark it like a thin-history field.

## Files
- Modify: `packages/alpha_nodes/src/alpha_nodes/nodes/fundamental_calcs.py` (`_widest` callers), `metrics.py` (result contracts), `glossary/period-window.md`
- Modify: lens prompts only if they need a line (`prompts/quality_value*.md.j2`, `price_vs_fundamentals.md.j2`)
- Modify: `documentation/design/finance/fundamentals.md` (Fundamentals calcs: reported window)
- Modify: `packages/alpha_nodes/src/alpha_nodes/kernels/fundamentals.py` (`incremental_return`), `conventions.py` (minimum capital change), the incremental-ROIC glossary entry
- Test: `packages/alpha_nodes/tests/test_kernels_fundamentals.py`
- Test: `packages/alpha_nodes/tests/test_fundamental_calcs.py`, `test_glossary_finance.py`, `test_quality_value_lens.py`

## Steps
- [ ] `ask` with the recommended shape. Wait.
- [ ] Failing tests: `test_capital_returns_marks_roic_with_fewer_periods`, `test_profitability_marks_roe_with_fewer_periods`, `test_no_marker_when_all_fields_share_the_window`.
- [ ] Run. Expected: FAIL.
- [ ] Implement. Run `uv run pytest -q`, `uv run ruff check`, `uv run pyright`. Expected: PASS. Commit: `fix(alpha_nodes): mark fields with less history than their window (TASK-83)`.

Expected side effect: contracts and prompts change, so the calcs and AI lenses miss the cache once.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A Profitability or CapitalReturns field computed over fewer periods than the reported window says so in its result and in the prompt
- [x] #2 The period-window glossary entry describes the marker
- [x] #3 incremental_roic_pretax is not reported (or is marked) when invested capital barely changed, per the ruling; AAPL no longer shows ~1222%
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
Worker: dispatch ctx_69171b3c5e55, worktree task-83

Ruling (user, 2026-11-30): field_depth on PeriodWindow (fields with fewer periods than the reported window; prompt line 'weigh as thin history'); incremental_return nan below MIN_INCREMENTAL_CAPITAL_SHARE=0.10 of starting capital. conventions.py and glossary/incremental-roic.md approved outside Files. Live debug_ai dump check approved (dev/Haiku).

Worker done 4551df4 (ask timed out; built the approved shape). Round 1 sent (follow-up dispatch ctx_4e2a974389c8): live debug_ai dump check for AC #3, loss_years int round-trip, blank line in metrics.py. test_metrics.py accepted outside Files.

Ruling (user): incremental_return also nan when capital_start <= 0 (round 2 sent); incremental ROIC never in field_depth and unit-test-only marker check accepted.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker: field_depth on PeriodWindow (field -> periods used; only Profitability/CapitalReturns fields with a value and fewer periods than the reported window; validated: model fields, 0 <= depth < periods); incremental ROIC never marked (two end points by design). period-window + incremental-roic glossary entries, finance.md and the 3 lens prompts updated. incremental_return nan when the base's invested capital is <= 0 or capital grew by less than MIN_INCREMENTAL_CAPITAL_SHARE (0.10, conventions.py) of its start. pytest 1343 passed, ruff and pyright clean.
Live check: run 20261130T103358-76f9a1 (dev/Haiku, runs/debug_ai.yaml): AAPL incremental_roic_pretax null (was ~1222%); AAPL field_depth {} everywhere (all fields on 10 periods since TASK-81), so the marker is proven by unit tests only (accepted by the user).
Review: 2 rounds. Round 1: live check, loss_years int round-trip, validator blank line. Round 2 (user ruling): nan when base capital <= 0. All resolved. test_metrics.py edited outside Files (dump-exclusion set), accepted.
Verdict: approve. Commits 4551df4, 8c72a23, 5202b46: squash on landing. Open points: none.

Landed 3b239d6..15cc6dc on main (squashed to 15cc6dc).
<!-- SECTION:FINAL_SUMMARY:END -->
