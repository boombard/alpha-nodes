---
id: TASK-95
title: >-
  M8.2 Contracts: alpha_nodes.web view, event and finance models, schema, routes
  and toy stores
status: Done
assignee: []
created_date: '2026-12-05T14:30:11Z'
updated_date: '2026-12-06T08:57:43Z'
labels:
  - finance
  - contracts
milestone: m-8
dependencies:
  - TASK-94
references:
  - documentation/design/frontend.md
type: feature
ordinal: 91000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The M8 `alpha_nodes.web` contracts: the generic view models (the run view contract moved over, plus run and campaign list items and `CampaignView`), the event models, the finance view models (`CampaignTable`, `CompanyView`), one JSON Schema and hash over every model the app reads, the API route table, and the import-boundary test that keeps generic modules free of finance imports. Everything else in M8 fans out from here. Spec: `documentation/design/frontend.md` (Where things live; Views (contracts); Events log; Server); milestone M8.

**Design rules (TASK-93 planning):**
- Generic packages `web/views`, `web/events` and modules `web/schema.py`, `web/routes.py` import nothing from `alpha_nodes` outside `alpha_nodes.web` generic modules (no `web.finance`, no finance datasets, nodes or lenses). A test enforces it, as lensgraph's import check does.
- The run view models are a **copy** of `lensgraph.view.models` (the lensgraph copy stays until the removal task, F16). The one contract change: `CitedView.terms` (field or column -> glossary term id).
- All view models use the `_ViewModel` base (frozen, `extra="forbid"`, `json_schema_serialization_defaults_required=True`). Values that the UI shows come as `raw` plus formatted `display` (no TS formatter).
- Every view carries a `SourceNote` saying where it was built from and whether it is live, so pages can say "live", "stalled", "running, no live data" or "store busy".

## Files
- Create:
  - `packages/alpha_nodes/src/alpha_nodes/web/__init__.py` (docstring: the package map and the generic/finance rule)
  - `packages/alpha_nodes/src/alpha_nodes/web/views/__init__.py`, `web/views/models.py`
  - `packages/alpha_nodes/src/alpha_nodes/web/events/__init__.py`, `web/events/models.py`
  - `packages/alpha_nodes/src/alpha_nodes/web/finance/__init__.py`, `web/finance/models.py`
  - `packages/alpha_nodes/src/alpha_nodes/web/schema.py`, `packages/alpha_nodes/src/alpha_nodes/web/routes.py`
  - `packages/alpha_nodes/tests/web/conftest.py`: `ToyStore` (pydantic: `root`, `run_id`, `campaign_id`) and session-scoped `toy_run_store` / `toy_campaign_store` fixtures: a finished toy run (lensgraph `toy/toy_run.yaml` wiring) and a finished toy campaign (`ToyPopulation`, a gate stage and acceptance, a scripted model), each in its own tmp store with index and blobs; shared by the M8 Python tests. The stores are made by plain functions `build_toy_run_store(root: Path, *, observer: Observer | None = None) -> ToyStore` and `build_toy_campaign_store(root, *, observer=None) -> ToyStore`, which later tasks reuse with an observer
  - `packages/alpha_nodes/tests/web/test_web_contracts.py`, `packages/alpha_nodes/tests/web/test_web_boundaries.py`
- Modify: `documentation/design/frontend.md` (Views: name the contracts as built, if they differ)

## Interfaces
Consumes (TASK-94): `CampaignRecord`, `CampaignRunLink`; lensgraph `RunInfo`, `NodeResult`, `PlanGraph`, `LLMCall`, `DossierRecord`, `DossierReview`, `NodeStatus`, `LineChart`, `DrawRecord`, `CandidateDecision`, `Shortfall`, `StopReason`, `AssessmentBrief`.

