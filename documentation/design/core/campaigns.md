# Campaigns

A generic outer loop around the per-candidate graph: spec, stages, policies, the sampling loop, budget semantics, output and the acceptance rule. Contracts are in `lensgraph.campaign`; allocation in `lensgraph.campaign.allocate`; the loop is `acampaign` in `lensgraph.campaign.loop`.

## Campaigns

A campaign is the first "downstream, cross-candidate" consumer of dossiers.

### Spec

```python
class CampaignSpec(BaseModel):
    population: RegisteredRef            # registered Population class + params (filters live here)
    strata: str | list[str]              # a CandidateRef.attrs key the population fills, or several (cross strata)
    quotas: Quotas                       # total_min, mode: equal | proportional | explicit | nested,
                                         # per_stratum_min (explicit only), levels (nested only), per_stratum_max
    stages: list[Stage]                  # cumulative lens sets or node stages, each with a gate policy (optional on lens stages)
    acceptance: RegisteredRef            # registered DossierPolicy over the last stage's dossier
    review: ReviewRule | None            # reject-only post-acceptance review (reviewer + flag codes)
    budget: Budget                       # max candidates evaluated, max LLM cost, max wall time
    batch_size: int
    seed: int
    prior: BetaPrior                     # Beta(alpha, beta) prior on each stratum's pass rate
    draw: DrawSpec | None                # ranked draw: a shared node scoring every member (None: seeded shuffle)
```

- **Ranked draw (`draw`).** `DrawSpec(node, descending=True)` names a registered **shared** node whose output
  satisfies the `DrawScores` protocol (`score(candidate_id) -> float | None`); lensgraph knows nothing else
  about it. Unknown, non-shared or no `score()` on its output class is a `ParamsError` at setup. Without
  `draw` the draw is the seeded shuffle and nothing else changes. See Loop, the draw step.
- **Stratum = a candidate attr.** `strata` names a `CandidateRef.attrs` key. The population fills
  it; members without it are excluded at snapshot time, with a reason in
  `PopulationSnapshot.excluded`. There is no stratum-key registry. `PopulationSnapshot.notes` holds
  population-level remarks that are not exclusions (e.g. an uncovered country); it is part of the hash.
- **Cross strata and nested quotas.** `strata` may be a list of attrs: each combination of values is one
  stratum (a cell), named by the values joined with `" / "` in list order (`"Europe / Technology"`;
  `allocate.stratum_key`). A member lacking any listed attr is excluded with reason `no <attr>` (the first
  missing). Non-nested modes work over the combined cells as they do over single values. `Quotas.mode =
  "nested"` takes `levels: list[QuotaLevel]`, one per strata attr, same order: level 1 splits `total_min`
  over its values; each later level splits its parent's share over the child values *present under that
  parent* (a child with no cell there gets nothing). A level's `mode` is `equal`, `proportional` (by
  member count) or `explicit` (level 1 only; `per_value` must sum to `total_min`). All splits are largest
  remainder, ties by name. Quotas are never relaxed: a cell that runs out of members is a shortfall and its
  deficit is **not** moved to its siblings; `per_stratum_max` applies per cell. Drawing, stopping and the
  shortfall rule are unchanged (one target per cell). The web view recomputes cell targets with the same
  `stratum_targets(quotas, sizes, parts)`, where `parts` maps a cell to its per-level values.

  ```yaml
  strata: [region, sector]
  quotas:
    total_min: 40
    mode: nested
    levels:
      - {attr: region, mode: explicit, per_value: {Europe: 20, US: 20}}
      - {attr: sector, mode: proportional}   # each region's 20 split by sector size inside it
  ```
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
  `ParamsError` when the campaign loads, so typos never pass silently. Generic built-ins
  ship in `default_campaign_registry()`: `EvidenceFloor` (floors on `direction` and
  `evidence_share`, plus rejecting flags), `LensGate` (reject on one lens's low stance,
  failure or abstention; params `lens`, `reject_at_or_below`, `reject_failed`, `reject_abstained`,
  `reject_not_applicable`: abstentions split by kind (user ruling 2026-12-22), so `reject_abstained`
  rejects a missing-data abstention only, reason `<lens> abstained (missing data)`, while a
  not-applicable one passes unless `reject_not_applicable` is set, reason `<lens> not applicable`;
  see verdicts.md, Verdicts and dossiers) and `MetricGate` (`NodePolicy`; `node`, `field`, `reject_below`,
  `reject_at_or_above`), which gates a node stage: it rejects on one numeric field of a pydantic node
  output, a missing (None) value passes, and its node and field are checked at setup. It is generic
  (any calc node's output model), so finance metrics live in config, not in `lensgraph`.
  `NodePolicy.decide_nodes(values, candidate)` receives the candidate, so `MetricGate` can vary by
  a candidate attr: `by_attr` names the attr (e.g. `sector`) and `overrides` maps an attr value
  (compared as `str`) to `MetricThresholds(reject_below, reject_at_or_above)`. An override replaces
  both default thresholds; one with both None exempts the value. A candidate without the attr, or
  with an unlisted value, uses the defaults; `overrides` without `by_attr` is a `ParamsError` at setup.
  Reasons name the override (`... 0.012 < 0.01 (sector=Real Estate)`, `... exempt (sector=Real Estate)`);
  default reasons and the campaign id of a config without the new params are unchanged.
- **`CampaignConfig`** is the YAML file: the `RunWiring` it shares with `RunConfig` (`registry`,
  `services`, `sources`, `brief`; [run-config.md](run-config.md)), `nodes`, `limits`, `profile_override`, an optional
  `campaign_registry` ("module:attr"; default registry otherwise) and the `campaign:` spec.
  Unknown keys are rejected.

### Loop

`acampaign`:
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
   - draw without replacement (`lensgraph.campaign.allocate`). A stratum requests
     `ceil(deficit / posterior pass rate)`, capped by its undrawn members; requests scale down to
     `min(batch_size, remaining evaluations)` by largest remainder, each requesting stratum
     getting at least 1 while the cap allows. Each stratum's members get a fixed order once,
     and are drawn in that order: shuffled by `random.Random(hash(seed, stratum))`, or, with `draw`, ranked
     (below). Because a batch is sized by
     pass rate, a stratum can end a little above its target.
   - **the draw step (ranked draw).** With `draw`, before the first batch (after `start_campaign`) the loop runs the draw
     node once as a targets-only `arun` over all snapshot members (no panel, no LLM), linked to the campaign with batch number 0
     (the same number as the first real batch; told apart by stage `draw`). A failed node or an output without `score()` is a `ParamsError` before any
     batch. Each stratum is then ordered by `ranked_order`: score descending (ascending with
     `descending: false`), ties by id; members with no score (None, NaN or missing) go last, by id. The order is
     fixed once, never re-scored, so a resumed campaign draws the same sequence (the score run is a cache
     hit) and `quotas_met` means the top-ranked accepted names per stratum. `DrawRecord.score` holds the
     member's score (None when unranked or unscored; NaN is stored as None), showing why a name came first. It is stored in `campaign_draws.score` (nullable;
     stores from before it migrate with NULL), so `CampaignResult.draws`, index reads, observer tail reads and the
     web campaign view all carry it.
   - a node stage k is one `arun` over the batch's survivors with `targets` = the stage's nodes and
     no panel; its `NodePolicy` gate reads their outputs (see Spec, node stage).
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
   batch's cost. Failed AI calls that named a model count too (their `llm_calls` row carries the
   tokens spent). An unknown price (`cost_usd` NULL) while `max_llm_cost_usd` is set stops the
   campaign (`cost_unknown`): a cost is never guessed; without a cap unknown prices count as 0.
   The wall clock starts when `acampaign` starts, so a slow population snapshot counts against
   `max_wall_s`; it is injectable for tests.
