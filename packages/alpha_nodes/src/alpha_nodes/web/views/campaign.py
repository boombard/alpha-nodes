"""The generic campaign view builder and the campaigns-list row; see documentation/design/frontend.md, Views.

`build_campaign_view` reads a campaign through a `CampaignReader` (index or events log, F20), the
population snapshot blob and each linked run's `RunReader` (for cost). Strata, targets and pass
rates are computed with `lensgraph.campaign.allocate` from the snapshot, the stored config and
the decisions, so running, aborted and finished campaigns share one path; for a finished `ok`
campaign they equal the `CampaignResult` blob's. Generic: no finance imports.
"""

from collections import Counter
from collections.abc import Sequence

from lensgraph.campaign import (
    CampaignConfig,
    CampaignResult,
    CampaignSpec,
    PopulationSnapshot,
    pass_rate,
    stratum_key,
    stratum_parts,
    stratum_targets,
)
from lensgraph.campaign.models import (
    CampaignRunLink,
    CandidateDecision,
    DrawRecord,
    Shortfall,
    StopReason,
)
from lensgraph.store.base import BlobStore, CampaignReader, RunReader

from .cited import sum_costs
from .models import (
    CampaignListItem,
    CampaignRunView,
    CampaignView,
    SourceNote,
    StageCount,
    StratumView,
)


def _stage_labels(spec: CampaignSpec) -> list[str]:
    """Decision stage labels in order: `stage[k]` per stage, `acceptance`, and `review` if any."""
    labels = [f"stage[{k}]" for k in range(len(spec.stages))]
    return [*labels, "acceptance", *(["review"] if spec.review is not None else [])]


def _funnel(labels: Sequence[str], decisions: Sequence[CandidateDecision]) -> list[StageCount]:
    """Entered/passed/rejected per stage label, counted over every decision."""
    counts = Counter((d.stage, d.outcome) for d in decisions)
    return [
        StageCount(
            stage=label,
            entered=counts[label, "pass"] + counts[label, "reject"],
            passed=counts[label, "pass"],
            rejected=counts[label, "reject"],
        )
        for label in labels
    ]


def _accepted_by_stratum(
    spec: CampaignSpec, decisions: Sequence[CandidateDecision]
) -> dict[str, list[str]]:
    """Stratum -> accepted candidate ids, in decision order.

    Accepted means the candidate's last decision is a pass at the final step: `review` when the
    spec has one, else `acceptance`.
    """
    final = "review" if spec.review is not None else "acceptance"
    last = {d.candidate: d for d in decisions}  # decisions are in order, so the last one wins
    accepted: dict[str, list[str]] = {}
    for cand, d in last.items():
        if d.stage == final and d.outcome == "pass":
            accepted.setdefault(d.stratum, []).append(cand)
    return accepted


def _strata(
    spec: CampaignSpec,
    snapshot: PopulationSnapshot,
    draws: Sequence[DrawRecord],
    decisions: Sequence[CandidateDecision],
    accepted: dict[str, list[str]],
) -> tuple[list[StratumView], list[Shortfall]]:
    """Per-stratum progress against target (sorted by name, as `CampaignResult`) and the shortfall."""
    keyed = [(stratum_key(m.attrs, spec.strata_attrs) or "", stratum_parts(m.attrs, spec.strata_attrs) or ()) for m in snapshot.members]
    sizes = Counter(name for name, _ in keyed)
    targets = stratum_targets(spec.quotas, sizes, dict(keyed))
    drawn = Counter(d.stratum for d in draws)
    rejected: dict[str, Counter[str]] = {}
    for d in decisions:
        if d.outcome == "reject":
            rejected.setdefault(d.stratum, Counter())[d.stage] += 1
    strata: list[StratumView] = []
    shortfall: list[Shortfall] = []
    for name in sorted(sizes):
        rejected_at = dict(rejected.get(name, {}))
        n_accepted = len(accepted.get(name, []))
        strata.append(
            StratumView(
                stratum=name,
                target=targets[name],
                available=sizes[name],
                drawn=drawn[name],
                accepted=n_accepted,
                rejected_at=rejected_at,
                pass_rate=pass_rate(spec.prior, n_accepted, sum(rejected_at.values())),
            )
        )
        if n_accepted < targets[name]:
            reason = "exhausted" if sizes[name] - drawn[name] == 0 else "stopped"
            shortfall.append(
                Shortfall(stratum=name, target=targets[name], accepted=n_accepted, reason=reason)
            )
    return strata, shortfall


