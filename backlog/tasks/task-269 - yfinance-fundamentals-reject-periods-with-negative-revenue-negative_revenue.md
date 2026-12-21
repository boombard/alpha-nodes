---
id: TASK-269
title: 'yfinance fundamentals: reject periods with negative revenue (negative_revenue)'
status: In Progress
assignee: []
created_date: '2026-12-16T01:12:30Z'
updated_date: '2026-12-21T02:24:03Z'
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
- [ ] #1 A yfinance period with revenue below 0 is a `rejected` row with reason `negative_revenue`; zero or null revenue is not
- [ ] #2 `FUNDAMENTALS_NORMALISER_VERSION` is "3" and operations.md names the renormalise command
- [ ] #3 fundamentals.md and providers.md describe the check
- [ ] #4 Full suite passes (`uv run pytest -m ""`)
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_fe1e10b4f154, worktree task-269

round 1 sent: 2 findings
<!-- SECTION:NOTES:END -->
