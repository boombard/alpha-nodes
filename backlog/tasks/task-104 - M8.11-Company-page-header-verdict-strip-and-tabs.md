---
id: TASK-104
title: 'M8.11 Company page: header, verdict strip and tabs'
status: Done
assignee: []
created_date: '2026-12-05T14:30:23Z'
updated_date: '2026-12-07T00:28:48Z'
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
- [x] #1 The header shows attrs, profile facts, key metrics, data date and business summary, with the verdict strip
- [x] #2 Overview, Financials, Price, Verdicts & claims, Review and Data tabs render their sections
- [x] #3 Any non-ok section shows its status text and no empty table or chart
- [x] #4 A cite with an anchor switches tab and highlights the value
- [x] #5 Back, previous and next follow the campaign table's order with k of n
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
From TASK-103: orderedCompanyIds(table, state, finalStage) now takes a required third argument. Call it as orderedCompanyIds(table, state, finalStageOf(view)), both imported from pages/campaign/columns.ts, so Previous/Next matches the Companies grid order. See the TASK-103 As built note in documentation/design/frontend.md.

Worker: dispatch ctx_442f90f90a5b, worktree task-104

round 1 sent: 4 findings (head b5f00e1); coordinator authorised edits to RunCandidate.tsx and new company/shared.tsx to dedupe cards

round 2 sent: 1 finding (head e1c240b; duplicated doc comment)

round 3 sent (user feedback): real metric-gate reject fixture (head 407ee9f); coordinator browser check to follow

round 4 sent (user feedback after browser check): empty P/E and EY charts, duplicate header attrs, raw fact labels, double caption (head 92df9c0)

round 5 sent: 2 findings (head cf40d26; listing_country dropped, glossary label helper)

round 6 sent: 1 nit (head f833002; trailing blank line)

round 7 sent (user feedback): compact header on non-Overview tabs (head 9b200ce)

round 7 addendum sent (user annotations): hide unused metrics, expandable summary, verdict strip reorganised, realistic fake review in m7_replay

round 8 sent (user): lens row divider nit (head 572c035); user approved landing after it
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-104 review summary

Worker summary: company page (CompanyPage, Header, VerdictStrip, six tabs: Overview, Financials, Price, Verdicts, Review, Data) with status text for every non-ok section, anchored cites that switch tab and highlight the value, and Back/Previous/Next following the campaign table's sorted, filtered order ("k of n"). LLM text rendered as text only. Three fixtures from the real builder: company-accepted (BP.L), company-price-reject (ASML.AS), company-metric-reject (VOD.L). Bundle rebuilt. frontend.md has an "As built (TASK-104)" note.

Commits: b5f00e1 (feature), e1c240b (round 1), 407ee9f (round 2), 92df9c0 (round 3), cf40d26 (round 4), f833002 (round 5), 9b200ce (round 6), dcb05a8 + 572c035 (round 7 + user annotations), 10d795c (round 8). Checks: pytest 1981 passed, ruff and pyright clean, vitest 138 passed, typecheck and eslint clean.

Rounds: 8.
- Round 1 (4): duplicated/drifted cards -> shared src/pages/shared/cards.tsx; highlight never cleared; missing tests; detached "show in" buttons. Fixed.
- Round 2 (1): duplicated doc comment. Fixed.
- Round 3 (user): real metric-gate reject fixture (VOD.L) replaces the hand-edited case. The real shape differed (price_behaviour not run at stage[0]); test fixed to match, UI unchanged.
- Round 4 (user, after coordinator browser check over the replayed finance store): empty P/E and earnings-yield charts now show "not enough values to draw a line (n of m periods have one)"; header attributes shown once; price/valuation fact labels from glossary entry names (server-side, alpha_nodes only); single units caption on Financials. Fixed.
- Round 5 (2): listing_country wrongly dropped (kept now; profile country labelled "Company country"); glossary label mapping moved to field_names() in web/views/glossary.py. Fixed.
- Round 6 (1): trailing blank line. Fixed.
- Round 7 (user): full header on Overview only, compact header (name, ticker, exchange, currencies) on other tabs; key metrics no stage uses are hidden; business summary clamped with Show more/less (over 240 chars); verdict strip reorganised into headline (outcome chip + sentence, rule named once), one row per lens, and two facts (overall stance, review flags); scripted reviewer in tests/m7_replay.py returns a realistic cited summary/fit/gap. Review: NO FINDINGS. Browser re-checked (BP.L overview and review, ASML.AS financials), no console errors.
- Round 8 (user): lens-row divider spans the full row; stray blank line in frontend.md removed. Browser-checked.

Verdict: approve. Browser-checked BP.L (overview, financials, price, verdicts) and ASML.AS (overview, financials); no console errors.

Outside the original Files list (coordinator-authorised): src/pages/RunCandidate.tsx, src/pages/shared/cards.tsx, src/pages/company/shared.tsx, fixtures/company-metric-reject.json, web/finance/{company,price,statements}.py, web/views/{__init__,glossary}.py, tests/web/{test_finance_company,test_views_run}.py, documentation/design/frontend.md.

Open points / rulings:
1. "Not fetched yet (<lenses or stage> at <stage>)" text for not_fetched sections of a not-yet-rejected company (lens list omitted when empty); documented and tested.
2. Overview is the default tab with no path segment; overview# anchors highlight key metrics in the header.
3. Campaign view fetched once with useJson for finalStageOf; won't pick up a later change of the campaign's final stage.
4. Highlight clears after 4 s (HIGHLIGHT_MS) or on leaving the tab.
5. Fact labels: glossary entry name when the entry covers exactly one field, else the field humanised with P/E, MA, FX abbreviations.
6. Layout: resolved in round 7 (compact header off Overview).
9. Lens rows in the verdict strip show lens ids (price_behaviour), since the view carries no display names.
10. Summary toggle uses a 240-char threshold, so a long summary that fits in 3 lines on a wide screen shows a no-op "Show more" (harmless).
11. Follow-up TASK-118 covers the thin P/E and earnings-yield series.
7. BP.L's P/E is null for all 4 fiscal years and earnings yield has 1 of 4 points; the page now says so instead of drawing empty charts. Whether the valuation data itself should have more points is outside this task.
8. Tests were written after the implementation (not TDD).

Landed 30d884f..30d884f on main
<!-- SECTION:FINAL_SUMMARY:END -->
