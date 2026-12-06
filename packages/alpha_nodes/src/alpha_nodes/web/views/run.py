"""The generic run view builder and the runs-list row; see documentation/design/frontend.md, Views.

`build_run_view` is `lensgraph.view.build.build_run_view` moved over (lensgraph's copy stays until
the removal task) with three changes: it reads through a `RunReader` (the index or an events
log, F20) instead of a `RunIndex`, it fills `CitedView.terms` from the glossary's field-to-term
map, and it sets `RunView.source`. It never opens a database; the caller supplies the reader,
the blob store and the `SourceNote`. Generic: no finance imports.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any, get_args

from lensgraph.lineage import CitedValue, UnresolvedCitation, resolve_citation
from lensgraph.plan import NodeResult, NodeStatus
from lensgraph.records import DossierRecord
from lensgraph.store.base import BlobStore, RunReader
from lensgraph.verdict import Dossier, DossierReview, LensVerdict
from pydantic import BaseModel

from .cited import cited_view, json_safe, sum_costs
from .models import (
    CandidateView,
    CitedView,
    ClaimRef,
    FlagRef,
    RunListItem,
    RunSummary,
    RunView,
    SourceNote,
)

ResultKey = tuple[str, str | None]
"""(node name, candidate id or None for a shared node): how a run's node results are looked up."""


def _panel_nodes(config: dict[str, Any]) -> tuple[str | None, bool]:
    """(aggregator node name, whether a reviewer runs) from the stored `RunSpec` config."""
    panel = config.get("panel")
    if not isinstance(panel, dict):
        return None, False
    return panel.get("aggregator", "dossier"), bool(panel.get("reviewer"))


def _by_key(results: Sequence[NodeResult]) -> dict[ResultKey, NodeResult]:
    """A run's node results by (node, candidate); the reader has no per-node lookup."""
    return {(r.key.name, r.key.candidate): r for r in results}


def _output(result: NodeResult | None, blobs: BlobStore) -> Any:
    """The stored output of a node result, or None if it has none or the blob is gone."""
    if result is None or result.output_hash is None:
        return None
    try:
        return blobs.get(result.output_hash)
    except Exception:  # noqa: BLE001  # a missing blob leaves a gap in the view, not an error
        return None


def _parent(cited: CitedValue, blobs: BlobStore) -> BaseModel | None:
    """For a single-field cite, its parent model (the field's `prefix_field` and term context)."""
    if cited.kind != "field":
        return None
    parent = blobs.get(cited.source_hash)
    return parent if isinstance(parent, BaseModel) else None


def _resolve_cites(
    verdict: LensVerdict,
    cites: list[str],
    blobs: BlobStore,
    cited: dict[str, CitedView],
    max_rows: int,
    field_terms: Mapping[str, str],
) -> dict[str, str | None]:
    """Resolve `cites` of `verdict` into the shared `cited` map; unresolvable cites map to None."""
    ids: dict[str, str | None] = {}
    for cite in dict.fromkeys(cites):
        try:
            resolved = resolve_citation(verdict, cite, blobs)
            parent = _parent(resolved, blobs)
            view = cited_view(
                resolved,
                max_rows=max_rows,
                cite_units=verdict.provenance.cite_units,
                row=json_safe(parent) if parent is not None else None,
                parent_model=type(parent).__name__ if parent is not None else None,
                field_terms=field_terms,
            )
        except UnresolvedCitation:
            ids[cite] = None
            continue
        cited.setdefault(view.id, view)
        ids[cite] = view.id
    return ids


def _candidate_refs(
    cand: str,
    record: DossierRecord,
    statuses: dict[str, NodeStatus],
    blobs: BlobStore,
    cited: dict[str, CitedView],
    max_rows: int,
    field_terms: Mapping[str, str],
) -> CandidateView:
    """Resolve the record's claim and flag citations (adding values to `cited`)."""
    claims: list[ClaimRef] = []
    flags: list[FlagRef] = []
    for verdict in record.dossier.verdicts:
        for i, claim in enumerate(verdict.claims):
            ids = _resolve_cites(verdict, claim.cites, blobs, cited, max_rows, field_terms)
            claims.append(ClaimRef(lens=verdict.lens, claim_index=i, cites=ids))
        for i, flag in enumerate(verdict.flags):
            ids = _resolve_cites(verdict, flag.cites, blobs, cited, max_rows, field_terms)
            flags.append(FlagRef(lens=verdict.lens, flag_index=i, cites=ids))
    return CandidateView(id=cand, record=record, claims=claims, flags=flags, node_status=statuses)


def _statuses(results: Sequence[NodeResult], cand: str) -> dict[str, NodeStatus]:
    """Node name -> status for `cand`'s nodes and the shared ones (candidate-specific wins)."""
    shared: dict[str, NodeStatus] = {
        r.key.name: r.status for r in results if r.key.candidate is None
    }
    own: dict[str, NodeStatus] = {r.key.name: r.status for r in results if r.key.candidate == cand}
    return {**shared, **own}


