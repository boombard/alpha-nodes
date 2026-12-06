"""Which run holds a company's outputs (F13) and section status derivation; see frontend.md, Views."""

import pytest
from alpha_nodes.registry import build_registry
from alpha_nodes.web.finance.models import SectionStatus
from alpha_nodes.web.finance.sections import company_run, section_status, stage_needing
from lensgraph.campaign import CampaignConfig
from lensgraph.campaign.models import CampaignSpec, CandidateDecision
from lensgraph.plan import NodeKey, NodeResult, NodeStatus
from lensgraph.registry import NodeRegistry

from ..m7_replay import RUN_YAML


@pytest.fixture(scope="module")
def spec() -> CampaignSpec:
    """The shipped M7 campaign: price lens, `capital_returns` pre-gate, AI quality lens."""
    return CampaignConfig.from_yaml(RUN_YAML).campaign


@pytest.fixture(scope="module")
def registry() -> NodeRegistry:
    return build_registry()


def decision(candidate: str, stage: str, run_id: str, outcome: str = "pass") -> CandidateDecision:
    return CandidateDecision.model_validate({
        "candidate": candidate, "stratum": "s", "batch": 0, "stage": stage,
        "outcome": outcome, "rule": "r", "reason": "why", "run_id": run_id,
    })  # fmt: skip


def result(
    node: str, candidate: str | None, status: NodeStatus = "ok", error: str | None = None
) -> NodeResult:
    return NodeResult(key=NodeKey(name=node, candidate=candidate), status=status, error=error)


def test_company_run_is_last_decision() -> None:
    decisions = [
        decision("A", "stage[0]", "run0"),
        decision("B", "stage[0]", "run0"),
        decision("A", "stage[1]", "run1"),
        decision("A", "stage[2]", "run2", outcome="reject"),
    ]
    assert company_run(decisions, "A") == "run2"
    assert company_run(decisions, "B") == "run0"


def test_company_run_none_when_undecided() -> None:
    assert company_run([decision("A", "stage[0]", "run0")], "B") is None
    assert company_run([], "A") is None


def test_stage_needing_fundamentals_is_pre_gate_stage(spec: CampaignSpec, registry: NodeRegistry) -> None:
    assert stage_needing("annual_fundamentals", spec, registry) == ("stage[1]", ["capital_returns"])
    assert stage_needing("prices", spec, registry) == ("stage[0]", ["price_behaviour"])
    stage, lenses = stage_needing("valuation", spec, registry) or ("", [])
    assert (stage, lenses) == ("stage[2]", ["quality_value"])  # only the AI quality lens reads it


def test_stage_needing_node_itself_and_unneeded(spec: CampaignSpec, registry: NodeRegistry) -> None:
    assert stage_needing("capital_returns", spec, registry) == ("stage[1]", ["capital_returns"])
    assert stage_needing("news", spec, registry) is None  # no stage runs it


def test_stage_needing_lens_stage_only(spec: CampaignSpec, registry: NodeRegistry) -> None:
    lens_only = spec.model_copy(update={"stages": [s for s in spec.stages if s.lenses]})
    assert stage_needing("annual_fundamentals", lens_only, registry) == ("stage[1]", ["quality_value"])
    assert stage_needing("prices", lens_only, registry) == ("stage[0]", ["price_behaviour"])


NOT_FETCHED = SectionStatus(state="not_fetched", stage="stage[1]", lenses=["capital_returns"])


@pytest.mark.parametrize(
    ("nodes", "results", "expected"),
    [
        (["prices"], [result("prices", None)], SectionStatus(state="ok")),
        (["momentum"], [result("momentum", "A", "recovered")], SectionStatus(state="ok")),
        (
            ["momentum"],
            [result("momentum", "A", "failed", "no bars")],
            SectionStatus(state="failed", error="no bars"),
        ),
        (
            ["momentum"],
            [result("momentum", "A", "skipped", "upstream failed")],
            SectionStatus(state="failed", error="upstream failed"),
        ),
        (["annual_fundamentals"], [result("prices", "A")], NOT_FETCHED),
        (["momentum"], [result("momentum", "B")], SectionStatus(
            state="not_fetched", stage="stage[0]", lenses=["price_behaviour"]
        )),  # another candidate's result does not count
        (
            ["news"],
            [],
            SectionStatus(state="not_fetched", stage=None, lenses=[]),
        ),  # no stage would fetch it
        (  # a failed source node wins over an earlier not_fetched one
            ["annual_fundamentals", "momentum"],
            [result("momentum", "A", "failed", "boom")],
            SectionStatus(state="failed", error="boom"),
        ),
        (  # else the first not_fetched in source order, over a later ok one
            ["annual_fundamentals", "momentum", "valuation"],
            [result("momentum", "A")],
            NOT_FETCHED,
        ),
        (["momentum", "volatility"], [result("momentum", "A"), result("volatility", "A")], SectionStatus(state="ok")),
    ],
    ids=[
        "shared_ok", "recovered_ok", "failed", "skipped", "absent", "other_candidate",
        "no_stage", "failed_wins", "first_not_fetched", "all_ok",
    ],
)
def test_section_status_ok_failed_not_fetched(
    nodes: list[str],
    results: list[NodeResult],
    expected: SectionStatus,
    spec: CampaignSpec,
    registry: NodeRegistry,
) -> None:
    assert section_status(nodes, results, "A", spec, registry) == expected
