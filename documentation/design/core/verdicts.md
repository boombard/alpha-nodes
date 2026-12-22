# Verdicts, dossiers and deterministic lenses

The output models (`LensVerdict`, `Dossier`), coverage and depth, lens weight, aggregation, and how deterministic lenses score.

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
    error: str | None                              # failure message, or the abstain reason
    abstain_kind: Literal["not_applicable", "missing_data"] | None
                                                   # abstained verdicts only; None on an abstained
                                                   # verdict validates as "missing_data"; any kind on
                                                   # ok/failed is an error
    provenance: Provenance                         # model, prompt hash/variant, input hashes,
                                                   # attempts, tokens/cost, as_of, backtest_valid,
                                                   # stance_samples (AI lenses: one per ok sampled run),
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

`LensVerdict` and AI lens answers also carry `data_notes` (see [ai-nodes.md](ai-nodes.md), Data notes).

Principles:
- **No run ids inside node outputs, dossiers included.** Memoized outputs must depend only on
  their inputs. A dossier stamped with `ctx.run_id` would come back from the cache carrying the
  previous run's id, and its content hash would change every run, so downstream nodes (reports)
  would never cache-hit. Run identity lives *around* outputs: the run index (`dossiers` keyed by
  run_id and candidate), `RunResult.run_id`, and at export time a wrapper
  `DossierRecord(run_id, created_at, dossier)` built outside the graph.
- "abstained" ≠ "neutral stance 0".
- **Abstention kinds (user ruling 2026-12-22).** An abstention is `not_applicable` (the lens does
  not apply to the candidate at all) or `missing_data` (it should apply but lacked data). The
  kind is a field on the verdict, not a new status, so old stored verdicts (no kind) read as
  `missing_data`. Aggregation and lens gates treat the kinds differently (below, and
  [campaigns.md](campaigns.md), Campaigns).
- No 0–100 confidence from LLMs. Use 3-level conviction, plus the framework-computed coverage.
- The domain layer supplies stance labels (bearish…bullish; reject…advance).
- Stances are stored as data (not prose), so later analysis can score lenses against outcomes.

### Critical inputs and minimum coverage

A `LensNode` has two params: `critical_inputs` (a set of
input names it can't judge without) and `min_coverage` (0..1, default 0). A name not among the
lens's inputs is rejected at plan time (`ParamsError`, like `weight_overrides`). In `run`, after
coverage and `input_sufficiency` are computed and *before* `assess`, an unmet threshold gives an
`abstained` verdict (not `failed`: missing data is a legitimate outcome, and the aggregator gives
abstentions weight 0). The kind is `missing_data` for this and every abstention below except the
`not_applicable` hook. A critical input with sufficiency 0 (absent, empty, or below its depth
minimum) wins: `critical input '<name>' unavailable` (first in sorted order; more are counted,
`(+1 more)`). Otherwise coverage below `min_coverage` gives `coverage 0.40 below minimum 0.60`.
The verdict keeps the computed coverage and `input_sufficiency`, has no stance, conviction or
claims, and its provenance holds only `lens_version` and `input_hashes`: no model call happened,
so an AI lens spends nothing. Both params are part of the node's params, so changing them
changes the memo key. Not built: suspect rows lowering sufficiency.

Two pre-check hooks on `LensNode`, both run before coverage and before `assess` (so an AI lens
makes no model call), both returning a reason string or None (the default):
- `not_applicable(inputs)`: the lens cannot apply to this candidate. Abstains with kind
  `not_applicable`; it wins over everything below.
- `missing_data(inputs)`: a domain-specific missing-data reason. Abstains with kind `missing_data`;
  runs before the critical-input and coverage checks.
An abstention returned by `assess` itself (an AI model abstaining, or a deterministic lens with no
components) is `missing_data` too.

### Coverage and depth

**Coverage** is computed by the framework as the mean over declared inputs of input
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
history limit (`ProviderCapabilities.max_history`, see [source-store.md](source-store.md)), the note adds it:
"annual_fundamentals: 3 of 8 desired items; the data source supplies at most 4", so a provider
limit is not read as a weakness of the company. The lens reaches it through the `sources`
service (`SourceStore.history_limit(dataset)`; an unknown dataset is a configuration error).
When the input has reached that limit (but not `desired`) the note reads "annual_fundamentals: 4 items,
the most the data source supplies (8 desired); not a shortfall", so the model is not asked to lower
conviction for a known provider maximum (coverage already reflects the depth). Without a declared limit
the note is unchanged. When the input already has at least the desired
depth the note is just "annual_fundamentals: 10 items" (no "N of M", no limit). Sufficiency and
coverage are the same either way. Data limits never move the stance: the shared `DATA_LIMIT_RULE`
([ai-nodes.md](ai-nodes.md), Data notes) says so to the model.

### Lens weight

Per verdict, computed, shown in the dossier:
`weight = lens_weight(config) × coverage × conviction_factor`, with conviction factors
low/medium/high = 0.5 / 0.75 / 1.0 by default (params). Abstained/failed lenses have weight 0.

### Aggregation

Pluggable `Aggregator`. Default policy is an **evidence-share**
weighted mean (`ShrunkMeanAggregator`), over ok verdicts with weights `wᵢ` as above:
- `W_max = Σ lens_weightᵢ × max(conviction_factor)` over every panel lens, ok or not, **except
  not-applicable abstentions**: the most weight the panel could deliver. A lens that cannot
  apply is not missing evidence, so it leaves `W_max` (user ruling 2026-12-22) and the candidate
  is judged on the lenses that do apply; a missing-data abstention stays in. The dossier's
  `weights` still lists the not-applicable lens, at 0. If every lens is not applicable,
  `W_max = 0`: `evidence_share` is 0.0 and `direction` is None.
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
  formatted by the cited field's unit (see [glossary-units.md](glossary-units.md), Units).
  `Component.evidence` lists extra citable ids (e.g. a chart) appended to the claim's cites,
  each only if it is in `citables`; an unavailable evidence input never fails the claim.
- `scorer_overrides` (param, `{component name: LinearScorer}`) replaces a component's default
  scorer per run, like `weight_overrides`; unknown names are rejected.
- Possible future (not decided): fuzzy rule bases inside a deterministic lens; see
  [../../research/fuzzy-rule-bases.md](../../research/fuzzy-rule-bases.md).
