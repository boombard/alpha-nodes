---
id: TASK-102
title: >-
  M8.9 App scaffold: alpha-nodes-ui with carried-over generic code, live hook
  and run pages
status: Done
assignee: []
created_date: '2026-12-05T14:30:20Z'
updated_date: '2026-12-06T10:12:00Z'
labels:
  - finance
milestone: m-8
dependencies:
  - TASK-95
  - TASK-97
references:
  - documentation/design/frontend.md
type: feature
ordinal: 98000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The new app package `packages/alpha-nodes-ui` (pnpm, React, TypeScript, MUI, Vite): the reusable `lensgraph-ui` code carried over into `src/generic/` with its tests (F9), types generated from `alpha_nodes.web.finance` (the full contract; `alpha_nodes.web.schema` is the generic helper), a data client over the route table, a live hook (change notices -> refetch, F21), the run pages at parity with today's run view, and the single-file bundle committed into `alpha_nodes/web/app/` with Python freshness tests. Spec: `documentation/design/frontend.md`, Where things live; App; Constraints (Python users never need Node; contract drift is a test failure); milestone M8.

**Design rules:**
- **Copy, don't move:** `packages/lensgraph-ui` stays untouched until the removal task (F16).
- `src/generic/` imports nothing from `src/pages/` (an ESLint `no-restricted-imports` rule, run by `pnpm lint` and by `pnpm test` through a vitest test that runs ESLint on `src/generic`).
- Hash routing (works without server fallbacks; carried over). Run routes: `#/runs/<run_id>` (summary + candidate list), `#/runs/<run_id>/graph`, `#/runs/<run_id>/candidate/<id>`; list state in the hash query as today. `#/` is a runs list (`RunListItem`s from `/api/runs`) until TASK-103 makes it the home page.
- **Data client:** `getJson<T>(path)` over the route constants (paths mirrored in `src/generic/data/routes.ts`, with a vitest test comparing them to a JSON dump of `web/routes.py` in `fixtures/routes.json`). A 503 is a `StoreBusy` state the page shows ("store busy, retrying") and retries after `Retry-After`.
- **Live hook:** `useLiveView(viewPath, eventsPath | null)`: fetch once; if the view's `source.live`, open an `EventSource` on `eventsPath` and refetch at most once a second per notice burst; close on unmount or when a refetched view is no longer live; on EventSource error, reconnect with backoff.
- Pages show `SourceNote`: a chip "live", "stalled (last activity …)", or the note text.
- **Types:** `pnpm gen:types` runs `uv run python -m alpha_nodes.web.finance` and writes `src/generic/types/contracts.ts` with the schema hash on its first line.
- **Fixtures** for vitest live in `fixtures/` (JSON), written by `uv run python packages/alpha_nodes/tests/web/make_ui_fixtures.py`, which builds them from the TASK-95 toy stores and the TASK-98 finance store with the real builders. Python checks each fixture validates against its model (not byte equality: timestamps differ per build).
- LLM text is rendered as text only (the carried `safety` test).

## Files
- Create:
  - `packages/alpha-nodes-ui/`: `package.json`, `pnpm-lock.yaml`, `index.html`, `vite.config.ts`, `tsconfig*.json`, `eslint.config.js`, `playwright.config.ts`, `README.md`, `scripts/gen-types.mjs`, `scripts/bundle.mjs` (writes `packages/alpha_nodes/src/alpha_nodes/web/app/index.html` and `BUILD_INFO.json`)
  - `packages/alpha-nodes-ui/src/generic/`: theme, format, `CitedValue`, `Cites`, `Facts`, `DataTable`, `LineChartView`, `graph/`, `FlowCanvas`, `CandidateGraph`, `listState`, `listOrder` (generalised: `orderedIds(rows, columns, state)` over any row type with column specs), `data/client.ts`, `data/routes.ts`, `live/useLiveView.ts`, `SourceChip.tsx`, `types/contracts.ts`
  - `packages/alpha-nodes-ui/src/pages/`: `Runs.tsx`, `RunSummary.tsx`, `RunPlanGraph.tsx`, `RunCandidate.tsx`; `src/App.tsx`, `src/router.ts`, `src/main.tsx`
  - `packages/alpha-nodes-ui/tests/unit/**` (carried tests adapted, plus new ones), `packages/alpha-nodes-ui/fixtures/{routes,runs,run-view}.json`
  - `packages/alpha_nodes/src/alpha_nodes/web/app/index.html`, `BUILD_INFO.json` (built)
  - `packages/alpha_nodes/tests/web/make_ui_fixtures.py`, `packages/alpha_nodes/tests/web/test_web_app.py`, `packages/alpha_nodes/tests/web/test_ui_fixtures.py`
- Modify: root `pyproject.toml` (`[tool.uv.workspace] exclude` adds `packages/alpha-nodes-ui`)

## Interfaces
Consumes: `alpha_nodes.web.finance` (`main`, `schema_hash`, `CONTRACT_MODELS`: the full contract, bound over the generic helpers in `alpha_nodes.web.schema`), `alpha_nodes.web.routes` (TASK-95); `build_run_view`, `run_list_item` (TASK-97); toy store builders (TASK-95); `finance_campaign_store` builder (TASK-98: if it has not landed, write only the toy fixtures and leave the finance ones to TASK-103).

