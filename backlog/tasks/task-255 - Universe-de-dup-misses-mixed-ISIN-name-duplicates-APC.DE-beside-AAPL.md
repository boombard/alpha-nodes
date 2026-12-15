---
id: TASK-255
title: Universe de-dup misses mixed ISIN/name duplicates (APC.DE beside AAPL)
status: Done
assignee: []
created_date: '2026-12-15T00:04:39Z'
updated_date: '2026-12-15T02:31:33Z'
labels:
  - universe
  - bug
dependencies: []
priority: high
ordinal: 228000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Problem

The live campaign `campaign-9b692f76a07c` accepted APC.DE (Apple's Xetra line) beside AAPL in the screen, and put it in
the portfolio at 2.7% under Western Europe. Both universe guards (design/finance/universe.md, rules 4 and 5) missed it:

- **De-dup (rule 5).** `universe._group_key` keys a listing by ISIN when the profile has one, else by normalised name.
  AAPL has an ISIN, APC.DE has none, so they land in different groups and both survive `dedupe_listings`.
- **Secondary lines (rule 4).** `primary_listing` is only filled by the primary-listing lookup, which runs only for
  sector-less profiles. APC.DE has a sector, so its `primary_listing` stays null.

ADRs have the same gap even with ISINs: a US depositary receipt has a different ISIN from the home share.

## Scope found (2026-12-15, 1054 snapshot members)

Seven companies are listed twice: AAPL/APC.DE, ASML/ASML.AS, BBVA/BVA.L, ING/INGA.AS, IHG/IHG.L, REL.L/REN.AS,
SPCX/0SPC.L. In the live campaign ASML and ASML.AS were both accepted (two slots for one company).

## Proposed fix

Group listings that share either an ISIN or a normalised name (union-find over both keys), then apply the home-listing
rule as now. Every merge is already recorded as an exclusion in the snapshot, so a wrong merge (two companies with the
same normalised name) stays visible.

## Files

- Modify: `packages/alpha_nodes/src/alpha_nodes/universe.py`, `packages/alpha_nodes/tests/test_universe.py`, `documentation/design/finance/universe.md` (rule 5)

## Interfaces

- Consumes: nothing new.
- Produces: `dedupe_listings(listings: pd.DataFrame) -> tuple[pd.DataFrame, list[Exclusion]]`, signature and output
  contract unchanged (kept rows sorted by symbol, `Exclusion(reason="duplicate_of <symbol>")`, sorted by id). Only the
  grouping changes.

## Steps

1. TDD, in `test_universe.py` beside the existing `test_dedupe_*` tests, using the `_listings` helper:
   - `test_dedupe_merges_isin_and_isinless_listing_by_name`: AAPL (name "Apple Inc.", ISIN US0378331005, XNAS,
     company_country US) and APC.DE (name "Apple Inc", no ISIN, XETR, company_country US): kept == ["AAPL"],
     dropped == [("APC.DE", "duplicate_of AAPL")].
   - `test_dedupe_merges_adr_with_home_listing_by_name`: ASML (name "ASML Holding N.V.", ISIN USN070592100, XNAS,
     company_country NL) and ASML.AS (same name, ISIN NL0010273215, XAMS, company_country NL): kept == ["ASML.AS"].
   - `test_dedupe_different_isins_and_names_stay_apart`: two listings with different ISINs and different names: both kept,
     no exclusions.
   - `test_dedupe_groups_transitively`: A (ISIN I1, name N1), B (ISIN I1, name N2), C (no ISIN, name N2): one group of
     three, the home-listing rule picks one.
   Run them and see them fail (all but the "stay apart" one).
2. Replace the single-key grouping with a union-find (or connected components) over the keys each row has: its valid
   ISIN and its non-empty normalised name. A row with neither stays alone (as `("symbol", ...)` does today). Keep the
   home-listing choice, liquidity tie-break and symbol tie-break exactly as they are. Keep `_group_key` only if still
   used; otherwise remove it. Docstrings of `dedupe_listings` and any helper state the union rule.
3. All existing `test_dedupe_*` tests and `test_top_n_by_mcap_applies_after_floors_and_dedupe` still pass unchanged.
4. Update design/finance/universe.md rule 5: listings group when they share a valid ISIN **or** a normalised name
   (transitively); say why (an ISIN-less secondary line and ADRs with their own ISIN), and that a wrong name merge stays
   visible as a `duplicate_of` exclusion in the snapshot.
5. `uv run ruff check`, `uv run pyright`, `uv run pytest -m ""`.

## Out of scope

- Rule 4 (`primary_listing` lookup for profiles with a sector): not changed here.
- Re-running the live campaign: the coordinator/user does that after landing (live LLM, costs money); the worker
  never runs a live campaign.
- Any manual alias or exception list for name collisions.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 dedupe_listings groups listings that share an ISIN or a normalised name, including a listing with an ISIN and one without
- [x] #2 Test: AAPL (ISIN, XNAS, US) and APC.DE (no ISIN, XETR) keep only AAPL; ASML (US ADR) and ASML.AS keep ASML.AS
- [x] #3 Test: two listings with different ISINs and different names stay apart
- [x] #4 design/finance/universe.md rule 5 states the union grouping
- [x] #5 Full suite passes (uv run pytest -m ""); re-running the live campaign is left to the coordinator after landing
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
Worker: dispatch ctx_6deb5dc7b283, worktree task-255
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-255 summary

Worker (Sonnet): `dedupe_listings` now groups listings that share a valid ISIN or a normalised name, transitively (union-find in `_group_listings`, keys from `_group_keys`; `_group_key` removed). The home-listing rule, liquidity and symbol tie-breaks are unchanged. Four new tests: AAPL/APC.DE, ASML ADR/ASML.AS, different ISINs and names stay apart, transitive group. design/finance/universe.md rule 5 rewritten. Full suite 3292 passed, 3 skipped; ruff and pyright clean.

Rounds: 1. Verdict: no findings (review subagent plus a coordinator read of the source and doc diff).

Open points:
- Not done by design: the live campaign re-run that should drop APC.DE (and the second ASML) from the screen. Run after landing; until then, hold the APC.DE buy.
- A same-name collision between two different companies would now merge them; it shows as a `duplicate_of` exclusion in the snapshot. Worth a glance at the exclusions of the re-run.

Landed 41c0e59..41c0e59 on main
<!-- SECTION:FINAL_SUMMARY:END -->
