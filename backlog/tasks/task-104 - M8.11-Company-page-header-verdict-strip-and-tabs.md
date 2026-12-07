---
id: TASK-104
title: 'M8.11 Company page: header, verdict strip and tabs'
status: In Review
assignee: []
created_date: '2026-12-05T14:30:23Z'
updated_date: '2026-12-07T00:11:47Z'
labels:
  - finance
milestone: m-8
dependencies:
  - TASK-103
  - TASK-99
references:
  - documentation/design/frontend.md
type: feature
ordinal: 100000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The Company page: a header (name, ticker, venue, country, sector, currencies, key metrics, data date, business summary) with a verdict strip, and tabs Overview, Financials, Price, Verdicts & claims, Review and Data. Every section shows its status ("not fetched at this stage", "failed", "unavailable") instead of a blank. Claims drill down to the cited number on whichever tab shows it, and back / previous / next walk the campaign table's current order. Spec: `documentation/design/frontend.md`, Goals 3; Anti-goals; Views (`CompanyView`); milestone M8.

**Design rules:**
- Route `#/campaigns/<id>/company/<candidate>/<tab>` with the campaign table's list state in the query. "Back to campaign" returns to the companies tab with that state; previous / next and "12 of 87" use `orderedCompanyIds` (TASK-103) over the campaign table (fetched once, live).
- **Section status text** (one helper, `statusText(status, verdict)`): `not_fetched` -> "Not fetched at this stage (rejected at <stopped_at>, <stage's lenses or nodes>)" when the company was stopped earlier, else "Not fetched (no stage of this campaign uses it)"; `failed` -> "Failed: <error>"; `unavailable` -> "Unavailable: <reason>". A section with any state but `ok` renders the text and no empty table or chart.
- **Header:** snapshot attrs and profile facts; business summary as plain text; profile `unavailable` shows its reason next to the attrs. Verdict strip: outcome chip, stopping stage and rule, overall stance, one chip per lens (stance and confidence, or "not run (stage k)"), review flag count.
- **Financials:** a statement table (line items x fiscal years), currency and scale in the caption, provider and period ends; caveat markers on cells with a tooltip listing the caveats; each line has an anchor id (`financials-<key>`).
- **Price:** the price and total-return charts (`LineChartView`), facts with anchors; the valuation block or its status; valuation history charts.
- **Verdicts & claims:** the carried claim / flag cards; a cite chip opens the cited value dialog (carried) and, when `anchors` names another tab, a "show in <tab>" action that switches tab and scrolls to and highlights the anchor.
- **Review:** the carried review card. **Data:** per dataset provider, rows, latest known date, suspect rows table, FX notes.
- Live: `useLiveView` on the company view (refetched on the campaign's change notices), so a company whose run finishes fills in.

## Files
- Create:
  - `packages/alpha-nodes-ui/src/pages/company/`: `CompanyPage.tsx`, `Header.tsx`, `VerdictStrip.tsx`, `Overview.tsx`, `Financials.tsx`, `Price.tsx`, `Verdicts.tsx`, `Review.tsx`, `Data.tsx`, `status.ts`
  - `packages/alpha-nodes-ui/tests/unit/pages/company.test.tsx`
  - `packages/alpha-nodes-ui/fixtures/{company-accepted,company-price-reject}.json`
- Modify:
  - `packages/alpha-nodes-ui/src/App.tsx`, `src/router.ts` (company route), `src/pages/campaign/Companies.tsx` (rows link to the company page)
  - `packages/alpha_nodes/tests/web/make_ui_fixtures.py`, `test_ui_fixtures.py` (company fixtures from the finance store)
  - `packages/alpha_nodes/src/alpha_nodes/web/app/index.html`, `BUILD_INFO.json` (rebuilt)

## Interfaces
Consumes: `CompanyView` and section models (TASK-95) built by `build_company_view` (TASK-99); `orderedCompanyIds`, `campaignHref`, `companyHref` (TASK-103); `CitedValue`, `Cites`, `Facts`, `DataTable`, `LineChartView`, `useLiveView` (TASK-102).

Produces:
```ts
// src/pages/company/status.ts
export function statusText(status: SectionStatus, verdict: VerdictStrip): string | null   // null when ok
// src/router.ts
export function companyHref(campaignId: string, candidate: string, list?: ListState, tab?: CompanyTab): string   // extends TASK-103's
```

## Steps
- [ ] Write the failing tests (vitest, fixtures):
  - accepted fixture: header shows name, venue, currencies and business summary; financials table has one row per line and one column per period with display strings; price charts render; verdicts show claims; review shown
  - price-reject fixture: Price tab filled; Financials shows "Not fetched at this stage (rejected at stage[0], …)" and no table; quality_value chip "not run (stage[2])"; pre-gate (metric_gate) reject fixture: Financials filled, verdict strip shows the stopping stage stage[1] and rule metric_gate, both AI lens chips "not run (stage[2])"
  - a cite chip with an anchor on Financials switches to Financials and highlights `financials-<key>`
  - previous / next follow `orderedCompanyIds` for a sorted, filtered list state; "k of n" correct; back keeps the list state
  - profile `unavailable` shows its reason; LLM text never rendered as HTML (safety test covers the new files)
- [ ] Run `pnpm -C packages/alpha-nodes-ui test`. Expected: FAIL.
- [ ] Implement; regenerate fixtures; `pnpm bundle`; commit the bundle.
- [ ] Run `pnpm -C packages/alpha-nodes-ui test`, `typecheck`, `uv run pytest -q`, ruff, pyright. Expected: PASS. Check an accepted and a price-gate-rejected company in a browser.
- [ ] Commit: `feat(alpha-nodes-ui): company page (TASK-<n>)`.

Out of scope: glossary links and tooltips (TASK-105), cross-campaign company search (non-goal), a benchmark overlay.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The header shows attrs, profile facts, key metrics, data date and business summary, with the verdict strip
- [ ] #2 Overview, Financials, Price, Verdicts & claims, Review and Data tabs render their sections
- [ ] #3 Any non-ok section shows its status text and no empty table or chart
- [ ] #4 A cite with an anchor switches tab and highlights the value
- [ ] #5 Back, previous and next follow the campaign table's order with k of n
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
From TASK-103: orderedCompanyIds(table, state, finalStage) now takes a required third argument. Call it as orderedCompanyIds(table, state, finalStageOf(view)), both imported from pages/campaign/columns.ts, so Previous/Next matches the Companies grid order. See the TASK-103 As built note in documentation/design/frontend.md.

Worker: dispatch ctx_442f90f90a5b, worktree task-104

round 1 sent: 4 findings (head b5f00e1); coordinator authorised edits to RunCandidate.tsx and new company/shared.tsx to dedupe cards

round 2 sent: 1 finding (head e1c240b; duplicated doc comment)

round 3 sent (user feedback): real metric-gate reject fixture (head 407ee9f); coordinator browser check to follow

round 4 sent (user feedback after browser check): empty P/E and EY charts, duplicate header attrs, raw fact labels, double caption (head 92df9c0)

round 5 sent: 2 findings (head cf40d26; listing_country dropped, glossary label helper)

round 6 sent: 1 nit (head f833002; trailing blank line)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-104 review summary

Worker summary: company page (CompanyPage, Header, VerdictStrip, six tabs: Overview, Financials, Price, Verdicts, Review, Data) with status text for every non-ok section, anchored cites that switch tab and highlight the value, and Back/Previous/Next following the campaign table's sorted, filtered order ("k of n"). LLM text rendered as text only. Two fixtures (accepted, price-reject) from the Python fixture builder; bundle rebuilt. frontend.md has an "As built (TASK-104)" note.

Commits: b5f00e1 (feature), e1c240b (round 1 fixes), 407ee9f (round 2 nit). Checks: vitest 127 passed, typecheck/eslint clean, pytest 1978 passed, ruff and pyright clean.

Rounds: 3.
- Round 1 (4 findings): duplicated/drifted lens, flag and review cards; highlight never cleared and re-scrolled on every refetch; missing tests (filtered prev/next, "Not fetched yet", scrollIntoView); detached "show in" buttons. All fixed.
- Round 2 (1 finding): duplicated doc comment. Fixed.
- Round 3: one-line comment deletion only; closed without a further review pass.

Verdict: approve.

Outside the Files list (coordinator-authorised in round 1): src/pages/RunCandidate.tsx (now uses the shared cards), new src/pages/shared/cards.tsx (VerdictCard, FlagItem, ReviewCard, StatusChip), new src/pages/company/shared.tsx (Gate, Anchored). Also frontend.md (doc update).

Open points / rulings:
1. The metric_gate reject case is built in the test by editing the accepted fixture, not a real builder output; only exercises the verdict strip. A real fixture could come later.
2. "Not fetched yet (<lenses or stage> at <stage>)" text for not_fetched sections of a not-yet-rejected company was the worker's choice (lens list omitted when empty); documented and tested.
3. Overview is the default tab with no path segment; overview# anchors highlight key metrics in the header.
4. Financial statement uses a plain MUI table so rows carry ids.
5. Campaign view is fetched once with useJson for finalStageOf; it won't pick up a later change to the campaign's final stage.
6. Highlight clears after 4s (HIGHLIGHT_MS) or on leaving the tab.
7. Not checked in a real browser (no served store in the worker's worktree): look at an accepted and a price-rejected company with `alpha-nodes serve`.
8. Tests were written after the implementation (not TDD).
<!-- SECTION:FINAL_SUMMARY:END -->
