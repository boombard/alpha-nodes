"""Built-in dossier policies: EvidenceFloor and LensGate."""

from typing import Any

import pytest
from lensgraph.campaign import (
    EvidenceFloor,
    LensGate,
    MetricGate,
    MetricThresholds,
    default_campaign_registry,
)
from lensgraph.graph import ParamsError
from lensgraph.node import CalcNode
from lensgraph.types import CandidateRef
from lensgraph.verdict import Dossier, Flag, LensVerdict, Provenance
from pydantic import BaseModel


def _verdict(lens: str, status: str = "ok", stance: int = 1) -> LensVerdict:
    ok = status == "ok"
    return LensVerdict(
        lens=lens, status=status,  # type: ignore[arg-type]
        stance=stance if ok else None, conviction="high" if ok else None,  # type: ignore[arg-type]
        stance_mean=float(stance) if ok else None, coverage=1.0 if ok else 0.0,
        provenance=Provenance(lens_version="v"),
    )


def _dossier(direction: float | None = 1.0, share: float = 1.0, verdicts: list[LensVerdict] | None = None, flags: list[Flag] | None = None) -> Dossier:
    return Dossier(
        candidate=CandidateRef(id="c"), verdicts=verdicts or [], overall_stance=None, confidence=share,
        weights={}, agreement=None, direction=direction, evidence_share=share, coverage={}, flags=flags or [],
    )


@pytest.mark.parametrize(
    ("direction", "share", "outcome", "reason"),
    [
        (0.3, 0.9, "reject", "direction 0.30 < 0.5"),
        (0.8, 0.2, "reject", "evidence_share 0.20 < 0.4"),
        (0.8, 0.9, "pass", ""),
        (None, 0.9, "reject", "no ok verdict"),
    ],
)
def test_evidence_floor_checks_both_numbers(direction: float | None, share: float, outcome: str, reason: str) -> None:
    d = EvidenceFloor(min_direction=0.5, min_evidence_share=0.4).decide(_dossier(direction, share))
    assert d.outcome == outcome
    assert d.rule == "evidence_floor"
    assert reason in d.reason


def test_evidence_floor_veto_and_codes() -> None:
    veto = Flag(severity="veto", code="toxic", text="t")
    warn = Flag(severity="warn", code="odd", text="t")
    policy = EvidenceFloor(min_direction=0, min_evidence_share=0)
    assert "toxic" in policy.decide(_dossier(flags=[veto])).reason
    assert policy.decide(_dossier(flags=[veto])).outcome == "reject"
    assert EvidenceFloor(min_direction=0, min_evidence_share=0, reject_on_veto=False).decide(_dossier(flags=[veto])).outcome == "pass"
    assert policy.decide(_dossier(flags=[warn])).outcome == "pass"
    coded = EvidenceFloor(min_direction=0, min_evidence_share=0, reject_on_codes=["odd"])
    assert coded.decide(_dossier(flags=[warn])).outcome == "reject"


@pytest.mark.parametrize(
    ("status", "stance", "kwargs", "outcome"),
    [
        ("ok", -1, {}, "reject"),
        ("ok", 0, {}, "pass"),
        ("ok", 0, {"reject_at_or_below": 0}, "reject"),
        ("failed", 1, {}, "reject"),
        ("failed", 1, {"reject_failed": False}, "pass"),
        ("abstained", 1, {}, "pass"),
        ("abstained", 1, {"reject_abstained": True}, "reject"),
    ],
)
def test_lens_gate_stance_failed_abstained(status: str, stance: int, kwargs: dict[str, Any], outcome: str) -> None:
    d = LensGate(lens="a", **kwargs).decide(_dossier(verdicts=[_verdict("a", status, stance)]))
    assert d.outcome == outcome
    assert d.rule == "lens_gate"


def test_lens_gate_missing_lens_raises() -> None:
    with pytest.raises(ValueError, match="a"):
        LensGate(lens="a").decide(_dossier(verdicts=[_verdict("b")]))


class _Stats(BaseModel):
    """Toy node output for the metric gate tests."""

    mean: float | None
    label: str = "x"
    maybe_label: str | None = None


class _StatsNode(CalcNode):
    name = "stats"  # type: ignore[assignment]
    output = _Stats  # type: ignore[assignment]


@pytest.mark.parametrize(
    ("value", "kwargs", "outcome"),
    [
        (0.04, {"reject_below": 0.05}, "reject"),
        (0.05, {"reject_below": 0.05}, "pass"),
        (0.06, {"reject_below": 0.05}, "pass"),
        (3.0, {"reject_at_or_above": 3}, "reject"),
        (2.9, {"reject_at_or_above": 3}, "pass"),
        (None, {"reject_below": 0.05}, "pass"),
        (None, {"reject_at_or_above": 3}, "pass"),
    ],
)
def test_metric_gate_thresholds_and_missing_value(value: float | None, kwargs: dict[str, Any], outcome: str) -> None:
    d = MetricGate(node="stats", field="mean", **kwargs).decide_nodes({"stats": _Stats(mean=value)}, CandidateRef(id="c"))
    assert d.outcome == outcome
    assert d.rule == "metric_gate"
    assert "stats.mean" in d.reason


def test_metric_gate_needs_a_threshold() -> None:
    with pytest.raises(ValueError, match="reject_below or reject_at_or_above"):
        MetricGate(node="stats", field="mean")


