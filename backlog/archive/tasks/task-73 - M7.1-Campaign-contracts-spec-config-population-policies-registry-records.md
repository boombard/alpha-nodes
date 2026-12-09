---
id: TASK-73
title: 'M7.1 Campaign contracts: spec, config, population, policies, registry, records'
status: Done
assignee: []
created_date: '2026-11-30T09:05:28Z'
updated_date: '2026-11-30T11:10:21Z'
labels:
  - core
  - contracts
milestone: m-6
dependencies: []
references:
  - documentation/design/core.md
type: feature
ordinal: 73000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The M7 contracts: campaign spec, config, population base, dossier policies (with two generic built-ins), the campaign registry, the campaign record models and a toy population. Everything else in M7 fans out from here. Spec: `documentation/design/core/campaigns.md`, Campaigns and Assessment brief and post-panel review; milestone M7.

**Design decisions this task writes into core.md (TASK-14 planning, user 2026-11-30):**
- **No "refer" outcome.** The reviewer runs only on accepted candidates and can turn an acceptance into **reject** (via `ReviewRule.reject_on_flags`), never promote. Remove "refer" / "needs human review" from design/core/campaigns.md (Campaigns; Assessment brief) and say it may come later.
- **A stage is a cumulative lens set.** Stage k runs the panel over the lenses of stages 0..k (earlier lenses are cache hits) and its gate reads that partial dossier. The last stage's dossier goes to acceptance. No non-lens stages: population filters run in the snapshot.
- **Stratum = a candidate attr.** `CampaignSpec.strata` names a `CandidateRef.attrs` key that the population fills. Members without it are excluded at snapshot time with a reason. No stratum-key registry.
- **Policies are registered pydantic classes with params** (`RegisteredRef(name, params)`). An unknown name or a bad param raises `ParamsError` when the campaign loads (no silent typos).

## Files
- Create:
  - `packages/lensgraph/src/lensgraph/campaign/__init__.py` (exports)
  - `packages/lensgraph/src/lensgraph/campaign/models.py`: spec, snapshot and record models
  - `packages/lensgraph/src/lensgraph/campaign/population.py`: `Population` base
  - `packages/lensgraph/src/lensgraph/campaign/policies.py`: `Decision`, `DossierPolicy`, `EvidenceFloor`, `LensGate`
  - `packages/lensgraph/src/lensgraph/campaign/registry.py`: `CampaignRegistry`, `default_campaign_registry`
  - `packages/lensgraph/src/lensgraph/campaign/config.py`: `CampaignConfig`
  - `packages/lensgraph/tests/toy/population.py`: `ToyPopulation` (a fixed list of strain candidates, each with a `kind` stratum attr; at least 3 strata, one with only 2 members)
- Modify: `packages/lensgraph/src/lensgraph/__init__.py` (exports), `documentation/design/core/campaigns.md` (Campaigns; Assessment brief: drop refer), `backlog/milestones/m-6 - m7-campaigns-and-universe-construction.md` (description: drop refer)
- Test: `packages/lensgraph/tests/test_campaign_models.py`, `packages/lensgraph/tests/test_campaign_policies.py`

## Interfaces
Consumes: `Dossier`, `LensVerdict`, `Flag`, `CandidateRef`, `AssessmentBrief`, `ParamsError` (graph.py), `ReportOptions`, `SourcesConfig`, `ResourceLimit`, `content_hash`.

