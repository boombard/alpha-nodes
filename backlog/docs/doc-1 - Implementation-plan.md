---
id: doc-1
title: Implementation plan
type: specification
created_date: '2026-11-23T08:03:47Z'
---

# alpha-nodes Implementation Plan

> **For agentic workers:** you are implementing one Backlog.md task. Read that task file,
> this document, and only the design files the task references (not the whole design set). Follow the task's Steps in
> order (TDD), and stay inside its **Files** list. The coordinator workflow is in
> `documentation/workflow.md`.

**Goal:** Build `lensgraph`, the generic candidates × lenses → dossiers core. Then build
`alpha_nodes`, the finance domain for equity universe construction, on top of it.

**Architecture:**
- **Graph:** class-based pydantic nodes with consumer-declared dependencies, resolved into
  a per-candidate execution plan.
- **Execution:** an asyncio executor with failure-as-data semantics and content-addressed
  memoization, over a file blob store and a Postgres run index.
- **Lenses:** deterministic or AI. Verdicts are aggregated into dossiers. AI lenses run
  through pydantic-ai with a citation guard rail.

**Tech stack:** Python 3.13, uv workspace, pydantic v2, pydantic-settings, pandas 3 +
pandera, Postgres 17 (SQLAlchemy Core, psycopg 3, Alembic; replaced DuckDB in M14; `duckdb` stays in the root dev group for the migration script only), pyarrow, pydantic-ai-slim 2.71, Jinja2; pytest + pytest-asyncio, ruff, pyright.

**Spec:** `documentation/design/overview.md`, then by topic `documentation/design/core/` and `documentation/design/finance/` (each with a README index), `frontend.md`, `lessons.md`. Operator steps: `documentation/operations.md`.

## Global Constraints

- Python `>=3.13,<3.14`, managed with uv (workspace root `pyproject.toml`, members `packages/*`).
- `lensgraph` never imports `alpha_nodes` or contains finance concepts.
- Pydantic-first: project data structures are pydantic models (`extra="forbid"`; `frozen=True` for hashed or cached values).
  - No `@dataclass`, `TypedDict` or `NamedTuple`.
  - Frames are pandas, validated by pandera (`import pandera.pandas as pa`).
- Node params are the node's pydantic fields. Structural metadata are `ClassVar`s.
- AI nodes never produce numbers consumed by calculations. Output must pass the schema and citation checks, or the node fails. No placeholder fallbacks.
- Lenses never depend on other lenses. Only `consumes_verdicts` nodes (aggregators) read verdicts.
- The default LLM profile is `dev` = `anthropic:claude-haiku-5-5` with `{"thinking": "low"}`.
- Tests: pytest functions + fixtures (no test classes), `conftest.py` for shared fixtures, `asyncio_mode = "auto"`.
  - No network and no real LLM calls: fake providers, pydantic-ai `FunctionModel`/`TestModel`, `ALLOW_MODEL_REQUESTS = False`.
  - Keep the quick run fast. A test whose setup and call take over ~1s needs a reason.
  - Build expensive state (campaigns, stores, notebook runs, sample draws) once in a module- or
    session-scoped fixture and run read-only assertions against it. Only tests that mutate get a
    fresh function-scoped copy.
  - Anything that replays a full campaign, runs a notebook or starts a subprocess is `e2e`. Mark
    the whole module with `pytestmark = pytest.mark.e2e`, not test by test.
  - Use the smallest sample size that still tests the property (not n=150 where n=20 shows it).
  - Guards (root `conftest.py`, tested in `lensgraph/tests/test_suite_guards.py`): an autouse session
    fixture sets `pydantic_ai.models.ALLOW_MODEL_REQUESTS = False` for every test in both packages.
    A non-`e2e` test whose setup + call exceeds `quick_test_budget` (pyproject ini option, default 2s)
    fails when run serially (`-n0`); under xdist the timings are inflated by contention, so it only
    warns unless `--strict-durations` is given. `@pytest.mark.slow_ok(reason="...")` exempts a
    justified exception (the reason is required). `e2e` tests are not budgeted.
    The budget charges a module- or session-scoped fixture's setup to the first test that uses it:
    expensive shared fixtures belong in e2e modules, or that first test needs `slow_ok`.
  - Subprocess tests are e2e unless measured under budget (the old DuckDB lock-holder exception went
    with the DuckDB backend; see `documentation/research/2026-12-13-test-suite-speed.md`).
- No pickle in persistent stores.
- Every task passes: `uv run pytest`, `uv run ruff check`, `uv run pyright` (basic).
- UI tasks (`packages/alpha-nodes-ui`, pnpm) also pass `pnpm -C packages/alpha-nodes-ui test` and `typecheck`. The built bundle is committed into `alpha_nodes/web/app` (rebuild with `pnpm -C packages/alpha-nodes-ui bundle` after any UI source edit, comments included); Python tests check it is up to date, so Python-only work never needs Node.
- Docs: if behaviour differs from `documentation/design/*`, update the doc in the same change.
- Every new citable result field, and every new field or frame column that reaches an AI lens, gets a glossary entry in the same task (design/core/glossary-units.md "Glossary"; an unclaimed field fails the plan from TASK-66 on, and the finance coverage tests from TASK-64 on). Prompt templates hold instructions only; what a field means lives in its entry.

