# `lensgraph`: the core library

Domain-agnostic. It must not import anything from `alpha_nodes`. The test suite includes a
toy non-finance domain (e.g. "strains" with fake assay data) to prove it.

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
  `class Momentum(CalcNode): lookback_days: int = 252; skip_days: int = 21`.
  - Graph building instantiates each node from run config
    (`Momentum.model_validate(cfg.nodes.get("momentum", {}))`), so typos and bad types
    fail at load time.
  - The memo key hashes the node's params field by field through `content_hash`, with sets sorted, so the key is stable across processes.
  - Structural metadata (`name`, `inputs`, `scope`, `version`, …) are `ClassVar`s.
- **Dataframes stay pandas**, validated by pandera `DataFrameModel` schemas (pydantic-style
  declarations, usable as pydantic field types). Row-wise pydantic models for time series
  would be slow and pointless.
- **Environment/secrets** (API keys, SEC User-Agent, store paths, default model profile)
  come via `pydantic-settings`.

## Nodes

Class-based (pydantic models, see above). Each node declares, as `ClassVar`s (cf. spike
`custom/core/node.py`, which used plain class attributes):

- `name`: stable, unique. Used in config, cache keys, citations, reports.
- `inputs`: `{kwarg: upstream_node_name}`. Consumer-declared dependencies.
- `optional_inputs`: same, but an absent/failed upstream gives `None`/`Absent` instead of skipping.
- params: the node's own pydantic fields (see above). They are part of the memo key.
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
- **Observer hook** (`lensgraph.observe`, see `frontend.md`, F8): `arun`, `Executor.execute` and
  `acampaign` take `observer: Observer | None = None`. `Observer` is a no-op base class with
  `run_started`, `node_finished`, `run_finished` and the campaign callbacks (Campaigns, below).
  Each callback fires right after the matching index write and passes what the index stored,
  **read back** from it, so a log of the callbacks can answer the same reads as the index.
  `arun` calls `run_started(info, config, plan)` after `start_run` and `record_plan`; the executor
  calls `node_finished(run_id, result)` after each `record_node` (there is no node-started event);
  `arun` calls `run_finished(info, llm_calls)` after the final `finish_run` ("ok", "failed" or
  "aborted") and the LLM calls are recorded. Callbacks receive lensgraph models only (no event
  models, sinks or files here). `guarded(observer)` wraps an observer so an exception in any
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
- **FetchNodes are not memoized. They always execute against the source store** (Claude's
  call). That is a cheap local read. The store alone decides whether the network is needed
  (coverage + per-dataset TTL). The fetch node's *output hash* is the hash of the slice it
  returned, and downstream memo keys use that. Consequences:
  - Editing ETL/calc/lens code never refetches. Fetch code isn't in anyone's key; only the
    returned data is.
  - New data arriving (TTL expiry) changes the output hash and correctly invalidates
    downstream. Unchanged data gives early cutoff.
  - The requested range end is `as_of` (or "today" in live runs). It is part of the store
    query, not a memo key.
- Content-addressed blobs: an unchanged output stops the rerun cascade ("early cutoff";
  observed in all three spike implementations).
- Code-version rule (Claude's call): explicit `version` + the source hash of the node class and all its `Node` base classes (so editing a shared lens template or aggregator invalidates subclasses' caches).
  Helpers are covered by `code_deps`: `code_version()` also hashes `inspect.getsource(d)` for each
  declared function or module, in declared order. With `code_deps` empty the hash is unchanged.
  Anything still invisible (undeclared helpers, third-party code) has the escape hatch:
  `--invalidate <node>` (that node and descendants) and `--no-cache`.
- AI nodes: the key includes model id, hash of the rendered system prompt (template plus the glossary
  data dictionary, unless ablated), prompt variant, and the lens's presentation fingerprint (its bound unit map and the renderer source; see Units). Input values enter through their content hashes. Identical calls are never paid for twice.

## Verdicts and dossiers

```python
class Claim(BaseModel):
    text: str
    direction: Literal[1, -1]          # supports / undermines a positive stance
    cites: list[str]                   # citable ids (see below), must be non-empty

class Flag(BaseModel):
    severity: Literal["info", "warn", "veto"]
    code: str                          # machine-readable, e.g. "price_fundamental_divergence"
    text: str
    cites: list[str] = []

class LensVerdict(BaseModel):
    lens: str
    status: Literal["ok", "abstained", "failed"]
    stance: Literal[-2, -1, 0, 1, 2] | None        # domain supplies labels
    conviction: Literal["low", "medium", "high"] | None
    stance_mean: float | None                      # continuous stance in [-2, 2] that aggregators
                                                   # use; framework-computed (mean of AI samples,
                                                   # or interpolated score); float(stance) by default
    stance_spread: float | None                    # instability of the stance; None = not measured
    coverage: float                                # computed by framework, never by LLM
    score: float | None                            # deterministic lenses only
    components: dict[str, float] = {}              # deterministic sub-scores
    claims: list[Claim]
    flags: list[Flag]
    error: str | None
    provenance: Provenance                         # model, prompt hash/variant, input hashes,
                                                   # attempts, tokens/cost, as_of, backtest_valid,
                                                   # stance_samples (AI lenses: one per sampled run),
                                                   # glossary_terms (AI lenses: entry ids in the prompt)

class Dossier(BaseModel):
    candidate: CandidateRef
    verdicts: list[LensVerdict]
    overall_stance: float | None                   # from the aggregator policy
    direction: float | None                        # plain weighted average of ok stances
    evidence_share: float                          # share of the panel's possible evidence that arrived
    confidence: float                              # computed, in [0, 1]; equals evidence_share; 0.0 if no ok lens
    weights: dict[str, float]                      # lens -> effective weight used
    agreement: float | None                        # dispersion of ok stances
    coverage: dict[str, str]                       # lens -> status
    flags: list[Flag]                              # union, for convenience
```

Principles:
- **No run ids inside node outputs, dossiers included.** Memoized outputs must depend only on
  their inputs. A dossier stamped with `ctx.run_id` would come back from the cache carrying the
  previous run's id, and its content hash would change every run, so downstream nodes (reports)
  would never cache-hit. Run identity lives *around* outputs: the run index (`dossiers` keyed by
  run_id and candidate), `RunResult.run_id`, and at export time a wrapper
  `DossierRecord(run_id, created_at, dossier)` built outside the graph.
