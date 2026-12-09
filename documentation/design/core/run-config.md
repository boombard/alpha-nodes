# Run configuration

`RunConfig`: the YAML that defines a run, its wiring fields (registry, services, brief, profile override, sources), the dataset fetch nodes and what is stored with the run.

## Run configuration

- A pydantic `RunConfig` loaded from YAML (`runs/<name>.yaml`). It contains:
  - candidates (list), or a campaign spec
  - panel (lens names, in Python registry)
  - per-node params (`nodes.price_behaviour.thresholds: …`, `nodes.prices.required_columns: …`)
  - `providers` per dataset (domain-defined)
  - model per AI lens and prompt variant
  - resource limits
  - `as_of` (optional)
  - cache flags
- Unknown keys are an error (no silent typos).
- The resolved config (after defaults) is stored with the run: `nodes` includes the brief and
  the profile override. The finance app's run view reads it.

### Wiring fields

The wiring fields of the YAML (`RunConfig`, a `RunSpec` subclass; campaigns share them as `RunWiring`):
- `registry`: `"module:attr"` of a `NodeRegistry` or a zero-arg factory. `services`: the same for the
  services mapping. Both are imported after `--path` directories are prepended to `sys.path`.
- `brief`: the run-level `AssessmentBrief` ([review.md](review.md)). `arun` copies it into the reviewer's `brief` node param (so it is
  in the memo key and changing it reruns only the review); an explicit, different `nodes.review.brief` is a
  `ParamsError`.
- `profile_override`: a model profile forced on every AI node (`AINode` subclasses and the reviewer),
  replacing any `profile` in `nodes` (flags beat the config).
- `sources`: the source-store wiring (optional). `catalog` is `"module:attr"` of a `SourceCatalog` (a domain's
  `datasets` and `providers`, the latter factories taking a `ProviderContext` of `cache_dir` and `clock`);
  `providers` maps each served dataset to its provider names, primary first; `offline` (default false);
  `limits` overrides a provider's `RateLimitPolicy` by provider name. `arun` builds the DuckDB store at
  `<store>/sources.duckdb` (blobs in the run's blob store), injects it as the `sources` service (a `sources`
  entry already in `services` wins, which tests use) and closes it when the run ends, aborted or not. An
  unknown dataset or provider name is a `ParamsError` naming it. See [source-store.md](source-store.md).

### Fetch nodes

`DatasetFetch` (per candidate; entity is the candidate id or `attrs[entity_attr]`; `lookback_days`
gives the window from that many days before `as_of` (or the store clock's today) through that day, inclusive: N+1 calendar days) and `DatasetFetchMany` (shared scope, a fixed
entity list, one `ensure` call so provider batching applies) read the slice and return its frame (canonical
plus fact meta columns). An empty slice is an empty frame; `SourceUnavailable` fails the node and its
dependents skip. List-valued cells (`repairs`, `quality_reasons`) hash by their canonical JSON, the same
whether they are lists or the arrays a Parquet round trip gives back.

The command-line reference (`lensgraph run`, `sources`, `campaign`; store root, `.env`, printed lines, exit codes) is in [../../operations.md](../../operations.md), CLI reference.
