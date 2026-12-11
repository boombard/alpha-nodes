"""The optional risk gate (TASK-171): a `metric_gate` node stage on `risk_profile.volatility_pct`, off in shipped configs."""

import pytest
from alpha_nodes.campaigns import build_campaign_registry
from alpha_nodes.peers import RiskProfileResult
from alpha_nodes.registry import build_registry
from lensgraph.campaign import CampaignConfig, MetricGate, loop
from lensgraph.campaign.models import CampaignSpec, Stage
from lensgraph.types import CandidateRef

from .m7_replay import RUN_YAML

RISK_STAGE = {
    "nodes": ["risk_profile"],
    "gate": {
        "name": "metric_gate",
        "params": {"node": "risk_profile", "field": "volatility_pct", "reject_at_or_above": 0.9},
    },
}


def profile(volatility_pct: float | None) -> RiskProfileResult:
    return RiskProfileResult(
        volatility_pct=volatility_pct, drawdown_pct=None, level=None, peer_count=40, peer_set="GB", fallback=False
    )


def test_risk_gate_stage_validates() -> None:
    config = CampaignConfig.from_yaml(RUN_YAML)
    raw = config.model_dump(mode="json")
    raw["campaign"]["stages"].insert(1, RISK_STAGE)
    with_gate = CampaignConfig.model_validate(raw)
    loop._validate(with_gate, build_registry(), build_campaign_registry())  # raises ParamsError when bad


def test_shipped_config_has_no_risk_gate() -> None:
    spec: CampaignSpec = CampaignConfig.from_yaml(RUN_YAML).campaign
    assert all("risk_profile" not in s.nodes for s in spec.stages)


@pytest.mark.parametrize(("value", "outcome"), [(0.95, "reject"), (0.9, "reject"), (0.5, "pass"), (None, "pass")])
def test_risk_gate_rejects_high_volatility_and_passes_none(value: float | None, outcome: str) -> None:
    stage = Stage.model_validate(RISK_STAGE)
    assert stage.gate is not None
    gate = build_campaign_registry().policy(stage.gate)
    assert isinstance(gate, MetricGate)
    assert gate.decide_nodes({"risk_profile": profile(value)}, CandidateRef(id="c")).outcome == outcome