Produces:
```python
# campaign/models.py (all frozen, extra="forbid")
class RegisteredRef(BaseModel): name: str; params: dict[str, Any] = {}
class Stage(BaseModel): lenses: list[str] = Field(min_length=1); gate: RegisteredRef | None = None
class Quotas(BaseModel):
    total_min: int = Field(ge=1)
    mode: Literal["equal", "proportional", "explicit"] = "equal"
    per_stratum_min: dict[str, int] = {}     # explicit mode only (required there, forbidden otherwise)
    per_stratum_max: int | None = None       # optional cap on accepted per stratum
class Budget(BaseModel): max_evaluated: int = Field(ge=1); max_llm_cost_usd: float | None = None; max_wall_s: float | None = None
class BetaPrior(BaseModel): alpha: float = Field(default=1.0, gt=0); beta: float = Field(default=1.0, gt=0)
class ReviewRule(BaseModel): reviewer: str; reject_on_flags: list[str] = Field(min_length=1)   # registered DossierReviewer class; review flag codes that reject
class CampaignSpec(BaseModel):
    population: RegisteredRef; strata: str; quotas: Quotas; stages: list[Stage] = Field(min_length=1)
    acceptance: RegisteredRef; review: ReviewRule | None = None; budget: Budget
    batch_size: int = Field(default=20, ge=1); seed: int; prior: BetaPrior = BetaPrior()
    # validator: a lens may appear in only one stage
    def stage_lenses(self, k: int) -> list[str]   # cumulative lenses of stages 0..k
class Exclusion(BaseModel): id: str; reason: str
class PopulationSnapshot(BaseModel):
    members: list[CandidateRef]; excluded: list[Exclusion] = []   # members sorted by id, ids unique (validator)
    def snapshot_hash(self) -> str                                   # content_hash of the model dump
Outcome = Literal["pass", "reject"]
StopReason = Literal["quotas_met", "budget_evaluated", "budget_cost", "budget_wall_time", "exhausted", "cost_unknown"]
class DrawRecord(BaseModel): batch: int; stratum: str; candidate: str
class CandidateDecision(BaseModel):
    candidate: str; stratum: str; batch: int
    stage: str            # "stage[<k>]", "acceptance" or "review"
    outcome: Outcome; rule: str; reason: str; run_id: str
class StratumStats(BaseModel):
    stratum: str; target: int; available: int; drawn: int
    rejected_at: dict[str, int] = {}   # stage label -> count ("stage[0]", "acceptance", "review")
    accepted: int; pass_rate: float    # posterior mean under the campaign's prior
class Shortfall(BaseModel): stratum: str; target: int; accepted: int; reason: Literal["exhausted", "stopped"]
class CampaignResult(BaseModel):
    campaign_id: str; snapshot_hash: str; stop_reason: StopReason
    accepted: list[CandidateRef]; strata: list[StratumStats]; shortfall: list[Shortfall]
    draws: list[DrawRecord]; decisions: list[CandidateDecision]; run_ids: list[str]
    evaluated: int; llm_cost_usd: float
# campaign/population.py
class Population(BaseModel):                 # params are fields; extra="forbid"
    name: ClassVar[str]
    async def snapshot(self, services: Mapping[str, Any]) -> PopulationSnapshot   # abstract: NotImplementedError
# campaign/policies.py
class Decision(BaseModel): outcome: Outcome; rule: str; reason: str   # frozen
class DossierPolicy(BaseModel):
    name: ClassVar[str]
    def decide(self, dossier: Dossier) -> Decision                      # abstract
class EvidenceFloor(DossierPolicy):     # name "evidence_floor"
    min_direction: float; min_evidence_share: float = Field(ge=0, le=1)
    reject_on_veto: bool = True; reject_on_codes: list[str] = []
class LensGate(DossierPolicy):          # name "lens_gate"
    lens: str; reject_at_or_below: int = -1   # stance <= this rejects
    reject_failed: bool = True; reject_abstained: bool = False
# campaign/registry.py
class CampaignRegistry:
    def register_population(self, cls: type[Population]) -> None
    def register_policy(self, cls: type[DossierPolicy]) -> None
    def population(self, ref: RegisteredRef) -> Population     # ParamsError: unknown name (lists known) or bad params
    def policy(self, ref: RegisteredRef) -> DossierPolicy      # same
def default_campaign_registry() -> CampaignRegistry            # EvidenceFloor and LensGate registered
# campaign/config.py
class CampaignConfig(BaseModel):   # YAML-loadable; extra="forbid"
    registry: str; services: str | None = None
    campaign_registry: str | None = None    # "module:attr"; None -> default_campaign_registry()
    sources: SourcesConfig | None = None; brief: AssessmentBrief | None = None
    nodes: dict[str, dict[str, Any]] = {}; limits: dict[str, ResourceLimit] = {}
    profile_override: str | None = None; report: ReportOptions = ReportOptions()
    campaign: CampaignSpec
    @classmethod
    def from_yaml(cls, path: Path) -> "CampaignConfig"
```
Semantics:
- `EvidenceFloor`: passes iff `direction >= min_direction` and `evidence_share >= min_evidence_share` and no rejecting flag. A `None` direction rejects ("no ok verdict"). The reason names the failed condition with its numbers, e.g. "direction 0.31 < 0.5".
- `LensGate`: finds the lens's verdict in the dossier. Missing verdict -> `ValueError` (a config bug, not a candidate outcome). failed/abstained per the flags. `ok` with `stance <= reject_at_or_below` rejects. `rule` = the policy's `name`.
- `ReviewRule` is data only here. The loop (M7.5) applies it.

