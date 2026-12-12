"""The campaign loop: staged partial panels, reject-only review, budgets and persistence.

`acampaign` is the outer loop of documentation/design/core/campaigns.md, Campaigns: snapshot the
population, then batch by batch allocate, draw, run the cumulative stages with their gates, accept,
review (reject-only), and record every draw and decision in the run index (Artifact store and run
index). Per-candidate work is delegated to `arun`, so the memo cache makes reruns cheap.
"""

import math
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from ..config import RunConfig
from ..executor.base import RunAborted
from ..graph import ParamsError, UnknownNodeError, resolve_classes
from ..hashing import content_hash
from ..observe import Observer, guarded
from ..panel import Panel, dossiers, panel_registry
from ..plan import NodeKey
from ..registry import NodeRegistry
from ..review import DossierReviewer
from ..run import arun
from ..sources.catalog import build_source_store
from ..store.duckdb_index import DuckDBRunIndex
from ..store.files import FileBlobStore
from ..types import CandidateRef
from ..verdict import Dossier, DossierReview
from .allocate import (
    StratumState,
    allocate,
    draw_order,
    pass_rate,
    ranked_order,
    stratum_key,
    stratum_parts,
    stratum_targets,
)
from .config import CampaignConfig
from .models import (
    CampaignResult,
    CampaignSpec,
    CandidateDecision,
    DrawRecord,
    Exclusion,
    PopulationSnapshot,
    Shortfall,
    StopReason,
    StratumStats,
)
from .policies import Decision, DossierPolicy, DrawScores, NodePolicy
from .population import Population
from .registry import CampaignRegistry


class BatchProgress(BaseModel):
    """Campaign progress after one batch, for the CLI's progress lines (M7.6).

    Args:
        batch: zero-based batch number.
        drawn: candidates drawn in this batch, per stratum.
        accepted_total: accepted so far, over all strata.
        total_min: the quota's total target.
        evaluated: candidates drawn so far; `max_evaluated` is the budget it counts against.
        llm_cost_usd: spend so far (calls with an unknown price count as 0 here).
    """

    model_config = ConfigDict(frozen=True)
    batch: int
    drawn: dict[str, int]
    accepted_total: int
    total_min: int
    evaluated: int
    max_evaluated: int
    llm_cost_usd: float
    max_llm_cost_usd: float | None


class _Stratum(BaseModel):
    """Mutable bookkeeping for one stratum while the loop runs (never leaves this module)."""

    name: str
    order: list[str]
    target: int
    cursor: int = 0
    accepted: list[CandidateRef] = []
    failed: int = 0
    rejected_at: dict[str, int] = {}

    @property
    def remaining(self) -> int:
        """Members not yet drawn."""
        return len(self.order) - self.cursor

    def state(self) -> StratumState:
        """The allocation view of this stratum."""
        return StratumState(target=self.target, accepted=len(self.accepted),
                            passed=len(self.accepted), failed=self.failed, remaining=self.remaining)


class _Setup(BaseModel):
    """The registered objects of a campaign, resolved and validated before any fetch."""

    model_config = ConfigDict(arbitrary_types_allowed=True)
    population: Population
    gates: list[DossierPolicy | NodePolicy | None]
    acceptance: DossierPolicy


