---
id: TASK-105
title: 'M8.12 Glossary in the app: page, term links and per-campaign snapshots'
status: In Progress
assignee: []
created_date: '2026-12-05T14:30:24Z'
updated_date: '2026-12-07T00:37:20Z'
labels:
  - finance
milestone: m-8
dependencies:
  - TASK-104
  - TASK-100
references:
  - documentation/design/frontend.md
  - documentation/design/core.md
type: feature
ordinal: 101000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The glossary in the app (absorbs the archived sketch TASK-65): a Glossary page (grouped by category, searchable, KaTeX maths, draft / verified badge) and, wherever a metric is labelled, a link to its entry with the entry's summary on hover, resolved against the campaign's glossary snapshot. Spec: `documentation/design/frontend.md`, Goals 5; Views (Glossary); milestone M8; core.md Glossary.

**Design rules:**
- **Glossary page** `#/glossary` (current glossary, `/api/glossary`) and `#/campaigns/<id>/glossary` (that campaign's, `/api/campaigns/<id>/glossary`, with a note "current glossary (this campaign has no snapshot)" when `X-Glossary-Origin: current`). Entries grouped by `category`, search over name, abbreviations and aliases, a status badge, sections rendered as Markdown with KaTeX maths (`react-markdown` + `remark-math` + `rehype-katex`, no raw HTML: `skipHtml`), relative `<id>.md` links rewritten to the glossary route, `#/…/glossary/<term>` scrolls to and highlights the entry.
- **Term links:** one generic component `TermLabel({label, term})`: the label, linked to the entry and with the entry's `summary` as a tooltip when `term` resolves in the glossary in scope; plain text otherwise. Used on: campaign table headers (`Column.term`), company facts and statement lines (`Fact.term`, `StatementLine.term`), cited-value fields and table columns (`CitedView.terms`).
- Glossary in scope: on campaign and company pages, the campaign's (snapshot or current); on run pages, the run's sidecar snapshot if the run has one (add `GET /api/runs/{run_id}/glossary` mirroring the campaign route), else current.
- Glossary components and the glossary store live in `src/generic/glossary/` (generic: they read `GlossaryExport` only).

## Files
- Create:
  - `packages/alpha-nodes-ui/src/generic/glossary/`: `GlossaryProvider.tsx` (fetch + context by scope), `TermLabel.tsx`, `EntryView.tsx`, `markdown.tsx`
  - `packages/alpha-nodes-ui/src/pages/Glossary.tsx`
  - `packages/alpha-nodes-ui/tests/unit/glossary/{glossaryPage,termLabel,markdown}.test.tsx`, `packages/alpha-nodes-ui/fixtures/glossary.json`
- Modify:
  - `packages/alpha-nodes-ui/package.json`, `pnpm-lock.yaml` (react-markdown, remark-math, rehype-katex, katex)
  - `packages/alpha-nodes-ui/src/App.tsx`, `src/router.ts` (glossary routes; app bar link)
  - `packages/alpha-nodes-ui/src/pages/campaign/Companies.tsx`, `src/pages/company/{Header,Financials,Price}.tsx`, `src/generic/components/{CitedValue,Facts,DataTable}.tsx` (use `TermLabel`)
  - `packages/alpha_nodes/src/alpha_nodes/web/routes.py` (`RUN_GLOSSARY`), `web/server/generic.py` (its handler), `packages/alpha_nodes/tests/web/test_server.py` (its test), `packages/alpha-nodes-ui/fixtures/routes.json`, `src/generic/data/routes.ts`
  - `packages/alpha_nodes/tests/web/make_ui_fixtures.py`, `test_ui_fixtures.py` (glossary fixture: the finance glossary export)
  - `packages/alpha_nodes/src/alpha_nodes/web/app/index.html`, `BUILD_INFO.json` (rebuilt)
  - `documentation/design/core.md` (Glossary: the browser view now lives in the finance app)

## Interfaces
Consumes: `GlossaryExport`; glossary routes and `read_glossary_snapshot` (TASK-100); `Column.term`, `Fact.term`, `StatementLine.term`, `CitedView.terms` (TASK-95); company and campaign pages (TASK-103, TASK-104).

Produces:
```ts
export function GlossaryProvider(props: { scope: { campaignId?: string; runId?: string }; children: ReactNode }): JSX.Element
export function useGlossary(): { entries: Map<string, GlossaryEntry>; origin: "snapshot" | "current" }
export function TermLabel(props: { label: string; term: string | null | undefined }): JSX.Element
export function glossaryHref(term?: string, campaignId?: string): string
```
```python
RUN_GLOSSARY = "/api/runs/{run_id}/glossary"
```

## Steps
- [ ] Write the failing tests:
  - vitest: glossary page groups by category and filters by search over abbreviations and aliases; a draft entry shows its badge; a `$…$` formula renders KaTeX markup; raw HTML in a section is not rendered; a relative `.md` link becomes a glossary route
  - vitest: `TermLabel` links and shows the summary tooltip for a known term; plain text for an unknown or null term; the campaign table header and a statement line use it
  - Python: `test_run_glossary_route` (sidecar -> snapshot; none -> current)
- [ ] Run `pnpm -C packages/alpha-nodes-ui test` and `uv run pytest packages/alpha_nodes/tests/web/test_server.py -q`. Expected: FAIL.
- [ ] Implement; regenerate fixtures; `pnpm bundle`; commit the bundle.
- [ ] Run `pnpm -C packages/alpha-nodes-ui test`, `typecheck`, `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] Commit: `feat(alpha-nodes-ui): glossary page and term links (TASK-<n>)`.

Out of scope: editing glossary entries in the app; term links inside free claim text.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The Glossary page groups by category, searches names, abbreviations and aliases, shows status badges and renders KaTeX
- [ ] #2 Glossary Markdown renders no raw HTML and rewrites relative .md links to app routes
- [ ] #3 TermLabel links table headers, statement lines, facts and cited fields to entries with the summary on hover
- [ ] #4 Campaign and run pages resolve terms against their snapshot, else the current glossary marked as such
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
Worker: dispatch ctx_9259d9ece3fa, worktree task-105

round 1 sent: 4 findings (head 1850050)
<!-- SECTION:NOTES:END -->