Produces:
```python
# web/views/models.py
class _ViewModel(BaseModel)   # as lensgraph.view.models._ViewModel
TableData, ClaimRef, FlagRef, CandidateView, RunSummary   # copied unchanged
class CitedView(_ViewModel):  # copied, plus:
    terms: dict[str, str] = {}   # cited field or table column -> glossary term id
class RunView(_ViewModel):    # copied; schema_version 1; plus:
    source: SourceNote
class SourceNote(_ViewModel):
    origin: Literal["index", "log", "none"]   # "none": nothing readable yet (no log, index locked)
    live: bool                                 # running and built from its log
    stalled: bool                              # running with no activity for STALL_AFTER
    last_activity: datetime | None
    note: str | None                           # e.g. "running, no live data", "store busy"
class RunListItem(_ViewModel):
    run_id: str; status: str; started_at: datetime | None; finished_at: datetime | None
    campaign_id: str | None; candidates: int; llm_cost_usd: float | None; source: SourceNote
class CampaignListItem(_ViewModel):
    campaign_id: str; status: str; started_at: datetime | None; finished_at: datetime | None
    brief: AssessmentBrief | None; strata_attr: str | None; strata: list[str]
    target_total: int | None; accepted: int; evaluated: int; llm_cost_usd: float | None
    source: SourceNote
class StageCount(_ViewModel): stage: str; entered: int; passed: int; rejected: int   # "stage[k]", "acceptance", "review"
class StratumView(_ViewModel):
    stratum: str; target: int; available: int; drawn: int; accepted: int
    rejected_at: dict[str, int]; pass_rate: float
class CampaignRunView(_ViewModel): run_id: str; batch: int; stage: str; status: str | None; llm_cost_usd: float | None
class CampaignView(_ViewModel):
    schema_version: Literal[1] = 1
    campaign_id: str; status: str; started_at: datetime | None; finished_at: datetime | None
    config: dict[str, Any]; brief: AssessmentBrief | None; strata_attr: str | None
    snapshot_hash: str | None; members: int; excluded: int; snapshot_notes: list[str]
    funnel: list[StageCount]; strata: list[StratumView]; shortfall: list[Shortfall]
    stop_reason: StopReason | None; draws: list[DrawRecord]; decisions: list[CandidateDecision]
    runs: list[CampaignRunView]; evaluated: int; accepted: list[str]; llm_cost_usd: float | None
    source: SourceNote
STALL_AFTER: timedelta = timedelta(minutes=10)
# web/events/models.py (frozen, extra="forbid"; each event has seq: int (0-based per log) and at: datetime (UTC))
class RunStarted: kind: Literal["run_started"]; info: RunInfo; config: dict[str, Any]; plan: PlanGraph
class NodeFinished: kind: Literal["node_finished"]; result: NodeResult
class RunFinished: kind: Literal["run_finished"]; info: RunInfo; llm_calls: list[LLMCall]
RunEvent = Annotated[RunStarted | NodeFinished | RunFinished, Field(discriminator="kind")]
class CampaignStarted: kind: Literal["campaign_started"]; record: CampaignRecord
class DrawsRecorded: kind: Literal["draws_recorded"]; draws: list[DrawRecord]
class RunLinked: kind: Literal["run_linked"]; link: CampaignRunLink
class DecisionsRecorded: kind: Literal["decisions_recorded"]; decisions: list[CandidateDecision]
class CampaignFinished: kind: Literal["campaign_finished"]; record: CampaignRecord
CampaignEvent = Annotated[CampaignStarted | DrawsRecorded | RunLinked | DecisionsRecorded | CampaignFinished, Field(discriminator="kind")]
class ChangeNotice(BaseModel): log: Literal["campaign", "run"]; id: str; seq: int   # the SSE payload
# web/finance/models.py
SectionState = Literal["ok", "not_fetched", "failed", "unavailable"]
class SectionStatus(_ViewModel):
    state: SectionState
    stage: str | None = None      # not_fetched: the stage label that would have fetched it; None if none would
    lenses: list[str] = []        # not_fetched: lenses of that stage that need it
    error: str | None = None      # failed: node error; unavailable: the reason
class Fact(_ViewModel): key: str; label: str; term: str | None; raw: Any; display: str | None; status: SectionStatus
class Column(_ViewModel): key: str; label: str; term: str | None; numeric: bool; source: str   # "attrs.<key>" or "<node>.<field>"
class Cell(_ViewModel): raw: str | float | int | None; display: str | None; status: SectionState
class CampaignRow(_ViewModel):
    candidate: str; name: str | None; stratum: str; batch: int
    outcome: Literal["pass", "reject"] | None   # None: drawn, not decided yet
    stage: str | None; rule: str | None; reason: str | None   # the last decision's
    overall_stance: float | None; run_id: str | None; cells: dict[str, Cell]   # Column.key -> cell
class CampaignTable(_ViewModel):
    schema_version: Literal[1] = 1
    campaign_id: str; columns: list[Column]; rows: list[CampaignRow]; source: SourceNote
class LensStance(_ViewModel):
    lens: str; status: Literal["ok", "failed", "abstained", "not_run"]
    stance: int | None; confidence: float | None; not_run_stage: str | None
class VerdictStrip(_ViewModel):
    outcome: Literal["pass", "reject"] | None; stopped_at: str | None; rule: str | None; reason: str | None
    overall_stance: float | None; lenses: list[LensStance]; review_flags: list[str]
class CompanyHeader(_ViewModel):
    candidate: str; name: str | None; attrs: dict[str, Any]          # snapshot attrs
    profile: list[Fact]; profile_status: SectionStatus               # venue, currencies, industry, ...
    business_summary: str | None; key_metrics: list[Fact]; data_date: date | None
class StatementLine(_ViewModel):
    key: str; label: str; term: str | None
    values: list[float | None]; display: list[str | None]; caveats: list[list[str]]   # parallel to periods
class FinancialsSection(_ViewModel):
    status: SectionStatus; currency: str | None; scale: str | None; provider: str | None
    periods: list[date]; lines: list[StatementLine]; notes: list[str]
class PriceSection(_ViewModel):
    status: SectionStatus; charts: list[LineChart]; facts: list[Fact]
    valuation_status: SectionStatus; valuation_charts: list[LineChart]; valuation_facts: list[Fact]
class VerdictsSection(_ViewModel):
    status: SectionStatus; candidate: CandidateView | None; cited: dict[str, CitedView]
    anchors: dict[str, str]          # CitedView.id -> "<tab>#<anchor>" where that value is shown
class ReviewSection(_ViewModel): status: SectionStatus; review: DossierReview | None
class DatasetProvenance(_ViewModel):
    dataset: str; node: str; status: SectionStatus; provider: str | None; rows: int
    known_at_max: datetime | None; suspect_rows: list[dict[str, Any]]
class DataSection(_ViewModel): status: SectionStatus; datasets: list[DatasetProvenance]; fx_notes: list[str]
class CompanyView(_ViewModel):
    schema_version: Literal[1] = 1
    campaign_id: str; candidate: str; run_id: str | None
    header: CompanyHeader; verdict: VerdictStrip; financials: FinancialsSection; price: PriceSection
    verdicts: VerdictsSection; review: ReviewSection; data: DataSection; source: SourceNote
# web/schema.py (generic: takes the model list from callers; finance passes its own)
CONTRACT_MODELS: tuple[type[BaseModel], ...]   # every model the app reads (views, finance views, ChangeNotice, GlossaryExport)
def contract_schema() -> dict[str, Any]        # {"$defs": ..., one top-level entry per model}, serialization mode
def schema_hash() -> str                       # 16 hex chars of sha256 over canonical JSON
def main() -> None                             # print {"hash", "schema"}; the input of the UI's gen-types
# web/routes.py: one constant per API path (all GET, JSON unless noted)
API = "/api"
CAMPAIGNS = "/api/campaigns"                          # list[CampaignListItem]
CAMPAIGN = "/api/campaigns/{campaign_id}"             # CampaignView
CAMPAIGN_TABLE = "/api/campaigns/{campaign_id}/table" # CampaignTable
COMPANY = "/api/campaigns/{campaign_id}/companies/{candidate}"   # CompanyView
CAMPAIGN_EVENTS = "/api/campaigns/{campaign_id}/events"          # SSE of ChangeNotice
RUNS = "/api/runs"; RUN = "/api/runs/{run_id}"; RUN_EVENTS = "/api/runs/{run_id}/events"
GLOSSARY = "/api/glossary"; GLOSSARY_SNAPSHOT = "/api/glossary/{content_hash}"   # GlossaryExport
CAMPAIGN_GLOSSARY = "/api/campaigns/{campaign_id}/glossary"                      # GlossaryExport (snapshot or current, see header X-Glossary-Origin)
```
Where to put a model that is both generic and finance: generic. `CompanyView`'s `CandidateView`/`CitedView` come from `web.views.models`.