def _validate(config: CampaignConfig, registry: NodeRegistry, campaigns: CampaignRegistry) -> _Setup:
    """Resolve every registered name of the spec; `ParamsError` names the first bad one.

    Checks the population, gates, acceptance policy, that every stage lens and the reviewer are in
    `registry`, that explicit quotas reach `total_min`, that the reviewer is a `DossierReviewer`, that `reject_on_flags` are codes it
    can raise, and that every `review.evidence` name is a registered node.
    """
    spec = config.campaign
    population = campaigns.population(spec.population)
    gates = [campaigns.policy(s.gate) if s.gate else None for s in spec.stages]
    acceptance = campaigns.policy(spec.acceptance)
    if not isinstance(acceptance, DossierPolicy):
        raise ParamsError(f"acceptance policy {acceptance.name!r} reads node outputs; acceptance needs a dossier policy")
    quotas = spec.quotas
    if quotas.mode == "explicit" and sum(quotas.per_stratum_min.values()) < quotas.total_min:
        raise ParamsError(
            f"explicit quotas: sum of per_stratum_min ({sum(quotas.per_stratum_min.values())}) "
            f"is below total_min ({quotas.total_min})"
        )
    known = set(registry.names())
    for stage, gate in zip(spec.stages, gates, strict=True):
        unknown = [name for name in [*stage.lenses, *stage.nodes] if name not in known]
        if unknown:
            raise ParamsError(f"unknown lens or node {unknown[0]!r}; known nodes: {sorted(known)}")
        if stage.nodes:
            if not isinstance(gate, NodePolicy):
                raise ParamsError(f"a node stage ({stage.nodes}) needs a node policy gate, got {stage.gate and stage.gate.name!r}")
            gate.check({n: registry.get(n) for n in stage.nodes})
        elif isinstance(gate, NodePolicy):
            raise ParamsError(f"gate {gate.name!r} reads node outputs; it belongs on a node stage, not a lens stage")
    if spec.draw is not None:
        _check_draw_node(spec.draw.node, registry)
    if spec.review is not None:
        name = spec.review.reviewer
        try:
            cls = registry.get(name)
        except UnknownNodeError as exc:
            raise ParamsError(f"unknown reviewer {name!r}") from exc
        if not issubclass(cls, DossierReviewer):
            raise ParamsError(f"review.reviewer {name!r} is not a DossierReviewer")
        bad = sorted(set(spec.review.reject_on_flags) - cls.flag_codes)
        if bad:
            raise ParamsError(f"review.reject_on_flags {bad} are not flag codes of {name!r}")
        missing = sorted(set(spec.review.evidence) - known)
        if missing:
            raise ParamsError(f"review.evidence names unknown nodes {missing}; known nodes: {sorted(known)}")
    return _Setup(population=population, gates=gates, acceptance=acceptance)


def _check_draw_node(name: str, registry: NodeRegistry) -> None:
    """The draw node must be registered, shared, and declare an output with `score(candidate_id)`; else `ParamsError`."""
    try:
        cls = registry.get(name)
    except UnknownNodeError as exc:
        raise ParamsError(f"draw.node {name!r} is not a registered node") from exc
    if cls.scope != "shared":
        raise ParamsError(f"draw.node {name!r} is not a shared node: it scores the whole population once")
    if not (isinstance(cls.output, type) and issubclass(cls.output, DrawScores)):
        raise ParamsError(f"draw.node {name!r} output {cls.output!r} has no score(candidate_id) method (DrawScores)")


@contextmanager
def _open_index(store_root: Path) -> Iterator[DuckDBRunIndex]:
    """Open the run index briefly; `arun` is the writer during a run, so never hold it across one."""
    index = DuckDBRunIndex(store_root / "index.duckdb")
    try:
        yield index
    finally:
        index.close()


def _first_missing(m: CandidateRef, strata: Sequence[str]) -> str | None:
    """The first of the `strata` attrs the member lacks, or None."""
    return next((a for a in strata if a not in m.attrs), None)


def _usable(snapshot: PopulationSnapshot, strata: Sequence[str]) -> PopulationSnapshot:
    """Move members lacking any stratum attr to `excluded` (reason "no <attr>", the first missing one).

    Every other snapshot field carries over; the snapshot is returned unchanged if none is moved.
    """
    kept = [m for m in snapshot.members if _first_missing(m, strata) is None]
    if len(kept) == len(snapshot.members):
        return snapshot
    dropped = [Exclusion(id=m.id, reason=f"no {a}") for m in snapshot.members if (a := _first_missing(m, strata))]
    return PopulationSnapshot.model_validate({
        **snapshot.model_dump(),
        "members": [m.model_dump() for m in kept],
        "excluded": [*(e.model_dump() for e in snapshot.excluded), *(e.model_dump() for e in dropped)],
    })


