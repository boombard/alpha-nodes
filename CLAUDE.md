# alpha-nodes

A guard-railed "panel of lenses" framework: deterministic and AI lenses assess candidates
and produce auditable dossiers. There is a generic core (`lensgraph`) and a finance domain
on top (`alpha_nodes`).

**Read `documentation/README.md` first**, then only the design files your task needs (one file
per topic under `documentation/design/core/` and `documentation/design/finance/`; each has a
README index). When code changes behaviour described there, update the doc in the same change.
Design docs hold decisions and rules only: run logs and measurements go in `documentation/research/`,
operator steps in `documentation/operations.md`.

Work is tracked in `backlog/` (Backlog.md, CLI: `npx -y backlog.md@1.57.4`). The plan overview,
global constraints and review focus are in `backlog/docs/doc-1 - Implementation-plan.md`.
The coordinator/worker workflow is in `documentation/workflow.md`. If you are implementing
a task, follow its Steps and stay inside its Files list.

Code documentation: every module, class and public function or method gets a docstring
that tells a human reader what it is and what it's for. Where its place in the architecture
isn't obvious from the name and module, say where it fits and point to the design section
(e.g. "Memo cache key; see design/core/nodes.md, Memoization"). Document params
and fields whose meaning isn't obvious from name and type. No boilerplate restating the
signature. Tests and test-only helpers need a docstring only when the test name isn't
self-explanatory.

Commands: `uv sync`, `uv run pytest` (quick run: skips `e2e`-marked tests that replay a full campaign),
`uv run pytest -m ""` (full run: the whole suite), `uv run pytest -m e2e` (only the e2e tests),
`uv run ruff check`, `uv run pyright`. Use the quick run while iterating; the full run is required before
reporting done and on landing, and always for changes to the pipeline, stores, hashing or campaigns.
Tests run in parallel (pytest-xdist, `-n 4` in addopts); pass `-n0` to debug one test serially.
Finance app: `uv run alpha-nodes serve`. Signal lab guide (marimo notebook, `notebooks` group): `uv run --group notebooks marimo edit notebooks/signal_lab_guide.py` (`run` for read-only; a change to the lab's conventions updates it in the same change). `quality_value` terms guide: `notebooks/quality_value_guide.py`, same commands (updated with changes to the fundamentals calcs, flag thresholds or peer ranks). Execution guide: `notebooks/execution_guide.py`, same commands (updated with changes to the execution kernels, order ticket or `ExecutionSpec` defaults). Backtest guide: `notebooks/backtest_guide.py`, same commands (updated with changes to the backtest loop, arms, report columns or biases block). UI (`packages/alpha-nodes-ui`, only when changing it): `pnpm -C packages/alpha-nodes-ui install|test|typecheck|bundle`.

Hard rules (see `documentation/design/overview.md` for why):
- `lensgraph` must never import `alpha_nodes` or contain finance concepts.
- AI nodes never produce numbers used in scoring: financial figures (ROIC, P/E, yields, ranks)
  come from deterministic calcs, never from a model. AI judgement may set allocation parameters
  such as caps or proportions, with reasons and cited inputs recorded (user ruling 2026-12-20).
  Their output must pass schema and citation validation, or fail. No placeholder fallbacks.
- Lenses never depend on other lenses' verdicts.
- Tests never hit the network or a real LLM (fake providers; pydantic-ai `TestModel`/`FunctionModel`).
- Tests stay cheap: share expensive state in module/session fixtures; campaign replays, notebooks
  and subprocesses are `e2e` (module-level `pytestmark`). Rules in doc-1 "Global Constraints".
- Pydantic-first: project data structures are pydantic models (frames: pandas + pandera).
  No `@dataclass`, `TypedDict` or `NamedTuple`.
- The default LLM profile is the cheapest (`dev`: Claude Haiku 5.5, low effort). Don't
  change defaults to pricier models.