4. Output (`CampaignResult`, saved as a blob and recorded by `finish_campaign`): accepted set,
   per-stratum stats (drawn / rejected at which stage / accepted / pass rate), every draw and
   decision, the run ids, and a **shortfall report**: each stratum below its target is
   `exhausted` (no undrawn members) or `stopped` (a budget ran out first). Quotas are never
   relaxed silently. Optional explicit relaxation policies (e.g. borrow from
   other strata) are opt-in.
5. Abort and resume. `arun` opens and closes the run index per run, so the loop
   holds it only briefly between runs. A `RunAborted` marks the campaign `aborted` and
   re-raises; rerunning resumes from the memo cache, and the same seed gives the same draws.
6. Observer. `acampaign(..., observer=)` passes it to every `arun` and itself calls
   `campaign_started(record)` after `start_campaign`, `draws_recorded(id, draws)` after each
   `record_draws` (that batch's draws), `run_linked(id, link)` after `record_campaign_run`,
   `decisions_recorded(id, decisions)` with the flushed tail after `record_decisions`, and
   `campaign_finished(record)` after `finish_campaign` on every exit path (ok, aborted, failed).
   All records are read back from the index ([nodes.md](nodes.md), Execution, Observer hook).

### Output and CLI

`lensgraph.campaign.report` renders the stored `CampaignResult` as text: per-stratum table
(target, available, drawn, rejections per stage / acceptance / review, accepted, pass rate), a
`Shortfall` section or `Quotas met`, and the review rejections with their reasons. The result is
written as `<store>/campaigns/<campaign_id>/campaign.json`; core writes no run reports (the
finance app shows the runs; [../frontend.md](../frontend.md)). Design points: a shortfall is a
result, not an error (exit 0 for every stop reason); a `RunAborted` exits 3 with what finished
stored; a config, registry or params error exits 2. Flags, printed lines and `campaign-report`:
[../../operations.md](../../operations.md), CLI reference.

### Acceptance is deterministic; review only demotes

Decided 2026-11-24. The acceptance policy decides. The post-panel reviewer ([review.md](review.md)) runs only
on candidates that already passed it, and its flags can turn an acceptance into **reject**
(`ReviewRule.reject_on_flags`), never the reverse. Outcomes are `pass` or `reject` only: there
is no "refer" / "needs human review" outcome (it may come later). Quotas count only accepted
candidates. Per-stratum stats record "rejected by review" with reasons. Rejected candidates keep
their dossiers, so backtests can check whether review rejections predict anything.

Memoization makes re-running a campaign with changed quotas cheap: previously evaluated
candidates are cache hits.
