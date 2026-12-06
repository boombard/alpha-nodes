"""Which run holds a company's outputs, and whether a section's data is there.

The two rules every finance view shares (`CampaignTable` cells, every `CompanyView` section); see
documentation/design/frontend.md, Views (`CompanyView`: which run, section status derivation).
Pure functions over the records a `RunReader` / `CampaignReader` returns.
"""

from collections.abc import Sequence

from lensgraph.campaign.models import CampaignSpec, CandidateDecision
from lensgraph.graph import resolve_classes
from lensgraph.plan import NodeResult
from lensgraph.registry import NodeRegistry
from lensgraph.store.base import RunReader

from .models import SectionStatus


def company_run(decisions: Sequence[CandidateDecision], candidate: str) -> str | None:
    """The run holding `candidate`'s outputs (F13): the `run_id` of its last decision, else None.

    The last decision is the company's deepest stage. Lens stages are cumulative, so that run holds
    every lens-stage node the company went through, but a node stage's run is partial (only its own
    nodes): read node outputs through `merged_results`, not from this run alone. `decisions` are in
    recorded order, as `campaign_decisions` returns them; a drawn but undecided company has no run.
    """
    return next((d.run_id for d in reversed(decisions) if d.candidate == candidate), None)


def _needs(target: str, node: str, registry: NodeRegistry) -> bool:
    """True if `target` is `node` or depends on it, directly or transitively."""
    return node in resolve_classes([target], registry)


def stage_needing(
    node: str, spec: CampaignSpec, registry: NodeRegistry
) -> tuple[str, list[str]] | None:
    """The first stage that runs `node`, and the stage nodes or lenses that need it.

    A node stage runs the nodes it lists, so it needs `node` if one of them is `node` or depends
    on it (those stage nodes are returned). A lens stage runs `spec.stage_lenses(k)`, and needs
    `node` through the lenses depending on it (returned). The first stage `k` with any wins, so
    fundamentals are attributed to a node stage that computes from them, not to the AI stage after
    it. None if no stage needs `node`.

    Returns:
        ("stage[k]", names), or None.
    """
    for k, stage in enumerate(spec.stages):
        candidates = stage.nodes or spec.stage_lenses(k)
        names = [n for n in candidates if _needs(n, node, registry)]
        if names:
            return f"stage[{k}]", names
    return None


def scoped_results(results: Sequence[NodeResult], candidate: str) -> dict[str, NodeResult]:
    """Node name -> result among `results` that count for `candidate`: its own, else the shared ones.

    A result of the candidate beats a shared (candidate None) result of the same node.
    """
    found: dict[str, NodeResult] = {}
    for r in results:
        if r.key.candidate == candidate or (r.key.candidate is None and r.key.name not in found):
            found[r.key.name] = r
    return found


def merged_results(
    decisions: Sequence[CandidateDecision], candidate: str, runs: RunReader
) -> dict[str, NodeResult]:
    """Node name -> the result that holds `candidate`'s output of that node, across its decision runs.

    A node stage's run holds only its own nodes, so a company's outputs are spread over the runs of
    its decisions. They are read oldest to deepest (decision order) and the deepest run that has a
    node wins; results are scoped as in `scoped_results`. Shared by the campaign table and
    `CompanyView`; feed `.values()` to `section_status`.
    """
    run_ids = list(dict.fromkeys(d.run_id for d in decisions if d.candidate == candidate))
    merged: dict[str, NodeResult] = {}
    for run_id in run_ids:
        merged |= scoped_results(runs.node_results(run_id), candidate)
    return merged


def section_status(
    nodes: Sequence[str],
    results: Sequence[NodeResult],
    candidate: str,
    spec: CampaignSpec,
    registry: NodeRegistry,
) -> SectionStatus:
    """The status of a section sourced from `nodes`, read from one run's `results`.

    Only `candidate`'s results and shared ones (candidate None) count. Each node is `ok` (status
    `ok` or `recovered`), `failed` (`failed` or `skipped`; `error` is the result's error, else its
    status) or absent from the run, which is `not_fetched` with the `stage_needing` stage and
    names (`stage` None and no `lenses` when no stage would run it). The first failed node wins,
    else the first not_fetched one, else the section is ok. `unavailable` is not derived here: it
    needs store state, which the caller knows.
    """
    by_node = scoped_results(results, candidate)
    missing: list[str] = []
    for node in nodes:
        found = by_node.get(node)
        if found is None:
            missing.append(node)
        elif found.status in ("failed", "skipped"):
            return SectionStatus(state="failed", error=found.error or found.status)
    if missing:
        needing = stage_needing(missing[0], spec, registry)
        stage, names = needing if needing is not None else (None, [])
        return SectionStatus(state="not_fetched", stage=stage, lenses=names)
    return SectionStatus(state="ok")
