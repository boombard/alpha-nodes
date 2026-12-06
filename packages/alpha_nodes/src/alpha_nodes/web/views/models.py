"""Generic view models for the web app: the run view contract, list items and `CampaignView`.

See documentation/design/frontend.md, Views (contracts). The run view models are a copy of
`lensgraph.view.models` (which stays until the old view is removed) with two changes:
`CitedView.terms` and `RunView.source`. Python owns these models; the app's TypeScript types are
generated from them (`alpha_nodes.web.schema`). All values are JSON-safe; values the UI shows come
as `raw` plus a formatted `display`. Generic: no finance imports.
"""

from datetime import datetime, timedelta
from typing import Any, Literal

from lensgraph.campaign.models import CandidateDecision, DrawRecord, Shortfall, StopReason
from lensgraph.charts import LineChart
from lensgraph.plan import NodeStatus
from lensgraph.plangraph import PlanGraph
from lensgraph.records import DossierRecord, LLMCall
from lensgraph.verdict import AssessmentBrief
from pydantic import BaseModel, ConfigDict

STALL_AFTER: timedelta = timedelta(minutes=10)
"""A running run or campaign with no activity for this long is shown as stalled."""


class _ViewModel(BaseModel):
    """Base for contract models: immutable, strict, and defaults count as present in the schema
    (so generated TypeScript types make them required)."""

    model_config = ConfigDict(
        frozen=True, extra="forbid", json_schema_serialization_defaults_required=True
    )


class SourceNote(_ViewModel):
    """Where a view was built from and how fresh it is; every view carries one.

    Lets pages say "live", "stalled", "running, no live data" or "store busy".

    Args:
        origin: "index" (read from the run index), "log" (built from the event log) or "none"
            (nothing readable yet: no log, index locked).
        live: running and built from its log.
        stalled: running with no activity for `STALL_AFTER`.
        last_activity: time of the latest log event or index write seen, if any.
        note: short human text for the cases above, e.g. "running, no live data", "store busy".
    """

    origin: Literal["index", "log", "none"]
    live: bool
    stalled: bool
    last_activity: datetime | None
    note: str | None


class TableData(_ViewModel):
    """A frame (or list of models) as a capped table; `rows` are the last `len(rows)` rows.

    Args:
        total_rows: row count before capping.
        truncated: True if rows were dropped to respect `max_rows`.
        units: column -> `Unit.id`, for columns whose cite recorded a unit (shown in headers).
        display_rows: formatted strings parallel to `rows` (None per cell without a unit or
            value), or None when no column has a unit. The UI shows these and sorts on `rows`.
    """

    columns: list[str]
    rows: list[list[Any]]
    total_rows: int
    truncated: bool
    units: dict[str, str] = {}
    display_rows: list[list[str | None]] | None = None


class CitedView(_ViewModel):
    """A stored value a claim cites, in JSON-safe form.

    Args:
        id: stable, `f"{source_hash[:16]}:{cite}"`; the same blob cited the same way is one entry.
        cite: the citable id as written in the claim.
        source_hash: content hash of the input blob the value came from.
        kind: as `lineage.CitedValue.kind`.
        table: frames and lists of models.
        json_value: models, fields, items and scalars.
        display: model/field/item cites only: field -> its value formatted by the unit the
            verdict recorded in `Provenance.cite_units`; None if no cited field has a unit.
        chart: set iff kind == "chart" (dates serialise as ISO strings, missing y values as null).
        terms: cited field or table column -> glossary term id, for the UI's definitions; empty
            when the builder has none.
    """

    id: str
    cite: str
    source_hash: str
    kind: Literal["frame", "model", "field", "item", "value", "chart"]
    table: TableData | None = None
    json_value: Any = None
    display: dict[str, str] | None = None
    chart: LineChart | None = None
    terms: dict[str, str] = {}


class ClaimRef(_ViewModel):
    """One claim of a candidate's verdict and where its cited data is.

    Args:
        lens: the verdict's lens name.
        claim_index: 0-based index into that verdict's claims.
        cites: cite -> `CitedView.id` in `RunView.cited`, None if it could not be resolved.
    """

    lens: str
    claim_index: int
    cites: dict[str, str | None]


class FlagRef(_ViewModel):
    """One flag of a candidate's verdict and where its cited data is; like `ClaimRef`.

    Args:
        lens: the verdict's lens name.
        flag_index: 0-based index into that verdict's flags.
        cites: cite -> `CitedView.id` in `RunView.cited`, None if it could not be resolved.
    """

    lens: str
    flag_index: int
    cites: dict[str, str | None]


