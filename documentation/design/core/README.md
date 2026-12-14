# `lensgraph`: the core library

`lensgraph` is the domain-agnostic core: nodes, graph, execution, verdicts, AI guard rails, stores and campaigns. This file gives the scope, the vocabulary and an index of the topic files.

It must not import anything from `alpha_nodes`. The test suite includes a toy non-finance domain (e.g. "strains" with fake assay data) to prove it. Finance material is in [../finance/README.md](../finance/README.md); the overall rationale is in [../overview.md](../overview.md).

## Vocabulary

| Term | Meaning |
|---|---|
| **Candidate** | The thing being assessed (a ticker, a strain). Has an id plus arbitrary attributes (`CandidateRef(id, attrs)`). |
| **Node** | A unit of work with declared inputs, params, output contract, scope. |
| **Lens** | A node that produces a `LensVerdict`. Deterministic or AI. |
| **Panel** | The set of lenses for a run. The graph is everything they transitively need. |
| **Dossier** | Per-candidate output: all lens verdicts + aggregate. |
| **Run** | One execution of a panel over a set of candidates with a run config. |
| **Campaign** | A loop that repeatedly samples candidates and runs the panel until quotas are met. |

## Pydantic-first (user decision)

- **Every data structure is a pydantic `BaseModel`**: configs, node params, node outputs
  (other than frames), verdicts, dossiers, store records, provenance, campaign state.
  **No `@dataclass`, `TypedDict` or `NamedTuple`** for project data.
  - Default `model_config = ConfigDict(extra="forbid")`.
  - `frozen=True` for values that get hashed or cached (outputs, verdicts, params).
- **Nodes are pydantic models too.** A node's *params are its fields*:
  `class Momentum(CalcNode): lookback_days: int = 252; skip_days: int = 21`. Graph building
  instantiates each node from run config (`Momentum.model_validate(cfg.nodes.get("momentum", {}))`),
  so typos and bad types fail at load time. Structural metadata (`name`, `inputs`, `scope`,
  `version`, ...) are `ClassVar`s (see [nodes.md](nodes.md), Nodes).
- **Dataframes stay pandas**, validated by pandera `DataFrameModel` schemas (pydantic-style
  declarations, usable as pydantic field types). Row-wise pydantic models for time series
  would be slow and pointless.
- **Environment/secrets** (API keys, SEC User-Agent, store paths, default model profile)
  come via `pydantic-settings`.

## Index

| File | Covers |
|---|---|
| [nodes.md](nodes.md) | Nodes, contracts, graph, execution (observer hook), failure semantics, memoization (layer 2 cache) |
| [verdicts.md](verdicts.md) | `LensVerdict` and `Dossier`, coverage, lens weight, aggregation, deterministic lenses |
| [ai-nodes.md](ai-nodes.md) | AI node guard rails, context assembly, rendering, model profiles, usage limits, output caps |
| [glossary-units.md](glossary-units.md) | Glossary (data dictionary in AI prompts) and Units (field formatting) |
| [run-config.md](run-config.md) | `RunConfig`, wiring fields, fetch nodes, stored config |
| [source-store.md](source-store.md) | Source store (layer 1 cache): datasets, providers, coverage, TTL, as-of, repairs and checks; storage on a shared Postgres database, schema hash, divergence and `sources upgrade` |
| [artifact-store.md](artifact-store.md) | Blob store, run index (Postgres, one database per checkout), `StoreLocation`, settings and test databases, lineage; reporting (`LineChart`) |
| [review.md](review.md) | `AssessmentBrief` and the post-panel `DossierReviewer` |
| [campaigns.md](campaigns.md) | Campaign spec, stages, policies, loop, budget, output, acceptance rule |

The `lensgraph` CLI reference is in [../../operations.md](../../operations.md) (CLI reference).