class _Loop:
    """The state and steps of one campaign run (`acampaign` builds and drives it)."""

    def __init__(self, config: CampaignConfig, registry: NodeRegistry, setup: _Setup, *,
                 store_root: Path, services: Mapping[str, Any], blobs: FileBlobStore,
                 clock: Callable[[], float], started: float,
                 on_batch: Callable[[BatchProgress], None] | None, observer: Observer) -> None:
        self.config = config
        self.spec: CampaignSpec = config.campaign
        self.registry = registry
        self.setup = setup
        self.store_root = store_root
        self.services = services
        self.blobs = blobs
        self.clock = clock
        self.on_batch = on_batch
        self.observer = observer
        self.started = started  # taken when `acampaign` began, so the snapshot counts
        self.campaign_id = ""
        self.strata: dict[str, _Stratum] = {}
        self.members: dict[str, CandidateRef] = {}
        self.draws: list[DrawRecord] = []
        self.decisions: list[CandidateDecision] = []
        self.run_ids: list[str] = []
        self.evaluated = 0
        self.cost = 0.0
        self.cost_unknown = False
        self._flushed = 0  # decisions already written to the index
        self.scores: dict[str, float | None] = {}  # ranked draw only: the draw node's score per member

    def stratum_of(self, c: CandidateRef) -> str:
        """The member's stratum name (`_usable` already removed members lacking a strata attr)."""
        name = stratum_key(c.attrs, self.spec.strata_attrs)
        assert name is not None
        return name

    def prepare(self, snapshot: PopulationSnapshot) -> None:
        """Group the snapshot's members into strata with targets and seeded draw orders."""
        groups: dict[str, list[str]] = {}
        parts: dict[str, tuple[str, ...]] = {}
        for m in snapshot.members:
            self.members[m.id] = m
            name = self.stratum_of(m)
            groups.setdefault(name, []).append(m.id)
            parts[name] = stratum_parts(m.attrs, self.spec.strata_attrs) or ()
        targets = stratum_targets(self.spec.quotas, {s: len(ids) for s, ids in groups.items()}, parts)
        for name in sorted(groups):
            self.strata[name] = _Stratum(
                name=name, target=targets[name],
                order=draw_order(groups[name], seed=self.spec.seed, stratum=name),
            )

    # -- stopping ------------------------------------------------------------------------

    def accepted_total(self) -> int:
        """Accepted candidates over all strata."""
        return sum(len(s.accepted) for s in self.strata.values())

    def stop_reason(self) -> StopReason | None:
        """Why to stop before the next batch, or None to continue (checked in the documented order)."""
        budget = self.spec.budget
        if (all(len(s.accepted) >= s.target for s in self.strata.values())
                and self.accepted_total() >= self.spec.quotas.total_min):
            return "quotas_met"
        if self.evaluated >= budget.max_evaluated:
            return "budget_evaluated"
        if self.cost_unknown:
            return "cost_unknown"
        if budget.max_llm_cost_usd is not None and self.cost >= budget.max_llm_cost_usd:
            return "budget_cost"
        if budget.max_wall_s is not None and self.clock() - self.started >= budget.max_wall_s:
            return "budget_wall_time"
        return None

    # -- the loop --------------------------------------------------------------------------

    async def run(self) -> StopReason:
        """Run batches until a stop condition holds; returns the stop reason."""
        if self.spec.draw is not None:
            await self._rank(self.spec.draw.node, self.spec.draw.descending)
        batch = 0
        while (reason := self.stop_reason()) is None:
            counts = allocate(
                {n: s.state() for n, s in self.strata.items()},
                prior=self.spec.prior, batch_size=self.spec.batch_size,
                remaining_evaluations=self.spec.budget.max_evaluated - self.evaluated,
                per_stratum_max=self.spec.quotas.per_stratum_max,
            )
            if not any(counts.values()):
                return "exhausted"
            await self._batch(batch, counts)
            batch += 1
        return reason

    async def _rank(self, node: str, descending: bool) -> None:
        """Ranked draw: score every member once with the shared `node` (a draw run: batch number 0, stage "draw") and reorder each stratum.

        The order is fixed here and never recomputed, so a resumed campaign draws the same sequence.
        Raises `ParamsError` if the node failed or its output is not a `DrawScores`.
        """
        result = await self._arun(0, "draw", [], list(self.members.values()), targets=[node])
        value = result.values.get(NodeKey(name=node, candidate=None))
        if not isinstance(value, DrawScores):
            raise ParamsError(f"draw.node {node!r} produced no usable scores (failed, or its output has no score())")
        for i in self.members:
            s = value.score(i)
            self.scores[i] = None if s is None or math.isnan(s) else float(s)
        for s in self.strata.values():
            s.order = ranked_order(s.order, self.scores, descending=descending)

    async def _batch(self, batch: int, counts: Mapping[str, int]) -> None:
        """Draw, run every stage, review, and record one batch."""
        drawn: list[DrawRecord] = []
        for name, n in counts.items():
            s = self.strata[name]
            ids = s.order[s.cursor:s.cursor + n]
            s.cursor += len(ids)
            drawn += [DrawRecord(batch=batch, stratum=name, candidate=i, score=self.scores.get(i)) for i in ids]
        self.draws += drawn
        self.evaluated += len(drawn)
        with _open_index(self.store_root) as index:
            index.record_draws(self.campaign_id, drawn)
            stored = index.campaign_draws(self.campaign_id, offset=len(self.draws) - len(drawn)) if drawn else []
        if stored:
            self.observer.draws_recorded(self.campaign_id, stored)
        survivors = [self.members[d.candidate] for d in drawn]
        last = len(self.spec.stages) - 1
        for k in range(last + 1):
            if not survivors:
                break
            survivors = await self._stage(batch, k, survivors, is_last=k == last)
        if survivors and self.spec.review is not None:
            survivors = await self._review(batch, survivors)
        for c in survivors:
            self.strata[self.stratum_of(c)].accepted.append(c)
        if self.on_batch is not None:
            self.on_batch(BatchProgress(
                batch=batch, drawn={n: c for n, c in counts.items() if c}, evaluated=self.evaluated,
                accepted_total=self.accepted_total(), total_min=self.spec.quotas.total_min,
                max_evaluated=self.spec.budget.max_evaluated, llm_cost_usd=self.cost,
                max_llm_cost_usd=self.spec.budget.max_llm_cost_usd,
            ))

    async def _stage(self, batch: int, k: int, cands: list[CandidateRef], *, is_last: bool
                     ) -> list[CandidateRef]:
        """Run stage k's cumulative panel (or nodes) over `cands`, apply its gate (and acceptance if last)."""
        stage = self.spec.stages[k]
        gate = self.setup.gates[k]
        if stage.nodes:
            assert isinstance(gate, NodePolicy)
            return await self._node_stage(batch, k, stage.nodes, gate, cands)
        assert not isinstance(gate, NodePolicy)
        result = await self._arun(batch, f"stage[{k}]", self.spec.stage_lenses(k), cands)
        found = {d.candidate.id: d for d in dossiers(result)}
        survivors = self._decide(
            batch, f"stage[{k}]", cands, found, result.run_id,
            lambda d: gate.decide(d) if gate else Decision(outcome="pass", rule="no_gate",
                                                           reason="the stage has no gate"),
        )
        if is_last:
            survivors = self._decide(batch, "acceptance", survivors, found, result.run_id,
                                     self.setup.acceptance.decide)
        return survivors

    async def _node_stage(self, batch: int, k: int, nodes: list[str], gate: NodePolicy,
                          cands: list[CandidateRef]) -> list[CandidateRef]:
        """Run just `nodes` over `cands` and reject by `gate`; a candidate with a failed node is `run_failed`."""
        result = await self._arun(batch, f"stage[{k}]", [], cands, targets=nodes)
        survivors: list[CandidateRef] = []
        for c in cands:
            values = {n: result.values.get(NodeKey(name=n, candidate=c.id)) for n in nodes}
            if any(v is None for v in values.values()):
                decision = Decision(outcome="reject", rule="run_failed", reason="a stage node failed")
            else:
                decision = gate.decide_nodes(values, c)
            self._record(batch, f"stage[{k}]", c, decision, result.run_id)
            if decision.outcome == "pass":
                survivors.append(c)
        self._flush_decisions()
        return survivors

    async def _review(self, batch: int, accepted: list[CandidateRef]) -> list[CandidateRef]:
        """Reject-only review of the accepted: flags in `reject_on_flags` demote, nothing promotes."""
        review = self.spec.review
        assert review is not None
        lenses = self.spec.stage_lenses(len(self.spec.stages) - 1)
        result = await self._arun(batch, "review", lenses, accepted, reviewer=review.reviewer,
                                evidence=review.evidence)
        codes = set(review.reject_on_flags)
        out: list[CandidateRef] = []
        for c in accepted:
            value = result.values.get(NodeKey(name="review", candidate=c.id))
            if not isinstance(value, DossierReview):
                decision = Decision(outcome="reject", rule="review_failed",
                                    reason="the review failed; no unreviewed acceptance")
            else:
                hits = [f for f in value.flags if f.code in codes]
                if hits:
                    reason = "; ".join(f"{f.code}: {f.text}" for f in hits)
                    decision = Decision(outcome="reject", rule="review", reason=reason)
                else:
                    # Non-rejecting flags (evidence_gap, lens_disagreement) stay visible in the decision.
                    noted = "; ".join(f"{f.code}: {f.text}" for f in value.flags)
                    reason = "no rejecting flags" + (f"; {noted}" if noted else "")
                    decision = Decision(outcome="pass", rule="review", reason=reason)
            self._record(batch, "review", c, decision, result.run_id)
            if decision.outcome == "pass":
                out.append(c)
        self._flush_decisions()
        return out

    def _decide(self, batch: int, stage: str, cands: Sequence[CandidateRef],
                found: Mapping[str, Dossier], run_id: str,
                policy: Callable[[Dossier], Decision]) -> list[CandidateRef]:
        """Apply `policy` to each candidate's dossier; a missing dossier is rejected `run_failed`."""
        survivors: list[CandidateRef] = []
        for c in cands:
            dossier = found.get(c.id)
            if dossier is None:
                decision = Decision(outcome="reject", rule="run_failed",
                                    reason="no dossier: the aggregator failed")
            else:
                decision = policy(dossier)
            self._record(batch, stage, c, decision, run_id)
            if decision.outcome == "pass":
                survivors.append(c)
        self._flush_decisions()
        return survivors

    def _record(self, batch: int, stage: str, c: CandidateRef, decision: Decision, run_id: str) -> None:
        """Remember one decision (written to the index by `_flush_decisions`) and count rejections."""
        stratum = self.stratum_of(c)
        self.decisions.append(CandidateDecision(
            candidate=c.id, stratum=stratum, batch=batch, stage=stage, outcome=decision.outcome,
            rule=decision.rule, reason=decision.reason, run_id=run_id,
        ))
        if decision.outcome == "reject":
            s = self.strata[stratum]
            s.failed += 1
            s.rejected_at = {**s.rejected_at, stage: s.rejected_at.get(stage, 0) + 1}

    def _flush_decisions(self) -> None:
        """Write decisions not yet in the index (the tail of `self.decisions`)."""
        with _open_index(self.store_root) as index:
            index.record_decisions(self.campaign_id, self.decisions[self._flushed:])
            stored = index.campaign_decisions(self.campaign_id, offset=self._flushed)
        if stored:
            self.observer.decisions_recorded(self.campaign_id, stored)
        self._flushed = len(self.decisions)

    async def _arun(self, batch: int, stage: str, lenses: list[str], cands: list[CandidateRef],
                    *, reviewer: str | None = None, evidence: list[str] | None = None,
                    targets: list[str] | None = None) -> Any:
        """One `arun` over `cands`; links the run to the campaign and adds its LLM cost.

        With `targets` (a node stage) the run computes just those nodes, with no panel.
        """
        cfg = self.config
        panel = None if targets else Panel(lenses=lenses, reviewer=reviewer, reviewer_evidence=evidence or [])
        # `nodes` params for lenses added at a later stage (or the reviewer) are not in this graph.
        in_graph = (resolve_classes(targets or [], self.registry) if panel is None
                    else resolve_classes(panel.targets(), panel_registry(panel, self.registry)))
        spec = RunConfig(
            registry=cfg.registry, brief=cfg.brief, panel=panel, targets=targets or [], candidates=cands,
            nodes={n: p for n, p in cfg.nodes.items() if n in in_graph}, limits=cfg.limits, profile_override=cfg.profile_override,
        )
        try:
            result = await arun(spec, self.registry, store_root=self.store_root, services=self.services,
                               observer=self.observer)
        except RunAborted as exc:
            self._account(batch, stage, exc.result.run_id)
            raise
        self._account(batch, stage, result.run_id)
        return result

    def _account(self, batch: int, stage: str, run_id: str) -> None:
        """Record the run under the campaign and add the cost of its model calls."""
        self.run_ids.append(run_id)
        with _open_index(self.store_root) as index:
            index.record_campaign_run(self.campaign_id, run_id, batch, stage)
            calls = index.llm_calls(run_id)
            link = index.campaign_runs(self.campaign_id, offset=len(self.run_ids) - 1)[0]
        self.observer.run_linked(self.campaign_id, link)
        self.cost += sum(c.cost_usd or 0.0 for c in calls)
        if self.spec.budget.max_llm_cost_usd is not None and any(c.cost_usd is None for c in calls):
            self.cost_unknown = True

    # -- result ----------------------------------------------------------------------------

    def result(self, snapshot_hash: str, stop: StopReason) -> CampaignResult:
        """Assemble the `CampaignResult`: accepted set, stats, shortfall and the audit trail."""
        stats = [
            StratumStats(
                stratum=s.name, target=s.target, available=len(s.order), drawn=s.cursor,
                rejected_at=s.rejected_at, accepted=len(s.accepted),
                pass_rate=pass_rate(self.spec.prior, len(s.accepted), s.failed),
            )
            for s in self.strata.values()
        ]
        shortfall = [
            Shortfall(stratum=s.name, target=s.target, accepted=len(s.accepted),
                      reason="exhausted" if s.remaining == 0 else "stopped")
            for s in self.strata.values() if len(s.accepted) < s.target
        ]
        return CampaignResult(
            campaign_id=self.campaign_id, snapshot_hash=snapshot_hash, stop_reason=stop,
            accepted=[c for s in self.strata.values() for c in s.accepted], strata=stats,
            shortfall=shortfall, draws=self.draws, decisions=self.decisions, run_ids=self.run_ids,
            evaluated=self.evaluated, llm_cost_usd=self.cost,
        )


