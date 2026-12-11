# Nodes, graph, execution and memoization

The node model: what a node declares, how a graph is built and validated, how it executes, how failures are handled and how results are memoized (layer 2 cache).

## Nodes

Class-based (pydantic models, see [README.md](README.md), Pydantic-first). Each node declares, as `ClassVar`s:

- `name`: stable, unique. Used in config, cache keys, citations, reports.
- `inputs`: `{kwarg: upstream_node_name}`. Consumer-declared dependencies.
- `optional_inputs`: same, but an absent/failed upstream gives `None`/`Absent` instead of skipping.
- params: the node's own pydantic fields. They are part of the memo key.
- `output`: the output contract. One of: a pydantic model, a pandera `DataFrameModel`,
  or a plain type. It is **validated after `run`**. A violation fails the node.
- `scope`: `"shared"` (once per run, e.g. a market index) or `"candidate"` (once per candidate).
- `version`: explicit string, bumped by hand when behaviour changes in code the source
  hash can't see and `code_deps` doesn't cover.
- `code_deps`: tuple of helper functions or modules (default empty) whose source
  `code_version()` also hashes, so editing a kernel or helper invalidates the node's cache.
- `resource`: optional name of a rate-limited resource (e.g. `"yfinance"`, `"llm:anthropic"`).
- `run(candidate, **inputs, **params)`: sync or async. Sync runs in a worker thread.

Hierarchy (each level adds behaviour, not just a label):

```
Node
├── FetchNode        I/O via a provider; memo key excludes source hash; never cache errors
├── TransformNode    ETL; typically input/output contracts (pandera)
├── CalcNode         pure, deterministic metric(s)
├── LensNode         returns LensVerdict; converts upstream failure into status="failed"
│   ├── DeterministicLens  scored components + thresholds → stance; optional LLM-free claims
│   └── AINode             pydantic-ai agent; citation guard rail; retry policy
└── Aggregator       reads LensVerdicts → Dossier (pluggable policy)
```

Rules:
- Lenses may depend on fetch/transform/calc nodes, **never on another lens**. This is
  enforced at graph build time.
- Only `Aggregator`s and campaign policies read verdicts.

### Contracts

- Input contracts are the upstream node's output contract. A node may also declare
  `input_checks` (e.g. "requires columns X, Y") for requirements stricter than the
  producer's contract. That is how "make small changes to required columns" happens
  without touching the producer.
- Column requirements and thresholds should be **params** where you expect to tweak them,
  so they live in run config.

## Graph

- Built in Python: `Panel([PriceBehaviour, QualityValue, ...])` resolves transitive deps
  from a **node registry** (by `name`). Adding a lens means listing it; its inputs pull in
  their own deps.
- Structural changes go in Python: `panel.replace("raw_prices", MyOtherFetch)`, or by
  registering a different implementation under the same name for a run.
- Validation at build time:
  - no cycles
  - every input resolves
  - no lens→lens edges
  - a shared-scope node cannot depend on candidate-scope nodes
  - params referenced exist in config
- **Partial execution**: `run(targets=[node names], candidates=[...])` computes only the
  required subgraph. This is used for staged campaigns and for "just rerun this lens".
- Rendering: emit a Mermaid diagram of the resolved graph (cheap, useful in reports/docs).

## Execution

- `Executor` interface: `async run(plan) -> RunResult`. v1 implementation: asyncio
  `TaskGroup`. Each node instance awaits its dependencies' futures.
- Per-resource limiters (concurrency + rate) are configured in run config, e.g.
  `yfinance: {concurrency: 4, per_second: 2}`, `llm:anthropic: {concurrency: 8}`.
- Sync node bodies run via `asyncio.to_thread`.
- Node code must not assume a local process: no module globals as caches, no hard-coded
  local paths. Everything goes through the stores passed in context. This keeps a future
  distributed executor possible.
- **Observer hook** (`lensgraph.observe`; consumer: [../frontend.md](../frontend.md), F8): `arun`, `Executor.execute` and
  `acampaign` take `observer: Observer | None = None`. `Observer` is a no-op base class with
  `run_started`, `node_finished`, `run_finished` and the campaign callbacks ([campaigns.md](campaigns.md), Loop).
  Each callback fires right after the matching index write and passes what the index stored,
  **read back** from it, so a log of the callbacks can answer the same reads as the index.
  `arun` calls `run_started(info, config, plan)` after `start_run` and `record_plan`; the executor
  calls `node_finished(run_id, result)` after each `record_node` (there is no node-started event);
  `arun` calls `run_finished(info, llm_calls)` after the final `finish_run` ("ok", "failed" or
  "aborted"). Callbacks receive lensgraph models only. `guarded(observer)` wraps an observer so an exception in any
  callback is logged on the `lensgraph.observe` logger and swallowed: an observer never breaks a
  run or campaign.