class CandidateView(_ViewModel):
    """One candidate: its dossier record (with review), claim and flag references, node statuses.

    Claim and flag cites name stored inputs and are resolved into `RunView.cited`. The review's
    cites name verdicts, claims and flags (not stored values), so they stay as written in
    `record.review` and are not resolved.

    Args:
        node_status: node name -> status for nodes of this candidate and for shared nodes.
    """

    id: str
    record: DossierRecord
    claims: list[ClaimRef]
    flags: list[FlagRef]
    node_status: dict[str, NodeStatus]


class RunSummary(_ViewModel):
    """Run-level headline numbers.

    Args:
        status: the run's status in the index ("running" until it finishes, then e.g. "ok").
        started_at, finished_at: from the index (UTC); finished_at is None while running.
        llm_cost_usd: None if any call's cost is unknown (never guessed).
    """

    run_id: str
    status: str
    started_at: datetime | None
    finished_at: datetime | None
    config: dict[str, Any]
    node_counts: dict[NodeStatus, int]
    cache_hits: int
    llm_input_tokens: int
    llm_output_tokens: int
    llm_cost_usd: float | None


class RunView(_ViewModel):
    """The whole run as plain data, served at `routes.RUN` and read by the run page.

    Args:
        cited: every cited value by `CitedView.id`, deduplicated across candidates.
        source: where this view was built from and whether it is live.
    """

    schema_version: Literal[1] = 1
    summary: RunSummary
    plan: PlanGraph
    candidates: list[CandidateView]
    cited: dict[str, CitedView]
    llm_calls: list[LLMCall]
    source: SourceNote


class RunListItem(_ViewModel):
    """One row of the runs list (`routes.RUNS`).

    Args:
        campaign_id: the campaign that started the run, None for a stand-alone run.
        candidates: number of candidates whose aggregator node has an output (a dossier), counted
            without opening blobs.
        llm_cost_usd: None if any call's cost is unknown (never guessed).
    """

    run_id: str
    status: str
    started_at: datetime | None
    finished_at: datetime | None
    campaign_id: str | None
    candidates: int
    llm_cost_usd: float | None
    source: SourceNote


class CampaignListItem(_ViewModel):
    """One row of the campaigns list (`routes.CAMPAIGNS`).

    Args:
        strata_attr: the candidate attribute campaigns are stratified by, if any.
        strata: stratum names.
        target_total: the campaign's total acceptance target, None if it has none.
        accepted, evaluated: counts so far.
    """

    campaign_id: str
    status: str
    started_at: datetime | None
    finished_at: datetime | None
    brief: AssessmentBrief | None
    strata_attr: str | None
    strata: list[str]
    target_total: int | None
    accepted: int
    evaluated: int
    llm_cost_usd: float | None
    source: SourceNote


class StageCount(_ViewModel):
    """Funnel counts for one stage.

    Args:
        stage: "stage[k]", "acceptance" or "review".
        entered, passed, rejected: candidates that reached it, passed it, and were rejected at it.
    """

    stage: str
    entered: int
    passed: int
    rejected: int


class StratumView(_ViewModel):
    """One stratum's progress against its target.

    Args:
        rejected_at: stage label -> number rejected there.
        pass_rate: posterior mean under the campaign's prior.
    """

    stratum: str
    target: int
    available: int
    drawn: int
    accepted: int
    rejected_at: dict[str, int]
    pass_rate: float


class CampaignRunView(_ViewModel):
    """A per-candidate-set run a campaign used, with its status and cost.

    Args:
        stage: "stage[k]" or "review", the stage the run served.
        status: the run's index status; None if the run is not (yet) readable.
    """

    run_id: str
    batch: int
    stage: str
    status: str | None
    llm_cost_usd: float | None


class CampaignView(_ViewModel):
    """A whole campaign as plain data, served at `routes.CAMPAIGN`.

    Args:
        config: the stored campaign config.
        snapshot_hash: blob hash of the population snapshot; None until it is known.
        members, excluded: snapshot size and exclusions; snapshot_notes explain them.
        funnel: per-stage counts in stage order.
        accepted: accepted candidate ids.
        llm_cost_usd: None if any call's cost is unknown.
    """

    schema_version: Literal[1] = 1
    campaign_id: str
    status: str
    started_at: datetime | None
    finished_at: datetime | None
    config: dict[str, Any]
    brief: AssessmentBrief | None
    strata_attr: str | None
    snapshot_hash: str | None
    members: int
    excluded: int
    snapshot_notes: list[str]
    funnel: list[StageCount]
    strata: list[StratumView]
    shortfall: list[Shortfall]
    stop_reason: StopReason | None
    draws: list[DrawRecord]
    decisions: list[CandidateDecision]
    runs: list[CampaignRunView]
    evaluated: int
    accepted: list[str]
    llm_cost_usd: float | None
    source: SourceNote
