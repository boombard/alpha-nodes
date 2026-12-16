# alpha-nodes documentation

alpha-nodes is a rewrite of `alpha-capture` (itself a fork of `ai-hedge-fund`). It is a
**guard-railed "panel of lenses" framework**: a set of expert views (lenses, some
deterministic, some AI) assess each candidate and produce a structured, auditable
dossier. Finance (equity universe construction) is the first domain, built on top of a
domain-agnostic core.

## Design

**Read only what your task needs.** Start with [design/overview.md](design/overview.md) (intent,
constraints, decision log). Then read the design files your task cites, not the whole set; each
index below says what every file covers.

- [design/core/README.md](design/core/README.md): the generic library (`lensgraph`): nodes and
  execution, verdicts and aggregation, AI guard rails and model profiles, glossary and units, run
  config, source store, artifact store, review, campaigns. One file per topic.
- [design/finance/README.md](design/finance/README.md): the finance package (`alpha_nodes`):
  datasets and taxonomies, providers, fundamentals, the lenses and calculation layers, evaluation
  (signal lab), universe campaigns. One file per topic. The finance glossary
  ([entries](../packages/alpha_nodes/src/alpha_nodes/glossary/)) holds per-term definitions.
- **MVP workflow** (ranked Europe + US campaign to portfolio weights): steps in [operations.md](operations.md) (Running, MVP workflow), config `runs/mvp.yaml`, run log [research/mvp-demo.md](research/mvp-demo.md).
- [notebooks/signal_lab_guide.py](../notebooks/signal_lab_guide.py): a marimo notebook explaining the
  signal lab's terms and method with figures and simulations (design/finance/evaluation.md, Signal lab,
  Guide). Open it with `uv run --group notebooks marimo edit notebooks/signal_lab_guide.py`.
- [notebooks/quality_value_guide.py](../notebooks/quality_value_guide.py): a marimo notebook explaining every term
  the `quality_value` lens reads (margins, ROIC, interest cover, owner earnings, value range, sector ranks, flags)
  for a reader with quant but no accounting background. Open it with
  `uv run --group notebooks marimo edit notebooks/quality_value_guide.py`; a change to those conventions or flag
  thresholds updates it in the same change (`test_quality_value_guide_notebook.py` checks what it can).
- [notebooks/execution_guide.py](../notebooks/execution_guide.py): a short marimo explainer of the execution model (marketable Day limits, the limit offset, the order ticket and worst-case cash) on synthetic numbers; `test_execution_guide_notebook.py` runs it.
- [notebooks/backtest_guide.py](../notebooks/backtest_guide.py): a marimo explainer of the walk-forward portfolio backtest: the monthly pipeline, walk-forward evidence, costs, every arm, the three covariance estimators and the own-volatility `mu`, benchmarks, how to read the report (EWC t, Holm tiers) and the biases block, all through the real backtest code on seeded synthetic data; `test_backtest_guide_notebook.py` runs it.
- [notebooks/portfolio_guide.py](../notebooks/portfolio_guide.py): a marimo notebook that explains the M13
  portfolio-construction recommendations (research/expected-returns.md and its two companion notes) with
  toy examples and sliders, for the person ruling on R1 to R7. Open it with
  `uv run --group notebooks marimo edit notebooks/portfolio_guide.py`; `PORTFOLIO_GUIDE_FAST=1` shrinks it.
- [design/frontend.md](design/frontend.md): the finance app (M8): campaign-first viewer with
  company pages, glossary and live progress. Run it with `uv run alpha-nodes serve`.
- [design/lessons.md](design/lessons.md): what we learned from alpha-capture and from the
  engine-comparison spike; *why* several decisions were made.

Design files hold decisions, rules and conventions. Measurements and run logs go in `research/`;
operator steps go in [operations.md](operations.md). Cite a design section as
`design/<core|finance>/<file>.md, <Section>`.

## Reference

- [reference/ta-lib/README.md](reference/ta-lib/README.md): verbatim snapshot of TA-Lib's
  per-function docs (formulas, inputs, params, defaults) with an index. Read it when choosing
  or specifying technical indicators.
- [research/README.md](research/README.md): evidence reviews of the methods we implement
  (written with the `/lens-research` project skill), what they found against our code, and
  how they move glossary entries from `draft` to `verified`.

## Workflow and plan

- [operations.md](operations.md): operations runbook: CLI reference, stale stored data
  (renormalise, expire, retract), recipes.
- [workflow.md](workflow.md): coordinator/worker loop, task rules, backlog usage.
- `backlog/`: Backlog.md tasks and milestones. The plan overview is `backlog/docs/doc-1 - Implementation-plan.md`.