## Failure semantics

| Situation | Mechanism | Effect |
|---|---|---|
| Global failure (provider down, auth invalid) | provider raises `GlobalFailure` after its retries | **abort the run**; partial artifacts kept |
| Node raises / output contract violated | executor catches → `Failed(node, candidate, error)` | node failed; dependents **skipped** (not run) |
| Upstream failed, node is a `LensNode` | default `on_upstream_failure` | `LensVerdict(status="failed", error="upstream 'prices' failed: …")` |
| Optional input failed or absent | passed as `None`/`Absent` | node runs; lens lowers `coverage` or abstains |
| Legitimately empty data (no news this week) | fetch returns `ok` with an empty frame, *not* an error | downstream sees empty; coverage records the range |
| AI output invalid (schema/citation) | pydantic-ai `ModelRetry` with the error, up to `max_retries` | then node fails. **Never a placeholder** |

- A dossier is always produced per candidate unless the run aborts.
- Failures are recorded in the artifact store. **Failures are not memoized** by default:
  rerunning retries them.
- A node can override `on_upstream_failure` to recover deliberately (rare).

## Memoization (layer 2 cache)

- Key: `hash(node.name, node.version, node source hash, params values, input content hashes, candidate id if candidate-scope)`.
  Params are hashed field by field through `content_hash`, with sets sorted, so the key is stable across processes.
- **FetchNodes are not memoized. They always execute against the source store** (Claude's
  call). That is a cheap local read. The store alone decides whether the network is needed
  (coverage + per-dataset TTL; [source-store.md](source-store.md)). The fetch node's *output hash* is the hash of the slice it
  returned, and downstream memo keys use that. Consequences:
  - Editing ETL/calc/lens code never refetches. Fetch code isn't in anyone's key; only the
    returned data is.
  - New data arriving (TTL expiry) changes the output hash and correctly invalidates
    downstream. Unchanged data gives early cutoff.
  - The requested range end is `as_of` (or "today" in live runs). It is part of the store
    query, not a memo key.
- A node whose output depends on fetch success (a shared node that reads many symbols through the source store) puts `store.offline` in its `memo_salt`, so an offline run's result, with the unfetched entities excluded, is never reused by an online run (`peer_distribution`, design/finance/lenses.md).
- A shared node that reads many symbols also puts `store.revision(datasets)` in its `memo_salt` (`store_revision`), for the datasets it reads. The token is the latest `renormalise` and `expire` log row per dataset, so those two maintenance operations, which change facts behind a same-day memo, give the node a new key; ordinary fetches do not (the daily date key covers them, and keying on every new fact version would recompute after each batch's candidate fetches). A call that changes nothing is still logged and costs one recompute. Normaliser versions are not in the token: the renormalise that applies one is logged. `lensgraph` only exposes the token; the finance node chooses the datasets (`fundamental_peer_distribution`: `fundamentals`, `prices` and the screen snapshot's `listings`, `fx`, `profile`; `peer_distribution`: `prices` and the same three). With no source store the key is left out.
- Content-addressed blobs: an unchanged output stops the rerun cascade ("early cutoff").
- Code-version rule (Claude's call): explicit `version` + the source hash of the node class and all its `Node` base classes (so editing a shared lens template or aggregator invalidates subclasses' caches).
  Helpers are covered by `code_deps`: `code_version()` also hashes `inspect.getsource(d)` for each
  declared function or module, in declared order. With `code_deps` empty the hash is unchanged.
  Anything still invisible (undeclared helpers, third-party code) has the escape hatch:
  `--invalidate <node>` (that node and descendants) and `--no-cache`.
- AI nodes: the key also includes model id, hash of the rendered system prompt (template plus the glossary
  data dictionary, unless ablated), prompt variant, and the lens's presentation fingerprint (its bound unit map and the renderer source; see [glossary-units.md](glossary-units.md), Units). Input values enter through their content hashes. Identical calls are never paid for twice. Other additions: the model profile ([ai-nodes.md](ai-nodes.md), Model profiles), the brief hash for anything the brief is rendered into ([review.md](review.md)).