Produces:
```ts
// src/generic/data/client.ts
export class StoreBusy extends Error { retryAfterS: number }
export async function getJson<T>(path: string): Promise<T>
export function routePath(template: string, params: Record<string, string>): string
// src/generic/live/useLiveView.ts
export function useLiveView<T extends { source: SourceNote }>(viewPath: string, eventsPath: string | null):
  { view: T | null; error: string | null; busy: boolean }
// src/generic/listOrder.ts
export function orderedIds<R>(rows: R[], columns: ColumnSpec<R>[], state: ListState, id: (r: R) => string): string[]
export function listNeighbours(ids: string[], id: string): { index: number; total: number; prev: string | null; next: string | null }
```
```python
# packages/alpha_nodes/tests/web/test_web_app.py
def ui_source_hash() -> str   # as lensgraph's test_view_app, over packages/alpha-nodes-ui
```

## Steps
- [ ] Write the failing tests:
  - Python: `test_build_info_up_to_date`, `test_bundle_is_self_contained` (no external scripts or links), `test_generated_types_hash_matches_schema` (first line of `contracts.ts` equals `schema_hash()`), `test_ui_fixtures_validate` (each fixture validates against its model), `test_routes_fixture_matches_routes_module`
  - vitest: the carried tests (components, graph model, list order, safety, theme) green against the new fixtures; `client.test.ts` (503 -> StoreBusy with retryAfterS; 404 -> error); `useLiveView.test.tsx` (fake EventSource: one refetch per notice burst; closes when the view stops being live; no EventSource for a finished view); `runPages.test.tsx` (summary lists candidates, candidate page Previous/Next follow the list order, plan graph renders one node per plan node name); `boundaries.test.ts` (ESLint on `src/generic` reports a planted pages import)
- [ ] Run `pnpm -C packages/alpha-nodes-ui install && pnpm -C packages/alpha-nodes-ui test` and `uv run pytest packages/alpha_nodes/tests/web/test_web_app.py packages/alpha_nodes/tests/web/test_ui_fixtures.py -q`. Expected: FAIL.
- [ ] Implement; `pnpm -C packages/alpha-nodes-ui gen:types`, `typecheck`, `bundle`; commit the bundle.
- [ ] Run `pnpm -C packages/alpha-nodes-ui test`, `typecheck`, `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] Commit: `feat(alpha-nodes-ui): app scaffold with generic components and run pages (TASK-<n>)`.

Out of scope: home, campaign, company and glossary pages (TASK-103 to TASK-105); serving (TASK-100); deleting `lensgraph-ui` (TASK-106); the Playwright e2e (TASK-107).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 packages/alpha-nodes-ui builds, typechecks and tests green with the carried lensgraph-ui generic code under src/generic
- [x] #2 ESLint fails a src/generic import from src/pages
- [x] #3 Types are generated from alpha_nodes.web.finance (python -m alpha_nodes.web.finance) with the hash checked by a Python test
- [x] #4 useLiveView refetches once per notice burst and closes when the view is no longer live; a 503 shows store busy and retries
- [x] #5 Run pages reach parity: summary list, plan graph, candidate page with cite drill-down and previous/next
- [x] #6 The bundle is committed in alpha_nodes/web/app with a Python freshness test; lensgraph-ui is untouched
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
Worker: dispatch ctx_8044b76beb9b, worktree task-102

round 1 sent: 4 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-102 review summary (head 27c1a83, 4 commits ahead of main)

Worker summary: New packages/alpha-nodes-ui. It carries over the generic code from lensgraph-ui into src/generic with its tests, generates types from alpha_nodes.web.finance (hash checked), and adds the data client, the useLiveView live hook with 503/StoreBusy handling, the runs list and the run pages (summary, plan graph, candidate). The bundle is committed to alpha_nodes/web/app with Python freshness tests. lensgraph-ui is untouched. All 6 ACs met. pnpm test 95 passed, lint and typecheck clean; pytest 1922 passed, ruff and pyright clean.

Rounds: 2. Round 1 had 4 findings: the retry logic is now in one shared createLoader; a failed refetch keeps the loaded page with an inline alert; load is guarded against concurrent fetches; pages take list as a prop instead of calling useRoute again. Round 2: all resolved, no new findings.

Verdict: approve.

Open points for the human:
- TypeScript is pinned to ~6.0.3 (lensgraph-ui uses 7.0.2) because typescript-eslint rejects TS 7 and ESLint enforces the generic->pages boundary rule. Lift the pin when typescript-eslint supports TS 7.
- playwright.config.ts is a stub; e2e is TASK-107.
- The generated contracts.ts has an unused Contract interface (generated output, not hand-edited).
- make_ui_fixtures.py loads the web/conftest builders through a synthetic package, because conftest uses relative imports.
- .gitignore (dist) and documentation/design/frontend.md (As built note) were edited outside the Files list.
- Worth a browser look at the run pages before landing.

Landed f71d141..f71d141 on main
<!-- SECTION:FINAL_SUMMARY:END -->
