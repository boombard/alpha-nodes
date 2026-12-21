---
id: TASK-269
title: 'yfinance fundamentals: reject periods with negative revenue (negative_revenue)'
status: Done
assignee: []
created_date: '2026-12-16T01:12:30Z'
updated_date: '2026-12-21T03:21:04Z'
labels:
  - fundamentals
  - providers
  - bug
milestone: m-18
dependencies: []
priority: high
ordinal: 254000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Problem

yfinance reports negative `Total Revenue` / `Operating Revenue` for some years of investment trusts, insurers and
holding companies (investment losses booked as revenue). `quality_value` then scores nonsense: in the 2026-12-15 live
run LGEN.L, STJ.L, QLT.L, MNG.L, TRIG.L, IPO.L, SUPR.L, YCA.L and EXO.AS got `accounting_concern` for negative revenue
and stances of -2 to 0 (documentation/research/quality-value-claims-audit.md). Revenue below zero is not a company
reading we can use: margins, revenue growth and capex intensity built on it are meaningless.

## Fix

A yfinance fundamentals period with `revenue < 0` becomes a `rejected` row with reason `negative_revenue`, like
`sparse_period`: kept on record, hidden from default reads, listed in `skipped_periods` so a lens sees the gap
(design/finance/fundamentals.md, Stale and rejected periods). A name left with fewer than 3 periods then abstains in
`quality_value` (critical input depth), which is the intended outcome. Revenue of exactly 0 or null is unchanged.

## Files

- Modify: `packages/alpha_nodes/src/alpha_nodes/providers/yfinance/fundamentals.py` (`normalise_fundamentals`, its
  docstring, `FUNDAMENTALS_NORMALISER_VERSION` "2" -> "3")
- Test: `packages/alpha_nodes/tests/test_yf_fundamentals.py`
- Modify: `documentation/design/finance/fundamentals.md` (Checks on `fundamentals` rows),
  `documentation/design/finance/providers.md` (yfinance quirk table row), `documentation/operations.md` (renormalise
  note: after landing run `lensgraph sources renormalise fundamentals yfinance --config runs/mvp.yaml`)

## Interfaces

- Consumes: nothing new.
- Produces: `normalise_fundamentals(payload) -> pd.DataFrame`, unchanged signature; new quality reason string
  `"negative_revenue"` (row quality `rejected`).

## Steps

1. TDD in `test_yf_fundamentals.py`, using the existing payload helpers:
   - `test_negative_revenue_period_is_rejected`: one of four periods has `Total Revenue` -150: that row is `rejected`
     with `negative_revenue` in `quality_reasons`; the other rows keep their quality.
   - `test_zero_and_missing_revenue_are_not_rejected`.
   - `test_negative_revenue_reason_adds_to_other_reasons`: a period with both a balance mismatch and negative revenue is
     `rejected` with both reasons.
   Run them and see them fail.
2. Add the check beside `balance_mismatch` in the per-row loop; make `quality` treat `negative_revenue` as rejecting
   (as `sparse_period` does). Add a module constant for the reason string if the existing ones are constants. Bump the
   normaliser version; update the docstring's Checks sentence.
3. Update the three docs (one sentence each). The provider-neutral contract does not change; this is a yfinance quirk
   handled in the adapter (EDGAR is out of scope).
4. `uv run ruff check`, `uv run pyright`, `uv run pytest -m ""`.

## Out of scope

- EDGAR (`companyfacts.py`): no negative-revenue case seen.
- Whether `quality_value` should abstain on Asset Management and other Financials industries (open user decision,
  see the research note, Financial-sector leak).
- Running the renormalise on the shared store and re-running the live campaign (operator, after landing).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A yfinance period with revenue below 0 is a `rejected` row with reason `negative_revenue`; zero or null revenue is not
- [x] #2 `FUNDAMENTALS_NORMALISER_VERSION` is "3" and operations.md names the renormalise command
- [x] #3 fundamentals.md and providers.md describe the check
- [x] #4 Full suite passes (`uv run pytest -m ""`)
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
Worker: dispatch ctx_fe1e10b4f154, worktree task-269

round 1 sent: 2 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-269: the yfinance fundamentals normaliser now rejects periods with negative revenue (quality reason negative_revenue, held in a _REJECTING_REASONS frozenset). Zero and missing revenue are not rejected. The normaliser version is bumped to "3", operations.md names the renormalise command, and fundamentals.md and providers.md are updated.

Worker summary: all 4 ACs met. New tests cover negative revenue (rejected), zero or missing revenue (kept) and the negative_revenue reason combined with other reasons. Full suite 3499 passed, 3 skipped, after the round-1 fix; ruff and pyright clean.

Rounds: 2. Round 1 found that the full suite hadn't been re-run and a docstring needed re-wrapping; both were fixed. The round-2 delta was re-wrapping only.

Verdict: approve.

Open points (deferred rulings):
- One-character edit outside the Files list: the normaliser version pin in test_yf_provider.py changed from "2" to "3". This was needed.
- The tests use a three-period synthetic payload where the task said four. The AC intent holds.
- The tests were not run red first (a TDD process lapse); coverage is adequate.
- Operator step: stored fundamentals need the renormalise command (operations.md) before negative-revenue periods disappear from existing data.

Landed 7897dfbe..7897dfbe on main
<!-- SECTION:FINAL_SUMMARY:END -->