## Review Focus

Five inputs or conditions the spec implies but no happy-path test covers. Each has a pinned
test in the owning task:

1. **Duplicate candidate ids in a run.** Expected: `DuplicateCandidateError` at plan time,
   not silently merged results. (task-2 `test_duplicate_candidate_ids_rejected`)
2. **A run that crashes midway (provider outage).** Expected: the next run resumes from cache
   for everything that finished. (task-5 `test_abort_then_resume_from_cache`)
3. **Awkward values reaching the blob store:**
   - an empty frame with dtypes
   - a tz-aware index
   - a numpy scalar
   - a list of models
   - `Absent`

   Expected: lossless round-trip, or a clear `TypeError`, never pickle.
   (task-4 `test_roundtrip_types`, `test_unsupported_type_raises`)
4. **An LLM citing a near-miss id** (case or whitespace variant). Expected: rejected and
   retried with the valid ids listed. Never fuzzy-matched. (task-8 `test_citation_case_variant_rejected`)
5. **A candidate whose lenses all fail or abstain.** Expected: a dossier with
   `overall_stance=None`, `confidence=0.0` and no exception. (task-9 `test_all_failed_or_abstained`)

## Milestones and task graph

| Milestone | Tasks | State |
|---|---|---|
| M1 Core graph | task-1 → {task-2, task-3, task-4} → task-5 | detailed |
| M2 Lenses and dossiers | task-6 → {task-7, task-8} → task-9 | detailed |
| M3 Run config, lineage and HTML report | task-10 (plan) | sketched |
| M4 Source store and yfinance prices | task-11 (plan) | sketched |
| M5 Price-behaviour lens end-to-end | {task-43, task-44} → {task-45, task-46, task-47} → task-48 | detailed |
| M6 Fundamentals lenses | {task-49, task-50, task-25} → {task-51, task-52, task-53, task-55, task-56} → task-54 → task-57 | detailed |
| M7 Campaigns and universe construction | {task-73, task-75, task-76} → {task-74, task-79, task-84} → {task-77, task-85} → {task-78, task-86} → task-80 | detailed |
| M8 Finance frontend | task-94 → task-95 → {task-96, task-97, task-98} → {task-99, task-102} → {task-100, task-103} → {task-101, task-104} → task-105 → task-106 → task-107 | detailed (design: documentation/design/frontend.md) |
| M9 Signal lab | task-126 (library evaluation and spike) → task-127 (plan) → {task-128, task-129, task-130} → {task-131, task-132, task-133} → task-134 → task-135 → task-136; demo follow-ups task-139 → {task-140, task-141, task-142}, task-143, task-144, task-145; inference follow-up task-146 (plan) → task-147 → task-148 → task-149 → task-150 → task-151 → task-152; task-150 → task-153 (guide notebook) | detailed (design: design/finance/evaluation.md, Evaluation, Signal lab) |
| M10 Peer ranking in lenses | task-122 (plan, with M11) → task-165 (trim lens); task-166 (contracts) → task-167 (kernels) → {task-168, task-169} → {task-170 (needs task-165), task-171} → task-172 | detailed (planned with M11, 2026-12-10; design: design/finance/lenses.md, Peer ranking) |
| M11 AI momentum lens | task-17 (sampling, no deps); {task-168, task-169} → task-173 → task-174 → task-175; {task-172, task-17, task-175} → task-176 | detailed (planned with M10 in task-122; task-123 superseded) |
| M12 As-of runs and lens backtests | task-124 (plan) | parked 2026-12-15 (user): backtest moved to M13, outside the graph; lens evaluation moves to the forward evaluation of live campaigns |
| M13 Portfolio construction and backtest | task-125 (plan) → task-257 (contracts) → {task-258 (shared scoring), task-259 (walk-forward IC), task-260 (panel), task-262 (metrics, report)}; {task-258, task-259, task-260} → task-261 (rebalance loop) → {task-264 (covariance, scale arms), task-265 (ridge blend)}; {task-261, task-262} → task-263 (CLI, bt_mvp.yaml); {task-263, task-264, task-265} → task-266 (demo gate); task-263 → task-267 (web Backtests view) | detailed (planned 2026-12-15 in task-124/125; reports stored as JSON under <store>/backtest/, explored through the report frames; design: design/finance/evaluation.md, Portfolio backtest) |
| M14 Postgres storage | task-235 (design) → task-236 (contracts) → {task-237 (run index), task-238 → task-239 → task-240 (source store)} → task-241 (switch-over) → {task-242 (migration) → task-245 (panel-load research), task-243 (web live reads), task-244 (worktrees)}; task-241 → task-248 (portfolio contracts) → task-249 (accounts) → task-250 → {task-251 (web; needs task-243) → task-252 (UI), task-253 (file migration; needs task-242)}; {task-243, task-245, task-251} → task-246 (remove DuckDB); {task-246, task-244, task-252, task-253} → task-247 (demo gate) | detailed (planned 2026-12-14 in task-154; infrastructure, not domain: no edge to the domain chain; design: design/core/source-store.md, artifact-store.md; built on the integration branch `boom/task-154-postgres-storage`, landed on main 2026-12-15; demo gate passed, research/2026-12-15-m14-demo-gate.md) |
| M15 Fundamental peer ranking | task-179 (plan) → task-181 (contracts; after task-172) → {task-182, task-183} → task-184 (needs task-170) → task-185; task-180 (US lab check, deferred, no milestone) after {task-182, task-183} | detailed (planned 2026-12-10; design: design/finance/lenses.md, Fundamental peer ranking (M15)) |
| M16 MVP ranked universe to portfolio weights | {task-201, task-203, task-204, task-205} → {task-202, task-206, task-210} → {task-207, task-208, task-209} → task-211 → task-212 → task-213 → task-214 (demo gate) | detailed (planned 2026-12-12; design: design/finance/portfolio.md, design/core/campaigns.md); takes M13.2/.4/.5/.7 and part of M13.3 |