- "abstained" ≠ "neutral stance 0".
- **Critical inputs and minimum coverage.** A `LensNode` has two params: `critical_inputs` (a set of
  input names it can't judge without) and `min_coverage` (0..1, default 0). A name not among the
  lens's inputs is rejected at plan time (`ParamsError`, like `weight_overrides`). In `run`, after
  coverage and `input_sufficiency` are computed and *before* `assess`, an unmet threshold gives an
  `abstained` verdict (not `failed`: missing data is a legitimate outcome, and the aggregator gives
  abstentions weight 0). A critical input with sufficiency 0 (absent, empty, or below its depth
  minimum) wins: `critical input '<name>' unavailable` (first in sorted order; more are counted,
  `(+1 more)`). Otherwise coverage below `min_coverage` gives `coverage 0.40 below minimum 0.60`.
  The verdict keeps the computed coverage and `input_sufficiency`, has no stance, conviction or
  claims, and its provenance holds only `lens_version` and `input_hashes`: no model call happened,
  so an AI lens spends nothing. Both params are part of the node's params, so changing them
  changes the memo key. Not built: suspect rows lowering sufficiency.
- No 0–100 confidence from LLMs. Use 3-level conviction, plus the framework-computed coverage.
- The domain layer supplies stance labels (bearish…bullish; reject…advance).
- **Coverage** is computed by the framework as the mean over declared inputs of input
  sufficiency ∈ [0, 1] (a lens may weight inputs differently):
  - absent or empty → 0
  - present → 1, unless the input declares a **depth requirement**
    (`desired_periods`, `desired_history_days`, `desired_items`). Then sufficiency =
    min(1, available / desired), floored by `min_periods` (below which the input counts as absent).
  - Example: quality_value wants 8 annual periods; a UK stock with 4 from yfinance gives
    0.5 for that input.

  The depth actually available is also rendered into AI prompts ("4 of 8 desired years
  available"), so the model's conviction can reflect it. A `DepthRequirement` may name the
  `source_dataset` its input is drawn from. When the provider serving that dataset declares a
  history limit (`ProviderCapabilities.max_history`, see Source store), the note adds it:
  "annual_fundamentals: 4 of 8 desired items; the data source supplies at most 4", so a provider
  limit is not read as a weakness of the company. The lens reaches it through the `sources`
  service (`SourceStore.history_limit(dataset)`, the largest limit declared over the dataset's provider
  chain, because `query` may serve from any of them; unknown if one declares none; an unknown
  dataset is a configuration error). Without a
  declared limit the note is unchanged. When the input already has at least the desired depth the
  note is just "annual_fundamentals: 10 items" (no "N of M", no limit). Sufficiency and coverage are the same either way.
  Data limits never move the stance: `AINode._system_prompt` appends one shared, domain-neutral
  rule (`DATA_LIMIT_RULE`) after `CITE_RULE`: short or stale history, missing fields and
  currency or period mismatches are not evidence about the candidate; they lower conviction and
  may raise a data-quality flag, but are never a claim. Templates must not restate it.
- **Lens weight** (per verdict, computed, shown in the dossier):
  `weight = lens_weight(config) × coverage × conviction_factor`, with conviction factors
  low/medium/high = 0.5 / 0.75 / 1.0 by default (params). Abstained/failed lenses have weight 0.
- **Aggregation** is a pluggable `Aggregator`. Default policy is an **evidence-share**
  weighted mean (`ShrunkMeanAggregator`), over ok verdicts with weights `wᵢ` as above:
  - `W_max = Σ lens_weightᵢ × max(conviction_factor)` over *every* panel lens, ok or not:
    the most weight the panel could deliver.
  - `direction = Σ wᵢ·stanceᵢ / Σ wᵢ` (plain weighted average; None if `Σ wᵢ = 0`).
  - `evidence_share = Σ wᵢ / W_max`, and `confidence = evidence_share`.
  - `overall_stance = direction × evidence_share`.
  - Why not a fixed prior `k` (`Σ wᵢ·sᵢ / (Σ wᵢ + k)`)? It biased small panels: two perfect +2
    lenses could never exceed 1.33, so results depended on panel size. The Bayesian k-shrink
    remains a TASK-16 alternative policy.
  - A candidate whose lenses all ran on thin data gets a stance closer to 0 and a low
    confidence, so it is less likely to clear an acceptance floor. That is the intended
    effect: thin evidence weakens the recommendation rather than being hidden.
  - Agreement = weighted std dev of ok stances. Flags are unioned. Veto handling is
    policy, e.g. a `VetoAggregator`.
  - `confidence` is always computed, never LLM-reported. Acceptance policies may also
    require a minimum confidence.
- Stances are stored as data (not prose), so later analysis can score lenses against outcomes.

## AI nodes (guard rails)

- `AINode` subclasses declare: inputs (as for any node), `prompt` (template file
  path), `variants` (optional named alternative prompts), `flag_codes` (optional closed list of
  flag codes). Retries are per profile (`max_retries`). The model
  comes from a **model profile** (below), overridable per lens in run config.
- Guard-rail messages name the problem and what is valid: unknown citation ids come with the full
  list of valid ids, and an id written as `[x]` where `x` is valid adds a hint ("cite 'x', without
  brackets"); an id `p.y` whose longest dotted prefix `p` is valid hints "cite 'p'". Ids are still
  matched exactly: the bracketed or suffixed form is rejected, never normalised.
- **Rejections are recorded.** Every retry is kept with its reason, taken from the pydantic-ai
  message history: schema validation errors (`field: message`) and guard-rail `ModelRetry`
  messages. Each text is cut to 300 characters; no extra LLM call. They go into
  `Provenance.rejections` (empty when the first answer passed) and the run index, so a run can be
  queried for why calls were retried, even when they finally succeeded. A call that exhausts its
  retries still fails the node with the last rejection in the error.

- **Data notes.** The answer may carry `data_notes`: a bounded list (`max_data_notes`, default 3;
  each at most `max_claim_chars`) of plain statements of data limits (short or stale history, a
  missing field, a date mismatch). They need no citations and have no direction. They go to
  `LensAssessment.data_notes` and `LensVerdict.data_notes` (so into the run index and report
  data) and never enter stance, weights or aggregation. The shared `DATA_LIMIT_RULE` tells the
  model to put data limits there; `CITE_RULE` forces every claim to be directional, so without
  this the model had nowhere else to put them.
- **Data-limit guard rail.** A claim whose text matches a data-limit pattern is rejected with a
  `ModelRetry` ("move it to `data_notes`"); the output is never edited or stripped. The patterns
  are case-insensitive regexes: `DATA_LIMIT_PATTERNS` holds domain-neutral defaults (period
  counts against wanted, short history, staleness, null or missing inputs, date and currency
  mismatch), and a lens extends them with the `data_limit_patterns` class variable. They are
  narrow on purpose: a fact about the company ("revenue fell in each of the last four years")
  passes. Exhausted retries fail the node like any other rejection.
- **Framework data-quality flag.** `thin_history` is computed by the framework, never emitted by
  the model (the guard rail rejects the code, whatever `flag_codes` says). For each input with a
  `DepthRequirement` it is raised when the input has fewer items than `desired` and also fewer
  than the provider's declared `history_limit` for the input's `source_dataset`; with no declared
  limit it falls back to fewer than `desired`. So depth the provider cannot supply raises no flag.
  Severity is `warn` at or below the requirement's `minimum`, else `info`. The flag carries no
  citations and coverage is unchanged.
- **Not-applicable pre-check.** `LensNode.not_applicable(inputs)` returns an abstain reason before
  coverage and before `assess`, so an AI lens abstains at no model cost. The default never
  abstains; a lens overrides it (finance: `quality_value`, by industry).

### Model profiles (user decision: cheapest by default; local and API both supported)

A named profile resolves to a pydantic-ai model string plus model settings. Profiles live
in config and are selected per run (`llm_profile: dev`) or per lens.

| Profile | Model | Settings | Use |
|---|---|---|---|
| `dev` (**default**) | `anthropic:claude-haiku-5-5` | `thinking: "low"` (pydantic-ai's unified effort setting) | day-to-day runs and iteration; ~20× cheaper than Sonnet 5.5 ($0.10 / $0.50 per MTok) |
| `local` | `ollama:<model>` (pydantic-ai `OllamaProvider`, local OpenAI-compatible endpoint; base URL from settings) | output mode may need `PromptedOutput`/`NativeOutput` if the local model's tool calling is weak | offline / zero-cost runs |
| `quality` | `anthropic:claude-sonnet-5-5` (or stronger) | effort per lens | runs you intend to rely on |
| `test` | pydantic-ai `TestModel` / `FunctionModel` | none | **all automated tests**. Never a real model |

- The profile's resolved model id, settings and output mode are part of the AI node's
  memo key and provenance. A `dev` verdict is never served from cache to a `quality` run.
  Reports show the model per verdict.
- Small and local models will fail the citation and schema checks more often. That's
  intended: the retry-then-fail rail makes it visible rather than producing junk.
  Per-profile `max_retries` is configurable. When retries run out, the node fails and its
  error carries the last rejection (e.g. the unknown citation ids).
- Profiles are `LLMProfile`s held in a `ProfileRegistry` (`services["profiles"]`, default
  `ProfileRegistry()`). The `local` profile reads its model string from the environment
  variable `LENSGRAPH_LOCAL_MODEL`; resolving it when unset raises a `ValueError` naming the
  variable. Tests plug a `FunctionModel` in through `model_overrides`.
- Each profile may carry `usage_limits` (request and token ceilings for one call, retries
  included; defaults `request_limit = max_retries + 2`, plus `total_tokens_limit = 50_000` for
  `dev` and `quality`). Exceeding one raises pydantic-ai's `UsageLimitExceeded`, which fails the
  node like exhausted retries; there is no fallback. The limits are part of the fingerprint.
- **Output caps** (M6 demo, 2026-11-26: output, thinking included, was about 40% of the cost; a
  first-time pass wrote about 1,800 output tokens, one retry 2,600, two retries 4,300). Three caps,
  all on the profile or the AI node so every AI node gets them:
  - per response, `settings["max_tokens"]`: `dev` and `local` 2,500, `quality` 4,000. Thinking
    shares it. The Anthropic models used here take adaptive thinking, which sends no fixed
    `budget_tokens`, so there is no budget to fit inside it. A response that hits it is truncated and
    fails schema validation (and is retried).
  - per call over all retries, `UsageCaps.output_tokens_limit`: `dev` and `local` 6,000,
    `quality` 10,000. Exceeding it raises `UsageLimitExceeded`, which fails the node.
  - what the model writes: an AI lens answer carries at most `max_claims` claims (default 5) of at
    most `max_claim_chars` characters each (default 300). The bounds are node params, go into the
    output JSON schema (`assessment_schema`) and are stated at the end of the system prompt, so a
    longer answer fails validation and the model knows the limit up front.
  - the cite rule: `AINode._system_prompt` adds one shared rule (`CITE_RULE`) after the template:
    evidence headings are `### [id]`, cite the id without the brackets, only ids of the headings
    shown can be cited, a heading's id covers everything under it (never a `.field` or column
    suffix), every claim needs a citation, and a claim's direction is +1 or -1, never 0 (a neutral
    fact is left out). The direction meaning is also the description of the `direction` field in
    the output schema (`assessment_schema`). Templates must not restate it.
  Hitting any cap fails the node: no fallback, no partial verdict. The caps and the prompt line
  change profile fingerprints and prompt hashes, so every AI verdict misses the cache once.
- One model call per lens run. Repeated sampling (stance mean/spread) is deferred to TASK-17.
- Inputs with nothing to show (an `Absent`, or an empty list) are rendered as
  `NOT AVAILABLE` and are not citable, even though `citable_ids` lists their node-level id.
- Dossiers from different profiles shouldn't be mixed when comparing runs. The run records its profile(s).
- **Context assembly**: every input is rendered into the prompt under a **citable id**:
  - node-level (`momentum`, `fundamentals`)
  - item-level for collections (`news[<item id>]`)
  - field-level for calc outputs that expose named fields (`quality_metrics.roe_5y_mean`);
    mapping-typed fields (`n.field_periods`) are citable too
  - column-level for frames (`annual_fundamentals.net_income`): the cite is the whole column.
    The frame's block has no per-column blocks; its header line `Cite a column as x.<column>: ...`
    lists the valid ids. Lineage resolves such a cite to kind `frame` with the frame cut to that
    one column. (Pilot runs showed models cite columns this way naturally; each such cite
    used to cost a retry.)

  The set of citable ids is computed by the framework, not the prompt author.

  **Rendering** (TASK-114). Every citable id appears once with its value:
  - A model input's node-level block carries only the fields that have no block of their own
    (nested containers); when there are none it is a one-line header. Fields are not repeated
    in both a node-level JSON and a per-field block.
  - A frame renders as row-per-period CSV unless its frame model declares an index column
    (`class Config: metadata = {"index": "<column>"}`; `frame_index_of`). An indexed frame renders
    **metric-major**: a markdown table with one row per field and one column per index value,
    `—` for a missing cell, and columns equal in every row moved into a "Same in every column"
    note. That hoist happens only when 2 or more rows remain, and never for a column with a
    declared unit or an all-null column: those stay in the table, formatted like other cells,
    with `—` for a missing value. A prefix or suffix shared by a row's cells (`USD`, `bn`) moves
    into that row's `unit` cell. Truncation (`max_rows`) and the column-citation header are unchanged; cites remain
    whole columns (`annual_fundamentals.revenue`), not per-row ids. A frame whose index values
    are not unique falls back to CSV. The declaration is part of the lens memo salt.
- The LLM-facing output schema is a **subset** of `LensVerdict`: stance, conviction,
  claims, flags. The framework fills lens, status, coverage, score, provenance.
- Output validators, which raise `ModelRetry` with a precise message:
  - every claim has ≥1 cite
  - every cite is in the citable set
  - flags use known codes (if the lens declares a code list)
- Static content (rubric, instructions) goes first in the prompt so provider prompt caching
  applies across candidates.
- **Variants** let you A/B prompts via config (e.g. `quality_value: {variant: buffett_persona}`).
  The variant is part of the memo key and the provenance. An undeclared variant name is a
  `ParamsError` at plan time, never a silent fallback to the default prompt.
- In as-of runs, AI nodes are skipped by default (`ai_in_backtests: false`). If enabled,
  `provenance.backtest_valid = false`.
- Token usage and cost are recorded per call, and are aggregable per run and per campaign.
- **Prompt dump** (debug aid, opt-in): runs store only the prompt hash, never its text. When the
  services carry a `prompt_dump` directory (`lensgraph run --dump-prompts DIR`), each AI call that
  runs (lenses and the reviewer) writes `DIR/<node>/<candidate id>.system.md`, `.user.md` and
  `.schema.json` (the output JSON schema the model is given) before the call, and `.output.json`
  (the validated answer) after it. Use it to feed the same realistic prompt to other models. It
  changes no output and no memo key, so a memo hit dumps nothing: add `--invalidate NODE`.

## Glossary (user decisions, 2026-11-26: mechanism; then always on for AI nodes)

Status: the mechanism landed with TASK-63 (opt-in notes); the always-on data dictionary below
(claims, binding at plan build, ablation-only switch) is implemented by TASK-66.

A domain ships a **glossary**: a directory of Markdown files, one per term, each with YAML
frontmatter. It is the single home of per-term definitions, and it has two readers:

- **Humans**: what a term means, how we compute it, why it matters, where it misleads.
- **AI nodes (always)**: the *data dictionary* of the lens's evidence. Almost every number we
  hand a model is our own version of a metric (its window, basis, sign, units and fallbacks),
  which no model knows from training. So a definition is part of the evidence, not optional
  coaching for weaker models: every field that reaches an AI lens must have an entry, and the
  lens's system prompt carries each entry's short prompt note. The note is interpretive only;
  the model never computes (AI nodes, guard rails).

Design docs keep policy (why a convention was chosen) and link to entries; kernel and field
docstrings point to their entry. Prompt templates keep instructions (what to weigh, how to
judge) and refer to fields by name; what a field *means* lives only in its entry.

**Entry file** `<id>.md` (the file stem is the id, kebab-case):

```yaml
---
id: fcf                       # = file stem
name: Free cash flow
abbreviations: [FCF]
aliases: [free cash flow to equity (loosely)]
kind: money                   # free text, domain-defined (money, ratio, growth, count, date, ...)
fields: [CashGenerationResult.fcf]     # claims: "Model.field" or "Model"; see Claims
implemented_by: [alpha_nodes.nodes.fundamental_calcs._fcf]   # dotted paths; must import
related: [owner-earnings, fcf-conversion]                    # other ids; must exist
status: draft                 # draft (written from model knowledge) | verified (researched)
sources: []                   # required non-empty when status is verified
---
```

Frontmatter also carries `summary` (one human sentence, at most 30 words: the tooltip text) and
`category` (navigation group, domain-defined, e.g. profitability, leverage, valuation, price).

Body sections, in this order (`##` headings; required unless marked optional). Each heading maps
to a fixed section key, which is what code and the browser use; the heading text is display only:
Definition (`definition`) · How we calculate it (`calculation`) · Why it matters (`relevance`) ·
Shortcomings and pitfalls (`shortcomings`) · Provider notes (`provider_notes`, optional) ·
Similar terms (`similar`) · Sources (`sources`, optional while draft) · Prompt note (`prompt_note`).

The **Prompt note** (at most 60 words) says what the number is *in our data*: basis, window,
sign and fallbacks (not units: values arrive formatted with their unit, see Units), plus at most one
interpretive caution. A verbal definition is fine; a formula to apply is not (no `$` math;
a domain's tests may be stricter, e.g. no `=`).

**Claims (fields to entries):**

- An entry's `fields` lists claims. `Model.field` claims one field; `Model` claims every field of
  that model, and is meant for window and metadata models (a price window, a listing profile).
  Never use a whole-model claim on a model with metric fields: a new metric field would be
  covered silently. `Model` is the class `__name__` of a pydantic model or a pandera
  `DataFrameModel` (frame columns are its fields).
- A field resolves by walking its output model's MRO from the model itself up: at the first
  class that declares the field (in its own annotations, not by inheritance), the claim
  `Class.field`, else `Class`, wins; if neither, the next class up. So a field inherited from a
  window base is claimed once, on the base; a subclass claim on an inherited field never
  matches and `unresolved_claims` reports it as stale.
- No claim appears twice (validated on load). `Glossary.term_for(model, field) -> str | None`
  is the resolver. `Glossary.unresolved_claims(models) -> list[str]` lists the claims that name
  no class or field among `models`; a domain test passes every node `output` of its registry
  and asserts `[]`, so a renamed or removed field can't leave a stale claim behind.

**Browser-ready format** (so a glossary page and run-view links can be added later without
reformatting entries):
- Bodies are CommonMark only: no raw HTML (inside code spans it is fine), no templating, no
  images for now.
- Formulas use KaTeX-compatible math: inline `$...$`, display `$$...$$` (readable as plain text in
  an editor; rendered in the browser). Delimiters must balance (validated). A literal dollar sign is written `\$`.
- Links between entries are relative Markdown links, `[owner earnings](owner-earnings.md)`: they
  work in editors and on GitHub, and the browser rewrites `*.md` to its own route. Every link must
  resolve to an entry (validated).
- `Glossary.export() -> GlossaryExport` is the contract for the browser, the same pattern as
  RunView: a pydantic model (`schema_version`, `content_hash`, entries with frontmatter, `summary`,
  and sections as Markdown strings keyed by section key), serialised to `glossary.json`; its TS
  types are generated like RunView's when the UI work happens.
- Field linking needs nothing new: the run-view builder knows each cited output's model, so
  `Glossary.term_for` gives the term id to attach to a field cite.
- The browser view lives in the finance app (`alpha-nodes-ui`, TASK-105; frontend.md, Views
  (Glossary)): a Glossary page, term links and tooltips on labelled metrics and cited fields, and
  per-campaign and per-run snapshots (stored as a blob plus a sidecar by the web server, not
  embedded in `run.json`), so an old report shows the definitions as they were when it ran.

**Data dictionary in AI prompts (lensgraph, domain-free):**

- An `AINode` names its glossary directory: `glossary: ClassVar[Path | None] = None` (None: the
  domain has no glossary and no dictionary is rendered). Nothing is loaded at import, so a broken
  entry cannot break importing a domain's lenses.
- **Binding at plan build.** `build_plan` calls `Node.bind_upstream(outputs)` on every node
  instance, with `{input name: upstream output contract}` taken from the resolved classes
  (replacements included). It is a no-op except on `AINode`, which loads its glossary and
  resolves every field of every input's contract, optional inputs included: pydantic model
  fields, pandera frame columns, and the item model of a `list[Model]` contract. Other
  contracts (a bare `list`, plain types) contribute no fields.
- The contract binding sees is `Node.contract()` (default: `output`); runtime validation still uses `output`.
  A dataset fetch node (`DatasetFetch`, `DatasetFetchMany`) sets `frame_schema` to the dataset's canonical
  columns and that is its contract, so a frame an AI lens reads directly (e.g. a profile) is covered
  column by column; the fact meta columns the slice also carries are not in the dictionary.
- **Strict.** A field with no claim fails the plan with a `GlossaryError` naming the lens, the
  input and the field, before any model call. So does an invalid entry, but only in plans that
  contain an AI lens using that glossary; a price-only run never loads it.
- `glossary_concepts: ClassVar[frozenset[str]] = frozenset()` adds ids for concepts the prompt
  uses that are not fields (e.g. a rubric term); unknown ids fail the plan.
- `Glossary.dictionary_block(paths, concepts) -> str`, where `paths` maps entry id to the
  evidence paths it covers: "## Data dictionary", then one line per entry in id order,
  `- <paths> (<kind>): **<name> (<abbreviations>)**: <prompt note>`, then the concept entries
  without paths. Paths are the exact evidence paths `input.field` (a frame column is
  `input.column`), compacted per input as `input.{a, b}` when one entry covers several fields
  of one input. Deterministic; escaped dollars (`\$`) are unescaped.
- The block is appended to the system prompt after the template's static content. It depends
  only on classes, never on values, so it is static per lens (prompt caching applies) and does
  not change when an input is NOT AVAILABLE for a candidate.
- **Ablation only:** param `use_glossary: bool = True`. False omits the block, set per node in a
  run config (`nodes: {quality_value: {use_glossary: false}}`), to measure what the dictionary is
  worth; coverage is still checked. Model profiles carry nothing about the glossary: changing
  the model must never change what the prompt says.
- **Hashing:** the prompt hash is the hash of the rendered system prompt (template + block). So
  editing a used entry's name, abbreviations, kind or prompt note, or adding a field to an input's
  output model, reruns that lens and nothing else; editing an entry's other sections reruns
  nothing. Provenance records `prompt_hash` and `glossary_terms` (every id in the block, sorted;
  empty when ablated).

**Loading and CLI:**

- `GlossaryEntry` (pydantic: frontmatter fields + `sections`, keyed by the fixed section keys)
  and `Glossary.load(directory) -> Glossary` validate everything above: id = stem, required
  headings present, `related` ids exist, `sources` non-empty for `verified`, no claim made twice,
  prompt note length, no raw HTML, balanced math, resolvable relative links. Every failure is a
  `GlossaryError` naming the file. `implemented_by` resolution is checked by
  `Glossary.check_imports()` (a domain test calls it; loading never imports domain code).
- `lensgraph glossary DIR` lists entries as `status  id  fields`, drafts first, and exits
  non-zero on a validation error.

## Units (user decision, 2026-11-26)

Status: designed; core mechanism TASK-67, run view TASK-68, finance annotations TASK-69.

A number's unit is a property of the **field**, declared once on the output contract, and every
place that shows a number formats it from that declaration: the AI evidence, deterministic claim
text and the run view. Values stay plain floats and ints everywhere they are computed, stored,
hashed and cached (kernels, frames, blobs, the source store, memo keys). There are no quantity
objects (pint was considered and rejected: dimension checking buys little when arithmetic runs in
numpy kernels on plain arrays, and the one mix that matters, currency, is guarded in the domain).

**`Unit`** (`lensgraph.units`): a frozen pydantic model, pure data, so it serialises into
provenance and the run view and needs no domain code to render:

```python
class Unit(BaseModel):                     # frozen, extra="forbid"
    id: str                                # stable label, e.g. "fraction", "money"; shown in headers
    style: Literal["percent", "points", "multiple", "number", "integer", "compact"]
    suffix: str = ""                       # e.g. "/yr", " bars", "/share"
    decimals: int | None = None            # number style: exactly this many decimals instead of 3 significant figures
    prefix_field: str | None = None        # sibling field / row column whose value prefixes it (e.g. a currency code)

def format_value(value: float | int | None, unit: Unit, row: Mapping[str, Any] | None = None,
                 *, signed: bool = False) -> str | None
def unit_of(model: type, field: str) -> Unit | None    # pydantic Annotated metadata or pandera Field metadata["unit"]
```

- Generic units ship with the core: `FRACTION` (percent), `FRACTION_PER_YEAR` (percent, "/yr"),
  `PERCENTAGE_POINTS` (points, " pp": a difference between two fractions, so 0.02 signed is "+2 pp"),
  `MULTIPLE` ("×"), `NUMBER`, `COUNT` (integer), `BARS`, `DAYS`, `YEARS`. A domain defines its own
  as plain `Unit` values (finance: money and per-share money with `prefix_field` naming the
  currency field); the core never names a domain unit.
- **Declaring:** pydantic fields use `Annotated[float | None, FRACTION]`; frame columns use
  `pa.Field(metadata={"unit": FRACTION})`. `unit_of` walks the MRO like glossary claims.
- **Formatting** (one function, the only formatter): 3 significant figures, never scientific
  notation, and a non-zero value never prints as zero (precision grows instead: 0.0004 is
  "0.04%"); `percent` multiplies by 100; `points` multiplies by 100 with no "%"; `decimals` (number style) fixes the decimal places (189.2 with 2 is "189.20"; a non-zero value that would round to zero falls back to significant figures); `compact` uses k/m/bn/tn; `integer` is exact; `prefix_field`
  prepends the sibling value ("USD 12.3bn"); None stays None (rendered `null`). `signed` adds "+".
- **Strict, at plan build.** `LensNode.bind_upstream` records the unit of every numeric field
  (int or float, not bool) of every input contract; one without a unit fails the plan with a
  `UnitError` naming the lens, the input and the field. AI lenses check every numeric field of
  every input; deterministic lenses check only their component sources (the only fields that
  reach their claims). Non-numeric fields (dates, text, codes) take no unit. A bare scalar output
  contract (e.g. `output = float`) has no field to annotate, so it is not unit-checked and its
  claims format as `NUMBER`; to give such a number a unit, wrap it in a model.
- **AI evidence** (`render_context`): a model field with a unit renders as its formatted string
  (`"roe_mean": "15.3%"`); frame cells of a unit column are formatted, with headers left as the
  column names, since they are citable ids. Prompt notes therefore never restate units (Glossary).
- **Deterministic claims:** `claim_template` is formatted with `name`, `value` (formatted),
  `signed` (formatted, with sign) and `raw` (the float). Default `"{name}: {value}"`.
- **Provenance:** a verdict records `cite_units` (each cited field path, or `input.column` for a
  cited frame, to its `Unit`), so the run view formats cited values from the index and blobs
  alone, with no domain import.
- **Memoization:** a lens's memo salt covers its bound unit map and the source of
  `lensgraph.units` and `lensgraph.context`, so changing a unit or the formatter reruns the lenses
  that show it, and nothing else. An AI lens's salt also covers the provider history limits its
  depth notes name, so a provider with a different limit does not reuse cached verdicts.

## Deterministic lenses

- Built from named **scored components**: `Component(name, calc input, scorer, weight)`.
  This is the good idea kept from alpha-capture's `AnalysisStep`.
- Score = weighted mean of the scored components present (weights renormalised; a missing,
  `Absent` or non-finite component is skipped; none left means abstain). Stance comes from
  configurable thresholds (params).
- Conviction comes from the distance of the score to the nearest threshold (configurable).
- `stance_mean` is the score interpolated between threshold centres (`numpy.interp`), so it is
  monotone in the score; the integer stance still comes from the thresholds.
- Claims are generated from templates per component, citing the calc fields used; values are
  formatted by the cited field's unit (see Units).
  `Component.evidence` lists extra citable ids (e.g. a chart) appended to the claim's cites,
  each only if it is in `citables`; an unavailable evidence input never fails the claim.
- `scorer_overrides` (param, `{component name: LinearScorer}`) replaces a component's default
  scorer per run, like `weight_overrides`; unknown names are rejected.

### Possible future: fuzzy rule bases (not decided)

Recorded 2026-11-23 after a research pass; see TASK-16 for the related aggregation work.

- **What we'd already have isn't really fuzzy logic.** Smoothing stance thresholds with
  overlapping triangular memberships whose degrees sum to 1, and taking the weighted average,
  is a one-input, zero-order Takagi-Sugeno system. Its arithmetic collapses to piecewise-linear
  interpolation between threshold centres (`numpy.interp`). If we adopt it, call it
  "interpolated thresholds"; it needs no fuzzy library or vocabulary.
- **Where real fuzzy logic could earn its place:** combining components *inside* a
  deterministic lens when they interact, which a weighted sum can't express. Example:
  ```
  IF margin_trend is falling AND leverage is high THEN stance is very negative
  IF margin_trend is falling AND leverage is low  THEN stance is mildly negative
  ```
  This means "leverage only matters when margins are falling". Domains where experts can
  state such rules are the likeliest first users; the strain domain is a better candidate
  than finance.
- **Not as the cross-lens aggregator.** Membership degrees aren't probabilities, there is no
  standard treatment of missing inputs, and rule bases grow combinatorially with the number
  of lenses. Coverage, abstention and conflict are better handled by the aggregation work in
  TASK-16.
- **Costs and evidence.** Rule bases and membership shapes are hand-tuned, which adds
  arbitrary parameters. We found no out-of-sample evidence that fuzzy MCDM or fuzzy inference
  beats simple baselines for stock rating; most papers validate by rank correlation or on demo
  data. Hüllermeier's critique ("From knowledge-based to data-driven modeling of fuzzy
  rule-based systems", arXiv 1712.00646) covers rule explosion and tuning.
- **If tried:** keep it inside one deterministic lens behind its `assess`, so the verdict
  contract doesn't change. Use `simpful` (AFL licence; Mamdani and Sugeno), not `pyFUME`
  (reported GPL-3.0). Compare it against the weighted-sum version of the same lens on
  historical data before keeping it, and property-test monotonicity where the rules imply it.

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
- The resolved config (after defaults) is stored with the run.
- Wiring fields of the YAML (`RunConfig`, a `RunSpec` subclass):
  - `registry`: `"module:attr"` of a `NodeRegistry` or a zero-arg factory. `services`: the same for the
    services mapping. Both are imported after `--path` directories are prepended to `sys.path`.
  - `brief`: the run-level `AssessmentBrief`. `arun` copies it into the reviewer's `brief` node param (so it is
    in the memo key and changing it reruns only the review); an explicit, different `nodes.review.brief` is a
    `ParamsError`.
  - `report`: `enabled`, `out_dir` (default `<store>/reports/<run_id>`), `max_rows`.
  - `profile_override`: a model profile forced on every AI node (`AINode` subclasses and the reviewer),
    replacing any `profile` in `nodes` (flags beat the config).
  - `sources`: the source-store wiring (optional). `catalog` is `"module:attr"` of a `SourceCatalog` (a domain's
    `datasets` and `providers`, the latter factories taking a `ProviderContext` of `cache_dir` and `clock`);
    `providers` maps each served dataset to its provider names, primary first; `offline` (default false);
    `limits` overrides a provider's `RateLimitPolicy` by provider name. `arun` builds the DuckDB store at
    `<store>/sources.duckdb` (blobs in the run's blob store), injects it as the `sources` service (a `sources`
    entry already in `services` wins, which tests use) and closes it when the run ends, aborted or not. An
    unknown dataset or provider name is a `ParamsError` naming it.
  - Fetch nodes: `DatasetFetch` (per candidate; entity is the candidate id or `attrs[entity_attr]`; `lookback_days`
    gives the window from that many days before `as_of` (or the store clock's today) through that day, inclusive: N+1 calendar days) and `DatasetFetchMany` (shared scope, a fixed
    entity list, one `ensure` call so provider batching applies) read the slice and return its frame (canonical
    plus fact meta columns). An empty slice is an empty frame; `SourceUnavailable` fails the node and its
    dependents skip. List-valued cells (`repairs`, `quality_reasons`) hash by their canonical JSON, the same
    whether they are lists or the arrays a Parquet round trip gives back.
- The stored run config is the resolved dump: `nodes` includes the brief and the profile override.
  `lensgraph report` relies on it.
- **CLI** (`lensgraph`, click):
  - `lensgraph run CONFIG.yaml [--store PATH] [--invalidate NODE]... [--no-cache] [--profile NAME] [--no-report] [--offline] [--dump-prompts DIR] [--path DIR]...`
  - `--offline` overrides `sources.offline` for the run (an error when the config has no `sources`).
  - `--dump-prompts DIR` writes each AI call's prompt, schema and answer (AI nodes, Prompt dump).
  - `lensgraph sources status [--store PATH] [--dataset NAME] [--suspect] [--config RUN.yaml]` reads
    `<store>/sources.duckdb` and prints, per dataset and provider: entities, covered ranges per entity, attempts by
    kind, suspect and rejected row counts and rows per `normaliser_version` (all over every stored version);
    `--suspect` also lists each suspect row (entity, key columns, reasons). With `--config` (a run YAML whose
    `sources:` section builds the providers, offline) it also shows the provider's current version and flags the
    stale rows (`STALE n rows`); a row a `renormalise` left unchanged keeps its old stamp, so staleness is
    cleared once a run at the current version is logged. Exit 0; exit 2 if there is no source store.
  - `lensgraph sources renormalise DATASET PROVIDER --config RUN.yaml [--store PATH]` calls the source store's
    `renormalise` (Source store) offline and prints the normaliser version, raw responses read and rows written.
    The store keeps no catalog config, so `--config` is required. Exit 2 for an unknown dataset or provider.
  - `lensgraph sources expire DATASET PROVIDER [ENTITY ...] [--entities-file F] --config RUN.yaml [--store PATH]`
    calls the source store's `expire` (Source store, TTL semantics) and prints the count expired and the unknown
    entities. `--entities-file` takes one entity per line and adds to the arguments; with none at all it exits 2,
    so nothing expires by accident. Exit 2 too for a date-axis dataset, an unknown dataset or provider, or a
    DuckDB file another process holds (DuckDB's lock message is shown): close the viewer first.
  - `lensgraph report RUN_ID [--store PATH] [--out DIR]` rebuilds the report from the index and blobs alone.
  - `lensgraph campaign CONFIG.yaml` and `lensgraph campaign-report CAMPAIGN_ID`: see Campaigns, Output and CLI.
  - Store root: `--store`, else `LENSGRAPH_STORE_ROOT`, else `.lensgraph`.
  - Prints `run id:`, `store:`, a `nodes:` line (counts by status, zero counts omitted, e.g.
    `nodes: 21 ok, 2 failed, 3 skipped`), one `failed: <node>[<candidate>]: <first line of the error>` line per
    failed node (capped at 20, then `… and N more`; skipped nodes are counted, not listed), and `report:` (a report is `install_app` + `write_run_view`: `index.html`,
    `run.json`, `data/run.js`). An aborted run prints the same status lines (from `RunAborted.result`).
  - Exit codes: 0 ok (failed nodes are data), 2 config or params error (one line on stderr), 3 aborted run
    (the report is still built from what finished).

## Source store (layer 1 cache): generic mechanics

The point-in-time store for fetched data. It is shared across runs and keyed by data
identity, never by code. The core provides the mechanics. Domains define datasets and providers.

- **Clock**: the store exposes its `Clock` as `SourceStore.clock`; callers take "today" (fx dates,
  population snapshots) from it, so replays with a fake clock stay deterministic.
- **Dataset**: a name + canonical schema + key columns + a *coverage axis* (a date, a
  period, or none for snapshot data) + a TTL policy.
- **Provider**: an adapter that fetches a dataset slice and maps it to the canonical
  schema. It classifies outcomes as `ok`, `empty`, `error` (transient → retry/backoff,
  never cached), or `GlobalFailure`.
  - **`empty` is entity-level**: the provider has nothing at all for this entity (unknown or
    delisted ticker). A known entity whose requested range simply has no rows (weekend,
    holiday, today before the close, a week without news) is `ok` with an empty frame and
    `settled_through`, so coverage records the range like any other. This is why coverage
    keeps one `empty_at` per (dataset, entity, provider, params), not per interval. While
    a cached `empty` is fresh the store fetches nothing for the entity but still serves any
    facts it already holds (a delisted ticker keeps its history).
  - Providers are swappable (e.g. a free feed now, a paid one later). The core knows a
    provider only through what it **declares**: entities per request (`max_batch`, 1 =
    no batching), a rate-limit policy (max concurrency, requests/s, burst, backoff
    schedule, give-up thresholds), per dataset whether it is `pit_reliable`, and optionally per
    dataset the most history items it can supply per entity (`max_history`; missing = unknown).
    The store exposes `history_limit(dataset)`: the largest value over the dataset's provider
    chain (any may serve it), or None when any provider in the chain declares none.
  - The core does the scheduling: gap-fill produces (entity, interval) work items, groups
    them up to `max_batch`, and runs them through one shared limiter per provider. On a
    rate-limit outcome the whole provider pauses (not just one request). After the
    declared number of consecutive rate-limit episodes or connection failures the
    provider raises `GlobalFailure`. Each work item is persisted as soon as it finishes,
    so a re-run after a stop resumes from the gaps.
  - **Circuit breakers** (both off by default, per provider, counted in completion order over
    *distinct entities*: an entity's retries count once). `RateLimitPolicy.max_consecutive_errors`
    raises `GlobalFailure` (naming provider, streak length and last message) after that many
    entities in a row whose final outcome is `error`, so a systemic failure isn't retried
    entity by entity across the universe. `max_consecutive_empty` does the same for `empty`
    (a provider incident or throttling disguised as "not found"); while an empty streak is open
    its outcomes are withheld from persistence, handed over when a non-empty outcome breaks the
    streak or the run ends below the threshold, and **not cached** when it trips (the
    attempts are still logged as `empty`, noting the breaker), so the next run asks again.
    The streak is provider-wide (shared by every dataset's `ensure` call), but each withheld
    `empty` is handed over, or logged on a trip, through the callbacks of the call that fetched
    it, so it is persisted under its own dataset. A call that fails for another reason takes back
    only its own withheld empties (logged, not cached); other calls' stay held.
    `ok` resets both streaks, `empty` the error streak, `error` the empty streak; rate limits
    and `unreachable` keep their own thresholds and leave these streaks alone.
  - **Normalise failures are entity errors.** If `normalise` (or the settled cut or version
    append) raises for an `ok` outcome, the store logs an `error` attempt starting
    `normalise:` (exception and payload hash), caches nothing for that item (no raw-response
    row, coverage or facts; the blob may stay) and does not retry it. Other entities are
    persisted as usual; once the provider level finishes, `SourceUnavailable` names the dataset,
    entity, provider and message.
  - **Settled data only.** For time-axis datasets the provider reports, per entity, the
    latest *settled* point (e.g. the last completed trading day in the exchange's
    timezone). Rows after it are not stored as facts and coverage stops there, so a live,
    still-changing bar never becomes an append-only version.
- **Facts are append-only.** Each row carries `provider`, `fetch_id`, `first_seen_at`, and
  `known_at`: the provider-reported publication time (e.g. filing date) when available,
  else `first_seen_at`. A re-fetch or renormalise that changes a row's canonical values **or
  its labels** (`repairs`, `quality`, `quality_reasons`) adds a new version, so restatements
  and relabels are both kept. Facts live in one DuckDB table per dataset, built from
  `Dataset.frame_schema` with typed columns (never JSON rows); bookkeeping columns (`fetch_id`, `first_seen_at`,
  `normaliser_version`, `version_seq`) don't count as a change. The latest version of a key is the one with the greatest `version_seq`, drawn from a store-wide sequence. Each `renormalise` run is logged; it keeps, per key, the row from the newest raw response, so restated keys add nothing when the normaliser is unchanged. `query` serves the first provider in the chain that holds any fact for the request, then applies `as_of` and quality filters (never falling through to a fallback because of them).
- **Facts tables gain columns, never lose them.** Opening a store adds any schema column a dataset's
  existing facts table lacks (`ALTER TABLE ... ADD COLUMN`, plain SQL; NULL on old rows until
  `renormalise` rewrites them). Columns are never dropped or retyped.
- **Coverage = interval sets** per (entity, dataset, provider, params). It records the
  *requested* ranges that were successfully fetched, not the returned dates, so
  weekends/holidays are not "gaps". Gap-fill fetches only the missing intervals, including
  holes in the middle.
- **Fetch-attempt log**: every attempt with outcome and timestamp. `empty` outcomes are
  cached with their own (shorter) TTL, so a delisted entity isn't re-requested every run.
  Errors are not cached.
- **TTL semantics** (pure logic in `lensgraph.sources.coverage`):
  - Settled coverage on a date axis **never expires**. Settled history changes only when
    the provider reports `restated_before` (earlier facts changed; coverage before that day
    is dropped so it is refetched) or through `renormalise`.
  - `Dataset.ttl` (e.g. prices 1 day, profiles 90 days) governs the **unsettled tail**
    (requested days after the last settled day) and **snapshots** (axis "none").
  - `Dataset.empty_ttl` governs `empty` outcomes. `error`, `rate_limited` and `unreachable`
    change nothing and are never cached.
  - **`expire(dataset, provider, entities)`** is the operator's way to force a re-fetch of stored
    snapshots (axis "none") before their TTL runs out. It clears `snapshot_at` and `empty_at` in the
    entity's coverage (every `params` variant), so the next `get`/`ensure` sees the snapshot as due and
    fetches it. Nothing else changes: raw responses and fact versions are kept, the re-fetch appends
    versions as usual, and `as_of` reads before it still see the old ones. A cached `empty` outcome is
    cleared too, so an expired entity is never answered from the empty cache. Entities with no stored
    coverage are skipped and counted as unknown; it returns the number expired. Date-axis datasets raise
    `ValueError`: their settled coverage never expires by design. Each call is logged (an `expirations`
    row: dataset, provider, time, count, unknown entities), as `renormalise` runs are. Only the
    `provider` named is expired; a fallback provider's own coverage is untouched.
  - Freshness is checked *per requested interval*, not as a global "fetched recently" gate.
- **As-of queries**: `query(dataset, entity, range, as_of)` returns the latest version of
  each key with `known_at` before the end of the `as_of` day (UTC); `as_of=None` is latest. Datasets whose provider can't supply real publication
  times are marked `pit_reliable = false`. As-of runs warn, or refuse via config, when a
  deterministic lens depends on them.
- **Read-only open** (`DuckDBSourceStore(..., read_only=True)`, `build_source_store(..., read_only=True)`):
  for viewers such as the web app's company page, which read the profile with `query` and must never
  take the write lock (a read-write open could block a campaign starting). It opens the file with a
  DuckDB read-only connection and runs no schema statement. `FileNotFoundError` if the file is
  missing, `StoreLocked` if another process holds it (an expected state while a campaign runs), and
  `ensure`, `get`, `expire` and `renormalise` raise `RuntimeError("read-only source store")`. `query`
  and the log reads work as usual. The caller opens it for one call and closes it.
- **Offline mode**: no fetching at all. Serve from the store or fail. Used in tests and
  for reproducible reruns.
- **Raw layer, then canonical layer.** Every provider response is kept verbatim and
  immutable (`raw_responses`: provider, request, payload blob, fetched_at, library version).
  Canonical facts are *derived* from raw by the adapter's `normalise()`, stamped with a
  `normaliser_version`.
  - When a new quirk is discovered and the adapter is fixed, `renormalise(dataset,
    provider)` rebuilds canonical facts from stored raw responses. **No re-download.**
  - This is the answer to "the data had to be corrected later".
- **Repairs and checks** run inside normalisation, declared per dataset/provider:
  - **Repairs**: deterministic, known fixes (e.g. pence → pounds, percent → fraction).
    They are applied and recorded per row in a `repairs` column (e.g. `["gbp_minor_unit"]`).
  - **Checks**: invariants that can't be fixed with certainty (e.g. a balance sheet that
    doesn't balance, a 100× day-over-day jump). The value is kept, and the row gets a
    `quality` status (`ok`/`suspect`/`rejected`) with reasons. `rejected` rows are
    excluded from queries by default. `suspect` rows are served, with reasons.
  - Downstream, an input carrying suspect rows lowers that input's sufficiency (and so
    coverage, lens weight and dossier confidence). It also surfaces as a `data_quality`
    warn flag that cites the check. Nothing is silently "fixed" beyond the declared repairs.

## Artifact store and run index

Everything a report or a future frontend needs:

- **Blob store**: content-addressed outputs (Parquet for frames, JSON for models), keyed by hash.
- **Run index** (DuckDB):
  - `runs` (id, config, started/finished, status, totals)
  - `node_results` (run_id, candidate, node, memo_key, output_hash, status, error,
    duration, cache_hit, `seq`: the row's position within its run, assigned on insert, never a DuckDB
    rowid; older files get the column added on open, a read-write open numbers their existing rows per run in
    stored order, while a legacy file opened read-only reads node rows in unspecified scan order)
  - `verdicts` (flattened LensVerdict per run/candidate/lens)
  - `dossiers`
  - `llm_calls` (tokens, cost, attempts, `rejections_json`: the JSON list of retry reasons; older
    index files get the column added on open): one row per model call made this run (cache hits
    record none); cost from the bundled genai-prices snapshot, NULL for unknown models
  - `plan_nodes`, `plan_edges`: the plan graph (node kind and scope; edge kwarg and optionality),
    written at run start so reports and live views can draw the DAG
  - Campaign tables (portable SQL; ordering is an explicit `seq` column, never a DuckDB rowid):
    `campaigns` (id, config, snapshot hash, status `running|ok|aborted|failed`, result hash),
    `campaign_runs` (the per-candidate-set runs, with batch and stage), `campaign_draws` (batch,
    stratum, candidate), `campaign_decisions` (candidate, stratum, batch, stage, outcome, rule,
    reason, run id). The `CampaignResult` is a blob; `campaigns.result_hash` points to it. The
    methods are the `CampaignIndex` protocol (`DuckDBRunIndex` implements it); restarting a
    campaign id discards that campaign's rows.
  - **Read-only access and reads.** `DuckDBRunIndex.open_read_only(path)` opens an existing file
    without running any schema statement (`FileNotFoundError` if missing; `StoreLocked` if another
    process holds it, an expected state for viewers). It adds `list_runs()` (by started_at, run_id)
    and `list_campaigns()` (by started_at, campaign_id; `[]` when the table is absent), and
    implements the `RunReader` protocol (`run_info`, `run_config`, `plan_graph`, `node_results`,
    `llm_calls`) and the `CampaignReader` protocol (`campaign_record`, `campaign_draws`,
    `campaign_decisions`, `campaign_runs`, all in seq order; `CampaignRecord` and `CampaignRunLink`
    are the models). On an index file written before the campaign tables existed these return
    `[]`, or `KeyError` for `campaign_record`, never a schema error.
- Any citable id resolves to a stored output: `(run_id, candidate, node[, field/item])` → blob.
  That is the drill-down path for "show me the prices behind this claim". Implemented in
  `lineage.resolve_citation`: it needs no table, because a verdict's provenance `input_hashes`
  name the blob behind each cite (`n`, `n.field`, `n[id]`); unresolvable cites raise
  `UnresolvedCitation`.
- Interfaces `BlobStore` and `RunIndex`. The blob store is a single fsspec-backed
  implementation (`FsspecBlobStore`) selected by URL: `file://` locally (`FileBlobStore`),
  `memory://` in tests (`InMemoryBlobStore`), `s3://` with `s3fs` installed. Encoding is
  the same everywhere (Parquet, JSON envelopes, no pickle). The run index is DuckDB;
  Postgres is later. The memo cache *is* the blob store plus an index lookup by memo_key.

## Assessment brief and post-panel review

Decided 2026-11-24 (design only; built in M3, used by campaigns in M7).

- **Assessment brief.** A run-level `AssessmentBrief` states what the assessment is for: purpose,
  horizon, priorities, out-of-scope. It is stated as facts, not a persona ("you are advising...").
  The core model is generic; domains supply fields or templates.
  ```yaml
  brief:
    purpose: "Screen listed equities for a long-only private portfolio"
    horizon: "3–5 years"
    priorities: ["capital preservation", "balance-sheet resilience", "avoid heavy dilution"]
    out_of_scope: ["short-term trading signals", "tax considerations"]
  ```
- **Lenses never see the brief.** Panel lenses assess the *candidate*; the brief judges *fit*.
  This keeps lenses independent evidence (no shared nudge moving every AI lens together) and
  makes panel verdicts reusable across briefs. If a priority needs measuring (e.g. dilution),
  add a component to a deterministic lens rather than putting the brief in a prompt.
- **Where the brief applies**, cheapest first: campaign population filters and strata;
  the acceptance policy (floors, veto rules); and the post-panel reviewer, for fit judgements
  that need reading rather than arithmetic.
- **Post-panel reviewer (`DossierReviewer`).** A separate tier, not a `LensNode` and never in a
  panel. It is a `consumes_verdicts` node that reads the finished dossier plus the brief (and
  optional macro context).
  - Output is a `DossierReview`: a narrative summary, fit to the brief, gaps ("what evidence
    would change this"), and flags from a closed list (e.g. `brief_conflict`). It has **no stance
    and no score**, and every statement cites verdict claims, flags or context ids under the
    same citation guard rail.
  - **It can demote, never promote.** It never changes `overall_stance`. Its flags act only
    through explicit acceptance rules, which the dossier records when they fire.
  - Anchoring risk: a reviewer shown the lens stances tends to echo them. For a summary that's
    fine; any independent fit judgement should be given the evidence and claims, not the stances.
  - Node name `review` (`Panel.reviewer` names the registered class; `panel_registry` wires it
    to the aggregator, and `Panel.targets()` adds it to the run targets). Citable ids:
    `verdict.<lens>`, `verdict.<lens>.claim[<i>]` (0-based) and `flag.<lens>.<code>`. Guard
    rails: unknown cites, flag codes outside the closed list, priorities outside the brief's,
    and any `fit` when there is no brief are retried, then the node fails (no fallback). The
    brief goes in the system prompt, the dossier in the user message; `show_stances=False`
    leaves stances out of the rendered dossier.
  - Citation rule: `DossierReviewer._system_prompt` appends the shared `REVIEW_CITE_RULE` to every
    reviewer prompt (the review-side counterpart of the AI lenses' `CITE_RULE`). It says to cite
    ids without the heading's brackets, keep the literal brackets of the claim index, copy ids
    exactly as listed and never invent sub-ids. Templates must not restate it.
  - Its memo key is the dossier hash plus the brief hash. Dossiers carry no `run_id`, so reviews
    rerun only when either changes.
- **Caching:** anything the brief is rendered into must include the brief's hash in its memo key
  and provenance. A template-only prompt hash would serve stale results under a new brief.

## Reporting: run view (one app, one contract)

Decided 2026-11-24. The end-of-run report and the future live view are **the same React app**
reading **the same data contract**.

- **Contract:** `RunView`, a pydantic model (run summary, plan graph, per-candidate `DossierRecord`
  and review, claim-to-citation refs, deduplicated cited values with frames as capped tables,
  LLM calls). Python owns it. A JSON Schema and **generated TypeScript types** come from it, with a
  drift test, so the UI can never silently disagree with the data.
- **Source of truth:** `run.json` (`RunView`), built from the run index and blobs alone, deterministic
  and diffable. A database or API later serves the same shape; nothing else is a second model.
- **Implementation (`lensgraph.view`):** `build_run_view(run_id, index, blobs, max_rows=200)`
  builds the `RunView` from the panel and aggregator named in `run_config`, dossiers and reviews
  via `node_result` and then blobs, and each verdict's cites via `resolve_citation`. A cite that
  cannot be resolved maps to `None`; it never raises. `write_run_view` writes `run.json` and
  `data/run.js` (`window.__RUN__ = <same JSON>;`).
  - Cited values are deduplicated under `CitedView.id` (`<source_hash[:16]>:<cite>`). Frames and
    lists of models become `TableData` (the last `max_rows` rows, `truncated` set); everything
    else is `json_value`. Non-finite floats become null and datetimes ISO strings.
  - `run.json` is byte-deterministic (sorted keys). `RunSummary.llm_cost_usd` is `None` if any
    call's cost is unknown. `RunSummary` status and UTC times come from `RunIndex.run_info`
    (`RunInfo`); each `DossierRecord.created_at` is the run's `finished_at`, else `started_at`,
    and a run with neither is an error (times are never invented). Wall-clock times are the only
    volatile fields, so tests pin them in the index before comparing views.
  - **Units:** the builder formats cited values from each verdict's `Provenance.cite_units` with
    `format_value` (no domain import): `CitedView.display` (field -> string, model/field/item
    cites) and `TableData.units` (column -> unit id) with `display_rows` (formatted cells, a row
    giving `prefix_field` its sibling). Raw values stay in `rows`/`json_value`; the UI shows the
    display strings, sorts on the raw values and adds unit ids to headers, so there is no second
    formatter in TypeScript. A cite without `cite_units` has no display (old runs render as before).
  - Claim and flag cites are resolved into `cited` (`ClaimRef`, `FlagRef`); a review's cites name
    verdicts, claims and flags rather than stored values, so they are left unresolved.
  - Types: `scripts/gen-types.mjs` (Node, `pnpm dlx json-schema-to-typescript`) writes
    `src/types/run-view.ts` with the schema hash on its first line; `test_view_schema.py`
    compares that hash with `lensgraph.view.schema.schema_hash()` and checks the committed
    `fixtures/toy-run.json` (`LENSGRAPH_REGEN_FIXTURES=1` rewrites it), so Python tests need no Node.
- **`LineChart`** (`lensgraph.charts`) is a core value type (title, shared `x` dates, named
  `series` of floats or null, optional `y_label`) that a node may output and a claim may cite.
  Its view rendering arrives in M5.5.
- **App:** `packages/lensgraph-ui` (React + TypeScript, Vite). UI components are **MUI** (Material UI)
  with **MUI X DataGrid, community edition** (MIT; no Pro features) for tables, and one theme
  (`src/theme.ts`) with light and dark palettes that follow `prefers-color-scheme`; status colours
  (verdict chips, plan nodes) are defined once there. Pages: run summary with a sortable, filterable
  candidate table, the plan graph (React Flow with a dagre layout, coloured by node status), and
  candidate pages (verdict and review cards) with claim-to-cited-data drill-down; cited tables are
  read-only DataGrids and JSON is a monospace block. LLM text is always rendered as text.
  - **List-first navigation (scales to hundreds of candidates):** the summary's candidate grid is the main
    list: quick search, column filters, sorting, and preset chips ("Failures", "Review flags",
    "Contested", "Thin evidence"; thresholds are named constants in `src/presets.ts`; chips combine with
    AND). Rows are virtualised; the community grid pages at 100 rows and the footer shows the row count.
    The list state is kept in the hash query (`#/?sort=share:desc&q=S1&preset=flags&f=field|op|value`),
    so it survives navigation and can be shared. One pure function, `orderedCandidateIds(view, listState)`
    (`src/listOrder.ts`), defines the order; the grid runs in server sort/filter mode and shows exactly
    that order. A candidate page has "Back to list" and Previous/Next (with "12 of 87") that walk the
    same order and carry the list state. The app-bar Autocomplete is a secondary "jump to id" (id,
    overall stance, failure/flag icons).
  - **Two-level plan graph:** the Plan graph tab is the *run level*: one node per node name (edges
    deduplicated by name), each showing its kind and status mix ("97 ok · 3 failed") with a thin stacked
    bar in theme status colours; shared nodes are marked; clicking a node opens a panel listing the
    candidates per status, linking to their pages. Each candidate page has a collapsible *candidate
    level* "Graph" section with only that candidate's node instances plus the shared nodes, coloured by
    status. Node cards carry React Flow Handles (without them no edge is drawn).
  Hash routing (works on `file://`); one store (`src/store.tsx`) fed by the `DataSource`; the plan
  graph is described below. Cited
  values render by `kind` through a hook (`renderers`) that domains extend. Built with
  `pnpm bundle` (Vite single file; emotion injects the styles at runtime); `lensgraph.view.install_app(out_dir)`
  copies the committed bundle (`view/app/index.html`) into a report folder. `BUILD_INFO.json` holds a
  hash of the UI sources (`src/**` plus the build config files, not tests), which `test_view_app.py`
  recomputes, so a UI change without a rebuild fails pytest.
  - **Layout:** `src/` is app code only. Tests live in `tests/unit/` (vitest, mirroring `src/`'s
    folders, with `setup.ts` and `helpers/`); `tests/e2e/` (Playwright) arrives with TASK-22.
    `pnpm typecheck` covers app, build config and tests (`tsconfig.json`, `.node.json`, `.test.json`).
- **Data sources:** the app reads through a `DataSource` interface. `EmbeddedSource` reads
  `window.__RUN__` from `data/run.js` (so the report opens from `file://`, where browsers block
  `fetch`). `FetchSource` reads `run.json` over HTTP. A later `LiveSource` subscribes to run events.
- **Static report:** a folder with the single-file app `index.html`, `run.json` and `data/run.js`;
  no server, works offline, archivable.
- **Live view (later):** run events folded over an empty `RunView` give exactly the final `run.json`,
  so the live view is the report watched as it fills in. See the live-view sketch task.
- **Python users never need Node:** the built bundle is committed into the Python package, with an
  up-to-date check in the Python tests. Only UI development needs Node (pnpm).
- **Cited value renderers:** cited values carry a `kind` and table/JSON payloads, rendered through
  the `renderers` hook by kind. A cited `LineChart` (a whole input or a model field) resolves to kind
  `chart`; `CitedView.chart` holds it (dates as ISO strings, missing y values as null) and the app draws
  it with MUI X Charts: one line per series, date axis, legend, tooltip. A cited model whose fields are
  all scalars (kind `model`, `json_value`) is drawn as a field/value table; nested models stay a JSON
  block. Both are generic: domains only output `LineChart`s and models, and need no app code.

## Campaigns

A generic outer loop around the per-candidate graph. It is the first "downstream,
cross-candidate" consumer of dossiers. The contracts live in `lensgraph.campaign` (M7.1); the
allocation maths (M7.2) and the loop, `acampaign` in `lensgraph.campaign.loop` (M7.5).

```python
class CampaignSpec(BaseModel):
    population: RegisteredRef            # registered Population class + params (filters live here)
    strata: str                          # a CandidateRef.attrs key the population fills
    quotas: Quotas                       # total_min, mode: equal | proportional | explicit,
                                         # per_stratum_min (explicit only), per_stratum_max
    stages: list[Stage]                  # cumulative lens sets or node stages, each with a gate policy (optional on lens stages)
    acceptance: RegisteredRef            # registered DossierPolicy over the last stage's dossier
    review: ReviewRule | None            # reject-only post-acceptance review (reviewer + flag codes)
    budget: Budget                       # max candidates evaluated, max LLM cost, max wall time
    batch_size: int
    seed: int
    prior: BetaPrior                     # Beta(alpha, beta) prior on each stratum's pass rate
```

- **Stratum = a candidate attr.** `strata` names a `CandidateRef.attrs` key. The population fills
  it; members without it are excluded at snapshot time, with a reason in
  `PopulationSnapshot.excluded`. There is no stratum-key registry. `PopulationSnapshot.notes` holds
  population-level remarks that are not exclusions (e.g. an uncovered country); it is part of the hash.
- **A lens stage is a cumulative lens set.** Lens stage k runs the panel over the lenses of the lens
  stages among 0..k (`CampaignSpec.stage_lenses(k)`; node stages add none, earlier lenses are cache
  hits) and its gate reads that partial dossier. A lens may appear in only one stage. The last stage
  (a lens stage) has its dossier go to acceptance.
- **A node stage** lists `nodes` instead of `lenses` and requires a gate that is a `NodePolicy`.
  It runs only those nodes (and their inputs; a memoized node is a cache hit in later stages, a `memoize = False` node is recomputed there) for the survivors, with no panel,
  so it costs no LLM call of its own, and its gate reads their outputs; the rejection is recorded
  as `stage[k]` like any gate. A candidate whose stage node failed is rejected `run_failed`. The last
  stage must be a lens stage (acceptance reads its dossier). A `NodePolicy` on a lens stage, a
  `DossierPolicy` on a node stage, a node unknown to the registry or a gate naming a node not in
  its stage is a setup error. Population filters still run in the snapshot.
- **Policies are registered pydantic classes with params** (`RegisteredRef(name, params)`):
  populations (`Population`) and dossier policies (`DossierPolicy`, used for gates and
  acceptance). `CampaignRegistry` resolves them; an unknown name or a bad param raises
  `ParamsError` when the campaign loads, so typos never pass silently. Three generic built-ins
  ship in `default_campaign_registry()`: `EvidenceFloor` (floors on `direction` and
  `evidence_share`, plus rejecting flags) and `LensGate` (reject on one lens's low stance,
  failure or abstention). A third, `MetricGate` (`NodePolicy`; `node`, `field`, `reject_below`,
  `reject_at_or_above`), gates a node stage: it rejects on one numeric field of a pydantic node
  output, a missing (None) value passes, and its node and field are checked at setup. It is generic
  (any calc node's output model), so finance metrics live in config, not in `lensgraph`.
- **`CampaignConfig`** is the YAML file: the `RunWiring` it shares with `RunConfig` (`registry`,
  `services`, `sources`, `brief`, `report`), `nodes`, `limits`, `profile_override`, an optional
  `campaign_registry` ("module:attr"; default registry otherwise) and the `campaign:` spec.
  Unknown keys are rejected.

Loop (`acampaign`):
1. Setup, before any fetch: every registered name (population, gates, acceptance, reviewer class,
   stage lenses in the node registry, `reject_on_flags` among the reviewer's flag codes) is
   validated; a bad one is a `ParamsError` naming it. The source store is built once from
   `sources` and shared by the snapshot and every run. The snapshot is stored as a blob (its hash
   goes to `start_campaign`); members without the `strata` attr move to `excluded` ("no <attr>"):
   they are in the snapshot, never drawn. Explicit quotas whose `per_stratum_min` sum is below
   `total_min` are a `ParamsError` (they could never report a shortfall).
2. Until stopped, one batch at a time. Before each batch, stop with the first that holds:
   `quotas_met`, `budget_evaluated` (evaluated = candidates drawn), `cost_unknown`,
   `budget_cost`, `budget_wall_time`, or `exhausted` (`allocate` returns all zeros).
   - **allocate** the next batch across strata in deficit, sized by
     deficit ÷ estimated pass rate (Beta prior, updated by observed pass/fail per stratum),
     capped by remaining budget
   - draw seeded samples without replacement
     (`lensgraph.campaign.allocate`: `stratum_targets`, `pass_rate`, `allocate`, `draw_order`.
     A stratum requests `ceil(deficit / posterior pass rate)`, capped by its undrawn members;
     requests scale down to `min(batch_size, remaining evaluations)` by largest remainder, every
     requesting stratum getting at least 1 while the cap allows. Each stratum's members are
     shuffled once by `random.Random(hash(seed, stratum))` and drawn in that order.) Because a
     batch is sized by pass rate, a stratum can end a little above its target.
   - a node stage k is one `arun` over the batch's survivors with `targets` = the stage's nodes and
     no panel; its `NodePolicy` gate reads their outputs, and a candidate whose node failed is
     rejected, rule `run_failed`. The nodes are computed there (cache hit false); a memoized one is a memo cache
     hit in the later lens stages (`test_node_stage_nodes_are_computed_once_and_reused_by_later_stages`),
     a `memoize = False` one is recomputed there from its cached inputs.
   - a lens stage k is one `arun` over the batch's survivors with the panel of `stage_lenses(k)`; its
     gate's decision (`stage[k]`; a stage without a gate records a pass, rule `no_gate`) removes
     the rejected. A candidate with no dossier (the aggregator failed) is rejected, rule
     `run_failed`. The last stage's survivors go to the acceptance policy (`acceptance`).
   - review (reject-only, when set): one more `arun` over the accepted with all lenses and the
     reviewer (dossiers are cache hits). A flag code in `reject_on_flags` rejects (`review`, the
     codes and flag texts as reason); a failed review rejects (`review_failed`). Rejected
     candidates are never reviewed.
   - record every draw and decision (and each run, with its batch and stage) as it happens
3. Budget semantics. After each run the `cost_usd` of its `llm_calls` is added to the spend. The
   cost cap is checked between batches, so the last batch can overshoot it by at most one
   batch's cost. An unknown price (`cost_usd` NULL) while `max_llm_cost_usd` is set stops the
   campaign (`cost_unknown`): a cost is never guessed; without a cap unknown prices count as 0.
   The wall clock starts when `acampaign` starts, so a slow population snapshot counts against
   `max_wall_s`; it is injectable for tests.
4. Output (`CampaignResult`, saved as a blob and recorded by `finish_campaign`): accepted set,
   per-stratum stats (drawn / rejected at which stage / accepted / pass rate), every draw and
   decision, the run ids, and a **shortfall report**: each stratum below its target is
   `exhausted` (no undrawn members) or `stopped` (a budget ran out first). Quotas are never
   relaxed silently. Optional explicit relaxation policies (e.g. borrow from
   other strata) are opt-in.
5. Abort and resume. `arun` opens and closes `index.duckdb` per run (one writer), so the loop
   opens it only briefly between runs. A `RunAborted` marks the campaign `aborted` and
   re-raises; rerunning resumes from the memo cache, and the same seed gives the same draws.
6. Observer. `acampaign(..., observer=)` passes it to every `arun` and itself calls
   `campaign_started(record)` after `start_campaign`, `draws_recorded(id, draws)` after each
   `record_draws` (that batch's draws), `run_linked(id, link)` after `record_campaign_run`,
   `decisions_recorded(id, decisions)` with the flushed tail after `record_decisions`, and
   `campaign_finished(record)` after `finish_campaign` on every exit path (ok, aborted, failed).
   All records are read back from the index (see Execution, observer hook).

**Output and CLI** (`lensgraph.campaign.report`, `lensgraph.cli`):
`lensgraph campaign CONFIG [--store DIR] [--profile NAME] [--offline] [--no-report] [--path DIR]...`
loads the `CampaignConfig` and registries (`campaign_registry`, else the default) and runs
`acampaign`, printing `progress_line` after each batch
(`batch 3: drew 20 (Energy 4, ...) | accepted 17/50 | evaluated 60/400 | cost $1.20/$20.00`). At the
end it prints the store, then `render_campaign_text`: a header (campaign id, snapshot
hash, stop reason, evaluated, accepted, cost), a fixed-width per-stratum table (target, available,
drawn, rejections per stage / acceptance / review, accepted, pass rate), a `Shortfall` section
(stratum, accepted/target, reason) or `Quotas met`, and the review rejections with their reasons. It
writes `<store>/campaigns/<campaign_id>/campaign.json` (the `CampaignResult`). Unless `--no-report` or
`report.enabled: false`, it also writes the normal run-view report (`<store>/reports/<run_id>`, or
`report.out_dir/<run_id>`) for each batch's last-stage and review runs only, never the gate stages,
and prints their paths. `--profile` and `--offline` act as in `lensgraph run`. Exit 0 for every stop
reason, a shortfall included (a shortfall is a result); a `RunAborted` prints what finished and exits 3;
a config, registry or params error is a one-line exit-2 error. `lensgraph campaign-report CAMPAIGN_ID
[--store DIR]` re-renders the text from the stored result blob. A campaign page in the run view and
live events stay parked.

**Acceptance is deterministic; review only demotes** (decided 2026-11-24). The acceptance
policy decides. The post-panel reviewer (see Assessment brief and post-panel review) runs only
on candidates that already passed it, and its flags can turn an acceptance into **reject**
(`ReviewRule.reject_on_flags`), never the reverse. Outcomes are `pass` or `reject` only: there
is no "refer" / "needs human review" outcome (it may come later). Quotas count only accepted
candidates. Per-stratum stats record "rejected by review" with reasons. Rejected candidates keep
their dossiers, so backtests can check whether review rejections predict anything.

Memoization makes re-running a campaign with changed quotas cheap: previously evaluated
candidates are cache hits.
