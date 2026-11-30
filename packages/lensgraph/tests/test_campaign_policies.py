"""Built-in dossier policies: EvidenceFloor and LensGate."""

from typing import Any

import pytest
from lensgraph.campaign import EvidenceFloor, LensGate
from lensgraph.types import CandidateRef
from lensgraph.verdict import Dossier, Flag, LensVerdict, Provenance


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