async def acampaign(
    config: CampaignConfig,
    registry: NodeRegistry,
    campaigns: CampaignRegistry,
    *,
    store_root: Path,
    services: Mapping[str, Any] | None = None,
    campaign_id: str | None = None,
    clock: Callable[[], float] = time.monotonic,
    on_batch: Callable[[BatchProgress], None] | None = None,
    observer: Observer | None = None,
) -> CampaignResult:
    """Run a campaign to a stop condition and return its `CampaignResult` (see design/core/campaigns.md, Campaigns).

    Validates every registered name first (`ParamsError` names the bad one), snapshots the
    population once, then loops batches: allocate, draw, run the cumulative stages with their
    gates, accept, review (reject-only). Every draw, decision and run is written to
    `<store_root>/index.duckdb`, the result is saved as a blob and its hash recorded.

    Args:
        config: the campaign file; its `sources` build the source store once, shared by the
            snapshot and every run, and closed at the end (a `sources` entry in `services` wins).
        registry: node registry holding the lenses, reviewer and data nodes.
        campaigns: registered populations and policies.
        campaign_id: defaults to a hash of the config and snapshot; reusing an id restarts that
            campaign's records, and the memo cache lets it resume.
        clock: monotonic seconds, for `budget.max_wall_s` (tests pass a fake).
        on_batch: called after each batch.
        observer: told of the campaign after each matching index write (`campaign_started`, `draws_recorded`,
            `run_linked`, `decisions_recorded`, `campaign_finished` on every exit path) and passed to every
            `arun`; its exceptions are logged, never raised. See design/core/campaigns.md, Campaigns (observer).

    A `RunAborted` marks the campaign "aborted" and propagates; any other error marks it "failed".
    """
    started = clock()
    watch = guarded(observer)
    setup = _validate(config, registry, campaigns)
    store_root = Path(store_root)
    store_root.mkdir(parents=True, exist_ok=True)
    blobs = FileBlobStore(store_root / "blobs")
    wired = dict(services or {})
    source_store = None
    if config.sources is not None and "sources" not in wired:
        source_store = build_source_store(config.sources, store_root, blobs)
        wired["sources"] = source_store
    try:
        snapshot = _usable(await setup.population.snapshot(wired), config.campaign.strata_attrs)
        snapshot_hash = blobs.put(snapshot)
        loop = _Loop(config, registry, setup, store_root=store_root, services=wired, blobs=blobs,
                     clock=clock, started=started, on_batch=on_batch, observer=watch)
        dump = config.model_dump(mode="json")
        loop.campaign_id = campaign_id or f"campaign-{content_hash([dump, snapshot_hash])[:12]}"
        loop.prepare(snapshot)
        with _open_index(store_root) as index:
            index.start_campaign(loop.campaign_id, dump, snapshot_hash)
            record = index.campaign_record(loop.campaign_id)
        watch.campaign_started(record)
        try:
            stop = await loop.run()
            result = loop.result(snapshot_hash, stop)
            result_hash = blobs.put(result)
        except RunAborted:
            _finish(store_root, watch, loop.campaign_id, "aborted", None)
            raise
        except BaseException:
            _finish(store_root, watch, loop.campaign_id, "failed", None)
            raise
        _finish(store_root, watch, loop.campaign_id, "ok", result_hash)
        return result
    finally:
        if source_store is not None:
            source_store.close()


def _finish(store_root: Path, watch: Observer, campaign_id: str, status: str, result_hash: str | None) -> None:
    """Stamp the campaign's final status in the index, then tell the observer what was stored."""
    with _open_index(store_root) as index:
        index.finish_campaign(campaign_id, status, result_hash)
        record = index.campaign_record(campaign_id)
    watch.campaign_finished(record)