## Steps
- [ ] Write the failing tests:
  - `test_campaign_spec_from_yaml_roundtrip` (CampaignConfig.from_yaml of a toy file in tmp_path)
  - `test_unknown_key_rejected` (a typo'd key in `campaign:` raises ValidationError naming it)
  - `test_lens_in_two_stages_rejected`
  - `test_stage_lenses_cumulative`
  - `test_quotas_explicit_requires_per_stratum_min` and `test_quotas_per_stratum_min_forbidden_outside_explicit`
  - `test_snapshot_members_unique_and_sorted`, `test_snapshot_hash_stable_and_content_sensitive`
  - `test_evidence_floor_checks_both_numbers` (parametrised: direction-only fail, share-only fail, pass, None direction)
  - `test_evidence_floor_veto_and_codes`
  - `test_lens_gate_stance_failed_abstained` (parametrised) and `test_lens_gate_missing_lens_raises`
  - `test_registry_unknown_name_lists_known`, `test_registry_bad_params_is_params_error`
  - `test_toy_population_snapshot` (members carry `kind`; the 2-member stratum is present)
- [ ] Run `uv run pytest packages/lensgraph/tests/test_campaign_models.py packages/lensgraph/tests/test_campaign_policies.py -q`. Expected: FAIL.
- [ ] Implement. Update design/core/campaigns.md Campaigns (cumulative stages, stratum attr, registered policies, reject-only review, `CampaignConfig` shape) and the Assessment brief section (no refer); update the m-6 milestone description.
- [ ] Run `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] Commit: `feat(lensgraph): campaign contracts (TASK-73)`.

Out of scope: allocation maths (M7.2), the loop, persistence and CLI (M7.5/M7.6), finance populations.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 CampaignConfig/CampaignSpec load from YAML; unknown keys, duplicate stage lenses and bad quota modes raise
- [x] #2 EvidenceFloor checks direction and evidence_share separately with numeric reasons; LensGate handles stance, failed, abstained
- [x] #3 CampaignRegistry raises ParamsError naming unknown populations/policies or bad params
- [x] #4 ToyPopulation gives a deterministic snapshot with a kind stratum attr
- [x] #5 design/core/campaigns.md Campaigns and Assessment brief updated: cumulative lens stages, stratum attr, registered policies, reject-only review (no refer)
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_9a805f74c0d7, worktree task-73 (Orca run run_786c981897fd)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
lensgraph.campaign package: models (RegisteredRef, Stage, Quotas, Budget, BetaPrior, ReviewRule, CampaignSpec with stage_lenses, PopulationSnapshot with snapshot_hash, records and CampaignResult), Population base, policies (Decision, DossierPolicy, EvidenceFloor, LensGate), CampaignRegistry/default_campaign_registry (ParamsError on unknown names/bad params), CampaignConfig; ToyPopulation (bacterium 5, yeast 4, archaeon 2 by kind attr); design/core/campaigns.md Campaigns rewritten (cumulative lens stages, stratum attr, registered policies, reject-only review, no refer). 1372 passed, ruff/pyright clean. Review: 1 round: RunWiring base in lensgraph/config.py shared by RunConfig(RunWiring, RunSpec) and CampaignConfig (config.py approved outside Files; nodes/limits/profile_override stay on CampaignConfig to keep RunConfig field order); Quotas bounds (NonNegativeInt mins, max >= 1, min <= max); Budget cost/wall > 0. All resolved. Worker rulings accepted: m-6 milestone untouched (no refer wording there), CampaignConfig standalone of RunSpec, ParamsError includes pydantic text, reason texts. Verdict: good to land; 3 commits (ecddee4, b4a9954, ad3a6ec), squash on landing. Open: references (gate/acceptance/population) are only resolved against the registry when M7.5 loads a campaign.

Landed 5872240..5872240 on main (squashed).
<!-- SECTION:FINAL_SUMMARY:END -->