def _dossier_candidate(
    run_id: str,
    cand: str,
    created_at: datetime,
    config: dict[str, Any],
    results: Sequence[NodeResult],
    by_key: Mapping[ResultKey, NodeResult],
    blobs: BlobStore,
    cited: dict[str, CitedView],
    max_rows: int,
    field_terms: Mapping[str, str],
) -> CandidateView | None:
    """`cand`'s view from its aggregator dossier (and review), or None when it has no dossier."""
    aggregator, has_reviewer = _panel_nodes(config)
    if aggregator is None:
        return None
    dossier = _output(by_key.get((aggregator, cand)), blobs)
    if not isinstance(dossier, Dossier):
        return None
    review = _output(by_key.get(("review", cand)), blobs) if has_reviewer else None
    record = DossierRecord(
        run_id=run_id,
        created_at=created_at,
        dossier=dossier,
        review=review if isinstance(review, DossierReview) else None,
    )
    return _candidate_refs(
        cand, record, _statuses(results, cand), blobs, cited, max_rows, field_terms
    )


def _created_at(run_id: str, reader: RunReader) -> datetime:
    """The run's finish time, else its start; a run with neither raises `ValueError`."""
    info = reader.run_info(run_id)
    created_at = info.finished_at or info.started_at
    if created_at is None:
        raise ValueError(f"run {run_id!r} has no start time in the index")
    return created_at


def build_run_view(
    run_id: str,
    reader: RunReader,
    blobs: BlobStore,
    *,
    source: SourceNote,
    max_rows: int = 200,
    field_terms: Mapping[str, str] = {},
) -> RunView:
    """Build the `RunView` of `run_id` from a `RunReader` and the blobs alone.

    `DossierRecord.created_at` is the run's finish time (else its start); a run with neither
    raises `ValueError`. Candidates are those with a stored dossier from the panel's aggregator
    (named in the run config), in plan order, and LLM calls are sorted by node and candidate (a
    reader returns completion order, which varies). A cite whose blob or field is gone maps to
    None; frames keep their last `max_rows` rows. A running run (no dossiers yet) has no
    candidates and counts the nodes finished so far.

    Args:
        source: where the reader's data came from, passed on as `RunView.source`.
        field_terms: glossary map (`views.glossary.field_terms`) giving cited fields their terms.
    """
    config = reader.run_config(run_id)
    info = reader.run_info(run_id)
    created_at = _created_at(run_id, reader)
    results = reader.node_results(run_id)
    plan = reader.plan_graph(run_id)
    calls = sorted(
        reader.llm_calls(run_id), key=lambda c: (c.node, c.candidate or "", c.model, c.attempts)
    )
    by_key = _by_key(results)

    cited: dict[str, CitedView] = {}
    candidates: list[CandidateView] = []
    plan_order = list(dict.fromkeys(n.key.candidate for n in plan.nodes if n.key.candidate))
    ordered = sorted(
        {r.key.candidate for r in results if r.key.candidate is not None},
        key=lambda c: (plan_order.index(c) if c in plan_order else len(plan_order), c),
    )
    for cand in ordered:
        view = _dossier_candidate(
            run_id, cand, created_at, config, results, by_key, blobs, cited, max_rows, field_terms
        )
        if view is not None:
            candidates.append(view)

    counts = Counter(r.status for r in results)
    summary = RunSummary(
        run_id=run_id,
        status=info.status,
        started_at=info.started_at,
        finished_at=info.finished_at,
        config=json_safe(config),
        node_counts={s: counts.get(s, 0) for s in get_args(NodeStatus)},
        cache_hits=sum(r.cache_hit for r in results),
        llm_input_tokens=sum(c.input_tokens for c in calls),
        llm_output_tokens=sum(c.output_tokens for c in calls),
        llm_cost_usd=sum_costs(c.cost_usd for c in calls),
    )
    return RunView(
        summary=summary, plan=plan, candidates=candidates, cited=cited, llm_calls=calls, source=source
    )


def candidate_view(
    run_id: str,
    candidate: str,
    reader: RunReader,
    blobs: BlobStore,
    *,
    max_rows: int = 200,
    field_terms: Mapping[str, str] = {},
) -> tuple[CandidateView, dict[str, CitedView]] | None:
    """One candidate's view of `run_id` with the cited values its claims and flags point at.

    The same code path as the candidates of `build_run_view`, for callers that need a single
    candidate (the finance `CompanyView`). None when the candidate has no dossier in the run.
    """
    results = reader.node_results(run_id)
    cited: dict[str, CitedView] = {}
    view = _dossier_candidate(
        run_id, candidate, _created_at(run_id, reader), reader.run_config(run_id), results,
        _by_key(results), blobs, cited, max_rows, field_terms,
    )
    return None if view is None else (view, cited)


def run_list_item(
    run_id: str, reader: RunReader, *, campaign_id: str | None, source: SourceNote
) -> RunListItem:
    """The runs-list row of `run_id`, from the same records as `build_run_view`'s summary.

    Needs no blobs, so `candidates` counts the candidates whose aggregator node has an output (the
    ones that have a stored dossier) rather than opening each dossier.
    """
    info = reader.run_info(run_id)
    aggregator, _ = _panel_nodes(reader.run_config(run_id))
    results = reader.node_results(run_id)
    candidates = {
        r.key.candidate
        for r in results
        if r.key.name == aggregator and r.key.candidate is not None and r.output_hash is not None
    }
    return RunListItem(
        run_id=run_id,
        status=info.status,
        started_at=info.started_at,
        finished_at=info.finished_at,
        campaign_id=campaign_id,
        candidates=len(candidates),
        llm_cost_usd=sum_costs(c.cost_usd for c in reader.llm_calls(run_id)),
        source=source,
    )
