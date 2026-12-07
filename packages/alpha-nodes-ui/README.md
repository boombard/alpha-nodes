# alpha-nodes-ui

The finance app (React + TypeScript + MUI + Vite, pnpm). Design: `documentation/design/frontend.md`
(Where things live; App; Constraints). It talks to the `alpha_nodes.web` JSON API; types are generated
from Python, so contract drift is a test failure, and Python users never need Node because the built
single-file bundle is committed into `packages/alpha_nodes/src/alpha_nodes/web/app/`.

```sh
pnpm install
pnpm test        # vitest (tests/unit/**), fixtures/*.json; includes the src/generic boundary check
pnpm lint        # ESLint: src/generic imports nothing from src/pages or the app shell
pnpm typecheck   # app, build config and tests
pnpm gen:types   # uv run python -m alpha_nodes.web.finance -> src/generic/types/contracts.ts
pnpm dev         # Vite dev server, /api proxied to http://127.0.0.1:8000
pnpm bundle      # vite build -> single dist/index.html, copied into alpha_nodes/web/app/ with BUILD_INFO.json
```

After changing anything in `src/`, `package.json`, the lockfile or the build config, run `pnpm bundle`
and commit the result: `packages/alpha_nodes/tests/web/test_web_app.py` fails on a stale bundle. After a
change to a contract model in Python run `pnpm gen:types` (the same test file checks the schema hash on
the first line of `contracts.ts`).

## Layout

- `src/generic/`: finance-free pieces (theme, format, `CitedValue`, `Cites`, `Facts`, `DataTable`,
  `LineChartView`, the plan graph in `graph/`, `FlowCanvas`, `CandidateGraph`, `listState`/`listOrder`,
  `SourceChip`, the data client in `data/`, the live hook in `live/`, generated `types/contracts.ts`).
  Carried over from the former `packages/lensgraph-ui` (since removed). It may never import
  `src/pages`, `App`, `router` or `main` (`eslint.config.js`; `tests/unit/boundaries.test.ts` runs it).
- `src/pages/`: the finance app's pages. Home (`Home`), the campaign page
  (`campaign/`) and the run pages (`RunSummary`, `RunPlanGraph`, `RunCandidate`); company and glossary come in later tasks.
- Hash routing: `#/` (home), `#/campaigns/<id>[/overview|companies|runs|cost]`, `#/runs/<run_id>`, `#/runs/<run_id>/graph`,
  `#/runs/<run_id>/candidate/<id>`; the candidate list's state lives in the hash query.

## Data

`src/generic/data/routes.ts` mirrors `alpha_nodes/web/routes.py` (checked against
`fixtures/routes.json`); `getJson<T>(path)` is the one fetch; a 503 is `StoreBusy` (the page says
"store busy, retrying" and retries after `Retry-After`). `useLiveView(viewPath, eventsPath)` fetches a view
once and, while `view.source.live`, refetches (at most once a second per burst) on server-sent change
notices; it closes the stream when the view is no longer live and reconnects with backoff after an error.

## Fixtures and tests

`fixtures/*.json` are written by `uv run python packages/alpha_nodes/tests/web/make_ui_fixtures.py` with the
real builders (toy run, replayed finance campaign); Python checks they validate against their models
(`tests/web/test_ui_fixtures.py`). Unit tests are in `tests/unit/` (`generic/`, `pages/`, `helpers/`); import app code
through the `@` alias. LLM text is rendered as text only; never use `dangerouslySetInnerHTML` (a test enforces it).

## End to end

```sh
pnpm exec playwright install chromium   # once
pnpm e2e                                # not part of `pnpm test` or `uv run pytest`
```

`tests/e2e/global-setup.ts` builds a store with `packages/alpha_nodes/tests/web/make_e2e_store.py` (the
replayed finance campaign through `FinanceObserver`, plus one toy run outside campaigns), serves it with
`uv run alpha-nodes serve --no-open --port <free port>` and exposes the URL as `E2E_BASE_URL`;
`global-teardown.ts` stops it. `tests/e2e/app.spec.ts` drives the served app in Chromium.

TypeScript is pinned to 6.0 because typescript-eslint does not support TypeScript 7 yet
(typescript-eslint#10940); lift the pin when it does.
