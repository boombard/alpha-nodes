# AI nodes and model profiles

Guard rails for nodes that call an LLM (`AINode`): citations, data limits, context assembly, rendering, output validators and variants; and the model profiles, credentials, usage limits and output caps. Hard rule: AI nodes never produce numbers used in scoring: financial figures (ROIC, P/E, yields, ranks) come from deterministic calcs, never from a model. AI judgement may set allocation parameters such as caps or proportions, with reasons and cited inputs recorded (user ruling 2026-12-20).

## AI nodes (guard rails)

- `AINode` subclasses declare: inputs (as for any node), `prompt` (template file
  path), `variants` (optional named alternative prompts), `flag_codes` (optional closed list of
  flag codes). Retries are per profile (`max_retries`). The model
  comes from a **model profile** (below), overridable per lens in run config.
- Output must pass schema and citation validation, or the node fails. There is no placeholder or fallback verdict, anywhere (retries, usage limits and output caps all fail the node).
- Guard-rail messages name the problem and what is valid: unknown citation ids come with the full
  list of valid ids, and an id written as `[x]` where `x` is valid adds a hint ("cite 'x', without
  brackets"); an id `p.y` whose longest dotted prefix `p` is valid hints "cite 'p'"; an id
  `p.<name>_rank` where the bare `<name>_rank` is citable hints to cite that bare id (a rank id
  stands alone). Ids are still matched exactly: the bracketed, suffixed or prefixed form is
  rejected, never normalised. A claim with a computed number (lens `computed_number_patterns`) is
  told the allowed form: quote the cited field's value exactly (e.g. `<field>` 12.8) or drop the
  number. A lens template may use `{{ max_claims }}` to state the claim limit beside its claims
  rule.
- **Rejections are recorded.** Every retry is kept with its reason, taken from the pydantic-ai
  message history: schema validation errors (`field: message`) and guard-rail `ModelRetry`
  messages. Each text is cut to 300 characters; no extra LLM call. They go into
  `Provenance.rejections` (empty when the first answer passed) and the run index, so a run can be
  queried for why calls were retried, even when they finally succeeded. A call that exhausts its
  retries still fails the node with the last rejection in the error.
- **A failed call keeps its evidence.** Exhausted retries or a usage limit raise `AICallFailed`
  (an `UnexpectedModelBehavior` and a `lensgraph.types.FailureMeta`). Its `meta` (model,
  model_settings, attempts, rejections, input and output tokens, `reason`: `retries_exhausted` or
  `usage_limit`) is summed from the run's captured messages and copied by the executor onto the
  failed node's `NodeResult.meta` (so into the run index; the executor stays AI-agnostic). A failed
  call that names a model also becomes an `LLMCall` (`cost.llm_calls_from_result`), so the campaign
  budget counts what it spent. Failures are still never memoized.
- One model call per lens run by default; `samples = N` repeats it (see Repeated sampling below).
- In as-of runs, AI nodes are skipped by default (`ai_in_backtests: false`). If enabled,
  `provenance.backtest_valid = false`.
- Token usage and cost are recorded per call, and are aggregable per run and per campaign.
- Dossiers from different profiles shouldn't be mixed when comparing runs. The run records its profile(s).

### Repeated sampling

Agreement across repeated samples is a better uncertainty signal than a model's self-stated
confidence, so an AI lens has a param `samples: int = 1` (>= 1). It is a node param, so it is in
the memo key. With `samples = N`, `AINode` makes N independent guarded runs, concurrently
(`asyncio.gather`; `combine_samples` folds them). Each run passes the citation and schema guard
rails on its own; one that exhausts its retries fails the node, as with a single run. The prompt
dump is written by the first run only (the prompt is the same for all).

- If more than half the runs abstain, the verdict is abstained (the first abstain reason).
- Otherwise, over the ok runs: `stance` is the mode, a tie going to the tied value nearest the
  median of the ok stances (then the lower); `stance_mean` is the mean; `stance_spread` is the
  population standard deviation; `provenance.stance_samples` lists every ok run's stance in order.
- Claims, flags, data notes and conviction come from the first run whose stance equals the mode.
- Tokens, attempts and rejections are summed or concatenated over all runs (cost scales with N).

`samples = 1` is exactly one call, with `stance_spread = None` and no `stance_samples`. The
dossier reviewer is not sampled. Choosing N for a shipped config is a config decision, not a default.

### Data notes

The answer may carry `data_notes`: a bounded list (`max_data_notes`, default 3;
each at most `max_claim_chars`) of plain statements of data limits (short or stale history, a
missing field, a date mismatch). They need no citations and have no direction. They go to
`LensAssessment.data_notes` and `LensVerdict.data_notes` (so into the run index and report
data) and never enter stance, weights or aggregation.

The system prompt's "Answer limits" line names `max_data_notes` next to max claims and claim
length, and the JSON schema keeps it as `maxItems`. An answer with too many notes is retried with
an actionable hint ("too many data notes: 4, at most 3 allowed. Merge related notes into one or
drop the least important until there are 3 or fewer"), which is also the recorded rejection text.
This is checked by a field validator rather than the schema's `max_length` so the text is readable.
The answer is never truncated.

`AINode._system_prompt` appends one shared, domain-neutral rule (`DATA_LIMIT_RULE`) after
`CITE_RULE`: short or stale history, missing fields and currency or period mismatches are not
evidence about the candidate; they lower conviction and may raise a data-quality flag, but are
never a claim, and the model puts them in `data_notes`. `CITE_RULE` forces every claim to be
directional, so without `data_notes` the model had nowhere else to put them. Templates must not
restate either rule. The depth note that tells the model how much history it has is described in
[verdicts.md](verdicts.md), Coverage and depth.

### Data-limit guard rail

A claim whose text matches a data-limit pattern is rejected with a
`ModelRetry` ("move it to `data_notes`"); the output is never edited or stripped. The patterns
are case-insensitive regexes: `DATA_LIMIT_PATTERNS` holds domain-neutral defaults (period
counts against wanted, short history, staleness, null or missing inputs, date and currency
mismatch), and a lens extends them with the `data_limit_patterns` class variable. They are
narrow on purpose: a fact about the company ("revenue fell in each of the last four years")
passes. Exhausted retries fail the node like any other rejection.

### Framework data-quality flag

`thin_history` is computed by the framework, never emitted by
the model (the guard rail rejects the code, whatever `flag_codes` says). For each input with a
`DepthRequirement` it is raised when the input has fewer items than `desired` and also fewer
than the provider's declared `history_limit` for the input's `source_dataset`; with no declared
limit it falls back to fewer than `desired`. So depth the provider cannot supply raises no flag.
The depth note agrees with the flag (`AINode._depth_notes`): at or above the declared limit but below
`desired` it reads "N items, the most the data source supplies (M desired); not a shortfall", and the
lens templates say such a note does not lower conviction. Otherwise a known provider maximum would be
counted twice, once in coverage and once in conviction (TASK-189). Below the limit, or with no declared
limit, the note keeps its "N of M desired items" text.
Severity is `warn` at or below the requirement's `minimum`, else `info`. The flag carries no
citations and coverage is unchanged.

### Computed flags

A lens may raise flags in code: it lists their codes in `computed_flag_codes` and returns them from
`computed_flags(inputs)`, which `AINode.assess` appends to the model's answer next to `thin_history`.
Use it for a flag whose trigger is a fixed threshold on an input field, so the model can neither miss
nor invent it. The guard rail rejects these codes from the model (retry, like `thin_history`), and a
code may not be both a model code (`flag_codes`) and a computed one: the lens fails to construct.
A computed flag cites the field it read. First use: `quality_value`'s `dilution` (design/finance/lenses.md).

### Not-applicable pre-check

`LensNode.not_applicable(inputs)` returns an abstain reason before
coverage and before `assess`, so an AI lens abstains at no model cost. The default never
abstains; a lens overrides it (finance: `quality_value`, by industry).

### Context assembly

Every input is rendered into the prompt under a **citable id**:
- node-level (`momentum`, `fundamentals`)
- item-level for collections (`news[<item id>]`)
- field-level for calc outputs that expose named fields (`quality_metrics.roe_5y_mean`);
  mapping-typed fields (`n.field_periods`) are citable too
- column-level for frames (`annual_fundamentals.net_income`): the cite is the whole column.
  The frame's block has no per-column blocks; its header line `Cite a column as x.<column>: ...`
  lists the valid ids. Lineage resolves such a cite to kind `frame` with the frame cut to that
  one column. (Models cite columns this way naturally; each such cite used to cost a retry.)

The set of citable ids is computed by the framework, not the prompt author. Inputs with nothing
to show (an `Absent`, or an empty list) are rendered as `NOT AVAILABLE` and are not citable, even
though `citable_ids` lists their node-level id.

The user message is built by `AINode.render_inputs(inputs, depth_notes)`. The default is
`render_context` with the bound units and frame indexes. A lens overrides the hook to lay some
inputs out differently (finance: `quality_value` renders its ten sector ranks as one table). An
override changes only the text: citable ids still come from `citable_ids`, unavailable inputs must
still read `NOT AVAILABLE`, and the text is part of what the model sees, so a change invalidates that lens's cached verdicts.

### Rendering

Every citable id appears once with its value:
- A model input's node-level block carries only the fields that have no block of their own
  (nested containers); when there are none it is a one-line header. Fields are not repeated
  in both a node-level JSON and a per-field block.
- A frame renders as row-per-period CSV unless its frame model declares an index column
  (`class Config: metadata = {"index": "<column>"}`; `frame_index_of`). An indexed frame renders
  **metric-major**: a markdown table with one row per field and one column per index value,
  `—` for a missing cell, and columns equal in every row moved into a "Same in every column"
  note (only when 2 or more rows remain, and never for a column with a declared unit or an
  all-null column). A prefix or suffix shared by a row's cells (`USD`, `bn`) moves into that
  row's `unit` cell; when the rows hoist more than one distinct scale, one note line
  (`MIXED_SCALE_NOTE`) under the "One column per" line says each row has its own scale and values
  on different rows are compared only after applying it (this alters rendered text, so it
  invalidates cached verdicts of lenses with indexed frames via the memo salt, as intended).
  Cites remain whole columns (`annual_fundamentals.revenue`), not per-row ids. A frame whose
  index values are not unique falls back to CSV. The declaration is part of the lens memo salt.
- Numeric fields with a unit are formatted from that unit ([glossary-units.md](glossary-units.md), Units).
- Static content (rubric, instructions) goes first in the prompt so provider prompt caching
  applies across candidates. The data dictionary follows it ([glossary-units.md](glossary-units.md), Data dictionary in AI prompts).

### Output validators

The LLM-facing output schema is a **subset** of `LensVerdict`: stance, conviction,
claims, flags (plus `data_notes`). The framework fills lens, status, coverage, score, provenance.
Validators raise `ModelRetry` with a precise message:
- every claim has at least one cite
- every cite is in the citable set
- flags use known codes (if the lens declares a code list)
- no data-limit claim (see Data-limit guard rail)

### Image input

`call_structured` takes optional `images: Sequence[tuple[bytes, str]]` (bytes, media type), sent after the
text message as pydantic-ai `BinaryContent`. It is generic: the caller's prompt and validator say what the
images mean, and the guard rails (profile, usage limits, retries, no fallback) are unchanged. The first user
is the finance holdings import, which reads broker screenshots in one call
([../finance/portfolio.md](../finance/portfolio.md), Holdings import). Provenance stores image hashes,
never the images.

### Variants

Variants let you A/B prompts via config (e.g. `quality_value: {variant: buffett_persona}`).
The variant is part of the memo key and the provenance. An undeclared variant name is a
`ParamsError` at plan time, never a silent fallback to the default prompt.

### Prompt dump

Debug aid, opt-in: runs store only the prompt hash, never its text. When the
services carry a `prompt_dump` directory (CLI `--dump-prompts DIR`), each AI call that
runs (lenses and the reviewer) writes `DIR/<node>/<candidate id>.system.md`, `.user.md` and
`.schema.json` (the output JSON schema the model is given) before the call, and `.output.json`
(the validated answer) after it. Use it to feed the same realistic prompt to other models. It
changes no output and no memo key, so a memo hit dumps nothing: invalidate the node.

## Model profiles (user decision: cheapest by default; local and API both supported)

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
- **Credentials fail fast.** `ProfileRegistry.require_credentials(names)` raises
  `MissingCredentialsError` (a `ValueError`) naming each profile and the API-key variable its
  provider needs (`PROVIDER_KEY_ENV`: `anthropic` -> `ANTHROPIC_API_KEY`, `openai` ->
  `OPENAI_API_KEY`, `google-gla` -> `GOOGLE_API_KEY`; `ollama` and other local providers need none;
  a model override needs none). The `lensgraph` and `alpha-nodes` `run` and `campaign` commands call it, after
  loading the wiring and before any work, for the profiles of the AI nodes (and reviewer) in the
  plan (`--profile`, else the node's `profile` param, else its class default): exit 2 with the
  message. Without it every AI node would fail inside the run and a campaign would finish
  "successfully" with every candidate rejected at $0.00. `alpha-nodes serve` starts no run, so it
  does not check.
- Each profile may carry `usage_limits` (request and token ceilings for one call, retries
  included; defaults `request_limit = max_retries + 2`, plus `total_tokens_limit = 50_000` for
  `quality` and 75_000 for `dev`). Exceeding one raises pydantic-ai's `UsageLimitExceeded`, which
  fails the node like exhausted retries (as `AICallFailed`, `reason` `usage_limit`); there is no
  fallback. `dev` has the higher cap because a normal call is about 10k input tokens and each retry
  resends them all, so a 3-attempt call reached 35-46k and some hit 50k. Model and effort are
  unchanged. The limits are **not** part of the fingerprint: a cap only decides whether a call
  succeeds and failed calls are never memoized, so it cannot make a cached answer stale.
- **Output caps.** Output (thinking included) was about 40% of the cost in the first demo, and
  a first-time pass wrote about 1,800 output tokens, one retry 2,600, two retries 4,300, which
  sets the numbers below. Three caps, all on the profile or the AI node so every AI node gets them:
  - per response, `settings["max_tokens"]`: `dev` and `local` 2,500, `quality` 4,000. Thinking
    shares it. The Anthropic models used here take adaptive thinking, which sends no fixed
    `budget_tokens`, so there is no budget to fit inside it. A response that hits it is truncated and
    fails schema validation (and is retried).
  - per call over all retries, `UsageCaps.output_tokens_limit`: `dev` and `local` 6,000,
    `quality` 10,000. Exceeding it raises `UsageLimitExceeded`, which fails the node.
  - what the model writes: an AI lens answer carries at most `max_claims` claims (default 5) of at
    most `max_claim_chars` characters each (default 300), and at most `max_data_notes` data notes
    (default 3; see Data notes). The bounds are node params, go into the output JSON schema
    (`assessment_schema`) and are stated in the system prompt's "Answer limits" line (claims,
    claim length and data notes), so a longer answer fails validation and the model knows the
    limit up front.
  - the **cite rule**: `AINode._system_prompt` adds one shared rule (`CITE_RULE`) after the template:
    evidence headings are `### [id]`, cite the id without the brackets, only ids of the headings
    shown can be cited, a heading's id covers everything under it (never a `.field` or column
    suffix), every claim needs a citation, and a claim's direction is +1 or -1, never 0 (a neutral
    fact is left out). The direction meaning is also the description of the `direction` field in
    the output schema (`assessment_schema`). Templates must not restate it. The reviewer has its
    own `REVIEW_CITE_RULE` ([review.md](review.md)).

  Hitting any cap fails the node: no fallback, no partial verdict. Changing the caps or the prompt
  line changes profile fingerprints and prompt hashes, so cached AI verdicts miss once.