def _run_views(links: Sequence[CampaignRunLink], runs: RunReader) -> list[CampaignRunView]:
    """Each linked run with its index status and cost; a run the reader does not know has None."""
    views: list[CampaignRunView] = []
    for link in links:
        try:
            status: str | None = runs.run_info(link.run_id).status
        except KeyError:
            status = None
        cost = (
            sum_costs(c.cost_usd for c in runs.llm_calls(link.run_id)) if status is not None else None
        )
        views.append(
            CampaignRunView(
                run_id=link.run_id,
                batch=link.batch,
                stage=link.stage,
                status=status,
                llm_cost_usd=cost,
            )
        )
    return views


def _stop_reason(result_hash: str | None, blobs: BlobStore) -> StopReason | None:
    """The stop reason of the `CampaignResult` blob; None for a campaign with no result (yet)."""
    if result_hash is None:
        return None
    result = blobs.get(result_hash)
    return result.stop_reason if isinstance(result, CampaignResult) else None


def build_campaign_view(
    campaign_id: str,
    reader: CampaignReader,
    runs: RunReader,
    blobs: BlobStore,
    *,
    source: SourceNote,
) -> CampaignView:
    """Build the `CampaignView` of `campaign_id` from its reader, the snapshot blob and its runs.

    Works for running, aborted and finished campaigns alike: everything but `stop_reason` (read
    from the `CampaignResult` blob, None without one) is computed from the snapshot, the stored
    config, the draws and the decisions. `llm_cost_usd` is the sum over the linked runs' LLM
    calls, None if any is unknown or a linked run is unreadable.

    Args:
        runs: reader for the linked runs' status and cost.
        source: where the reader's data came from, passed on as `CampaignView.source`.
    """
    record = reader.campaign_record(campaign_id)
    # Configs recorded before TASK-106 (report writing removed) carry a `report` key that the strict
    # CampaignConfig rejects. Drop it from the stored copy only: YAML files that still have it keep failing.
    config = CampaignConfig.model_validate({k: v for k, v in record.config.items() if k != "report"})
    spec = config.campaign
    snapshot = blobs.get(record.snapshot_hash)
    if not isinstance(snapshot, PopulationSnapshot):
        raise TypeError(f"blob {record.snapshot_hash} is not a PopulationSnapshot")
    draws = reader.campaign_draws(campaign_id)
    decisions = reader.campaign_decisions(campaign_id)
    run_views = _run_views(reader.campaign_runs(campaign_id), runs)
    accepted = _accepted_by_stratum(spec, decisions)
    strata, shortfall = _strata(spec, snapshot, draws, decisions, accepted)
    return CampaignView(
        campaign_id=campaign_id,
        status=record.status,
        started_at=record.started_at,
        finished_at=record.finished_at,
        config=record.config,
        brief=config.brief,
        strata_attr=" / ".join(spec.strata_attrs),
        snapshot_hash=record.snapshot_hash,
        members=len(snapshot.members),
        excluded=len(snapshot.excluded),
        snapshot_notes=snapshot.notes,
        funnel=_funnel(_stage_labels(spec), decisions),
        strata=strata,
        shortfall=shortfall,
        stop_reason=_stop_reason(record.result_hash, blobs),
        draws=draws,
        decisions=decisions,
        runs=run_views,
        evaluated=len(draws),
        accepted=[c for s in strata for c in accepted.get(s.stratum, [])],
        llm_cost_usd=sum_costs(r.llm_cost_usd for r in run_views),
        source=source,
    )


def campaign_list_item(view: CampaignView) -> CampaignListItem:
    """The campaigns-list row, derived from the campaign's view (so the two never disagree)."""
    quotas = view.config.get("campaign", {}).get("quotas", {})
    return CampaignListItem(
        campaign_id=view.campaign_id,
        status=view.status,
        started_at=view.started_at,
        finished_at=view.finished_at,
        brief=view.brief,
        strata_attr=view.strata_attr,
        strata=[s.stratum for s in view.strata],
        target_total=quotas.get("total_min"),
        accepted=len(view.accepted),
        evaluated=view.evaluated,
        llm_cost_usd=view.llm_cost_usd,
        source=view.source,
    )