```mermaid
flowchart LR
  t1[task-1 M1.1 contracts] --> t2[task-2 graph]
  t1 --> t3[task-3 executor]
  t1 --> t4[task-4 stores]
  t2 --> t5[task-5 run API + toy e2e]
  t3 --> t5
  t4 --> t5
  t5 --> t6[task-6 M2.1 contracts]
  t6 --> t7[task-7 deterministic lens]
  t6 --> t8[task-8 AI lens]
  t7 --> t9[task-9 aggregation + panel]
  t8 --> t9
  t9 --> t10[task-10 plan M3]
  t10 --> t11[task-11 plan M4] --> t12[task-12 plan M5] --> t13[task-13 plan M6] --> t14[task-14 plan M7] --> t93[task-93 plan M8] --> t94[task-94..107 M8] --> t15[task-15 plan M9 signal lab] --> t126[task-126 M9.1 library evaluation] --> t127[task-127 plan rest of M9] --> t136[task-128..136 M9] --> t122[task-122 plan M10 + M11] --> t165[task-165..176 M10 and M11] --> t124[task-124 plan M12] --> t125[task-125 plan M13]
  t165 --> t181[task-181..185 M15 fundamental peer ranks]
  t154[task-154 plan M14] --> t235[task-235 M14 design] --> t236[task-236 M14 contracts] --> t241[task-237..241 M14 stores + switch-over] --> t247[task-242..253 M14 migration, web, worktrees, accounts, demo]
```

Plan tasks (label `plan`) are done by the coordinator. Each one creates that milestone's
detailed tasks and re-points the next plan task's dependency at the milestone's final task.
This is rolling-wave planning: only the next one or two milestones are ever detailed.

## Next priorities (agreed 2026-12-15, after M14)

Goal: more confidence in the stock recommendations. Today `mu` rests on one weak measured
signal (`mom_12_1`, post-2009 IC near zero in the US), `season_1y` measured for GB only, two
fundamental signals on prior ICs, and an AI panel whose value is untested. No test covers the
whole chain (score -> `mu` -> optimiser -> trade list).

1. **TASK-255** (de-dup misses mixed ISIN/name duplicates). Correctness: it changes real orders.
2. **Plan M12/M13 (TASK-124, TASK-125) around a walk-forward backtest** of the deterministic
   path: monthly as-of portfolios from signal scores, against `top_n_equal` and an equal-weight
   screen, after IG costs. Read it as an upper bound (survivorship-biased free data). This is
   what settles the method: IC blend against ridge FM (research/factor-regression.md 3), the
   covariance arms (same note, 5), even against uneven continental books (TASK-231).
3. **Measure the fundamental-signal ICs** (TASK-180, US via EDGAR), plus a check against
   forward *returns*, not only next-year fundamentals, so half of `mu` is no longer on priors.
4. **Regional lab runs (TASK-230)** only where the backtest shows they would change the
   outcome. Expect small, noisy ICs; use them to choose pooled against per-market ICs.
5. **Forward evaluation of live runs: deferred until the method is frozen.** A live record
   while the method changes mixes methods. Nothing to build now, but keep every monthly live
   campaign (verdicts of rejected candidates included), portfolio and ticket: they are the
   only clean test of the AI lenses (no look-ahead), evaluated later grouped by method version.
   Open check: confirm the run index and PortfolioStore keep what that needs (config hash,
   formation date, rejected candidates' verdicts).

Optimiser tweaks come last: research/mvp-continental-weight.md shows weights are decided
mostly by the ordering of `mu` (gaps of about 1 bp a month), so tuning the optimiser
rearranges noise until `mu` is better supported.

Interfaces cross task boundaries in exactly the places each task's **Interfaces** block
names. If an implementer needs a name another task doesn't produce, they stop and ask the
coordinator rather than invent it.