## Steps
- [ ] Write the failing tests:
  - `test_run_view_copy_matches_lensgraph` (the copied models' schema equals `lensgraph.view.run_view_schema()` apart from `CitedView.terms` and `RunView.source`)
  - `test_contract_models_roundtrip` (parametrised over CONTRACT_MODELS with a minimal valid instance each: dump JSON -> validate -> equal)
  - `test_view_models_frozen_and_strict` (an unknown field raises)
  - `test_events_discriminated` (each event kind parses from JSON through `TypeAdapter(RunEvent)` / `TypeAdapter(CampaignEvent)`)
  - `test_schema_hash_stable_and_sensitive` (same twice; changes when a model gains a field, using a subclass list passed in)
  - `test_routes_are_unique_and_under_api`
  - `test_toy_stores_finished` (both fixtures: index status "ok"; the campaign has draws, decisions and at least one reject at the gate)
  - `test_generic_web_modules_import_no_finance` (walk `alpha_nodes.web` generic modules' imports with `ast`: no `alpha_nodes.web.finance`, no `alpha_nodes.<non-web>` module)
- [ ] Run `uv run pytest packages/alpha_nodes/tests/web -q`. Expected: FAIL.
- [ ] Implement. Update frontend.md Views if a name differs.
- [ ] Run `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] Commit: `feat(alpha_nodes): web contracts: view, event and finance models, schema, routes (TASK-<n>)`.

Out of scope: builders (TASK-97, TASK-98, TASK-99), the sink and readers (TASK-96), the server (TASK-100), TS generation (TASK-102).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 alpha_nodes.web.views holds the run view contract copy (plus CitedView.terms and RunView.source), list items and CampaignView
- [x] #2 Event models parse through discriminated RunEvent and CampaignEvent adapters; ChangeNotice is the SSE payload
- [x] #3 Finance models CampaignTable and CompanyView with SectionStatus (ok, not_fetched, failed, unavailable) exist
- [x] #4 web.schema gives generic schema and hash helpers over a given model list; alpha_nodes.web.finance binds them to CONTRACT_MODELS (one schema, stable hash, python -m alpha_nodes.web.finance); web.routes holds every API path under /api
- [x] #5 A test fails if a generic web module imports web.finance or a non-web alpha_nodes module
- [x] #6 build_toy_run_store and build_toy_campaign_store build finished toy stores and take an optional observer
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
Worker: dispatch ctx_5d5be43c8168, worktree task-95

round 1 sent: 1 findings (head 6a13c2d)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-95 (M8.2 web contracts): review summary

Worker summary: alpha_nodes.web now has generic views (a copy of the lensgraph run views, plus CitedView.terms, RunView.source, list items and CampaignView), discriminated events including ChangeNotice, finance models (CampaignTable, CompanyView), a generic schema.py, routes.py, and toy stores with an optional observer. A boundary test keeps the generic web modules free of finance imports. frontend.md has an "As built" note. Commits: 6a13c2d and f4fb887. pytest 1860 passed, ruff clean, pyright 0 errors.

Rounds: 2.
- Round 1 had one finding. The schema.py functions defaulted to GENERIC_MODELS, so a call with no argument silently hashed only part of the contract. Fixed: models is now required, and a test checks that the finance-bound hash covers more than the generic one.
- Round 2 had no blocking findings. One cosmetic over-long line in the frontend.md As built note was left as is.

Verdict: approve.

Open points:
- Entry point: the full contract (CONTRACT_MODELS, plus the bound contract_schema, schema_hash and main) lives in alpha_nodes.web.finance and runs as `python -m alpha_nodes.web.finance`, through finance/__main__.py, which is outside the Files list. schema.py stays generic and must be given the models list. With the user's approval, TASK-102 (the description, Consumes and AC #3) and this task's AC #4 were repointed to alpha_nodes.web.finance.
- Events have kind defaults (kind: Literal[...] = value).
- The toy campaign gate rejects archaeon-1, because the seed-1 draws never include bacterium-1.
- tests/web/conftest.py has pyright ignore comments on the imports from the lensgraph tests dir (no extraPaths).

Landed b618618..b618618 on main
<!-- SECTION:FINAL_SUMMARY:END -->