@pytest.mark.parametrize(("node", "field"), [("nope", "mean"), ("stats", "nope")])
def test_metric_gate_unknown_node_or_field_is_a_setup_error(node: str, field: str) -> None:
    with pytest.raises(ParamsError, match="nope"):
        MetricGate(node=node, field=field, reject_below=1).check({"stats": _StatsNode})


@pytest.mark.parametrize("field", ["label", "maybe_label"])
def test_metric_gate_non_numeric_field_is_a_setup_error(field: str) -> None:
    with pytest.raises(ParamsError, match="not numeric"):
        MetricGate(node="stats", field=field, reject_below=1).check({"stats": _StatsNode})


def test_metric_gate_check_accepts_a_real_field() -> None:
    MetricGate(node="stats", field="mean", reject_below=1).check({"stats": _StatsNode})


def _sector_gate(**overrides: MetricThresholds) -> MetricGate:
    """Gate rejecting a mean below 0.05, with per-`sector` overrides."""
    return MetricGate(node="stats", field="mean", reject_below=0.05, by_attr="sector", overrides=overrides)


def _decide(gate: MetricGate, value: float | None, **attrs: Any) -> Any:
    return gate.decide_nodes({"stats": _Stats(mean=value)}, CandidateRef(id="c", attrs=attrs))


def test_metric_gate_override_applies_to_the_matching_value_only() -> None:
    gate = _sector_gate(**{"Real Estate": MetricThresholds(reject_below=0.02)})
    assert _decide(gate, 0.03, sector="Real Estate").outcome == "pass"
    reject = _decide(gate, 0.012, sector="Real Estate")
    assert reject.outcome == "reject"
    assert reject.reason == "stats.mean 0.012 < 0.02 (sector=Real Estate)"
    assert _decide(gate, 0.03, sector="Tech").outcome == "reject"  # unlisted value: defaults


def test_metric_gate_override_replaces_both_default_thresholds() -> None:
    gate = MetricGate(node="stats", field="mean", reject_at_or_above=3, by_attr="kind",
                      overrides={"a": MetricThresholds(reject_below=1)})
    assert _decide(gate, 5.0, kind="a").outcome == "pass"  # the default upper bound no longer applies
    assert _decide(gate, 5.0, kind="b").outcome == "reject"


def test_metric_gate_exemption_passes_and_says_so() -> None:
    gate = _sector_gate(**{"Real Estate": MetricThresholds()})
    d = _decide(gate, -1.0, sector="Real Estate")
    assert d.outcome == "pass"
    assert d.reason == "stats.mean exempt (sector=Real Estate)"


def test_metric_gate_missing_attr_or_unlisted_value_uses_defaults() -> None:
    gate = _sector_gate(**{"Real Estate": MetricThresholds()})
    assert _decide(gate, 0.01).outcome == "reject"
    assert _decide(gate, 0.01, sector=None).outcome == "reject"
    assert _decide(gate, 0.01, sector="Utilities").reason == "stats.mean 0.01 < 0.05"


def test_metric_gate_attr_values_compare_as_str() -> None:
    gate = MetricGate(node="stats", field="mean", reject_below=1, by_attr="tier", overrides={"2": MetricThresholds()})
    assert _decide(gate, 0.0, tier=2).outcome == "pass"


def test_metric_gate_none_value_passes_under_an_override() -> None:
    gate = _sector_gate(**{"Real Estate": MetricThresholds(reject_below=0.02)})
    assert _decide(gate, None, sector="Real Estate").outcome == "pass"


def test_metric_gate_overrides_without_by_attr_is_rejected() -> None:
    gate = MetricGate(node="stats", field="mean", reject_below=1, overrides={"a": MetricThresholds()})
    with pytest.raises(ParamsError, match="by_attr"):
        gate.check({"stats": _StatsNode})


def test_metric_gate_stage_config_keeps_the_raw_params() -> None:
    """The campaign id hashes the config dump, which holds the raw gate params: no new field leaks into it."""
    from campaign_helpers import METRIC_STAGE
    from lensgraph.campaign.models import Stage

    stage = Stage.model_validate(METRIC_STAGE)
    assert stage.gate is not None
    assert stage.gate.params == {"node": "index_stats", "field": "index", "reject_below": 2}
    assert default_campaign_registry().policy(stage.gate) == MetricGate(node="index_stats", field="index", reject_below=2)


def _abstained(kind: str) -> LensVerdict:
    return LensVerdict(
        lens="a", status="abstained", abstain_kind=kind, coverage=0.0,  # type: ignore[arg-type]
        provenance=Provenance(lens_version="v"),
    )


def test_lens_gate_passes_not_applicable_by_default() -> None:
    gate = LensGate(lens="a", reject_abstained=True)
    assert gate.decide(_dossier(verdicts=[_abstained("not_applicable")])).outcome == "pass"


def test_lens_gate_rejects_missing_data_when_reject_abstained() -> None:
    d = LensGate(lens="a", reject_abstained=True).decide(_dossier(verdicts=[_abstained("missing_data")]))
    assert (d.outcome, d.reason) == ("reject", "a abstained (missing data)")
    assert LensGate(lens="a").decide(_dossier(verdicts=[_abstained("missing_data")])).outcome == "pass"


def test_lens_gate_reject_not_applicable_opt_in() -> None:
    d = LensGate(lens="a", reject_not_applicable=True).decide(_dossier(verdicts=[_abstained("not_applicable")]))
    assert (d.outcome, d.reason) == ("reject", "a not applicable")
