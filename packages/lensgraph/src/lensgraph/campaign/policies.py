"""Dossier policies: deterministic pass/reject decisions over a (possibly partial) dossier.

Used for stage gates and for acceptance; see documentation/design/core.md, Campaigns.
"""

from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from ..verdict import Dossier
from .models import Outcome


class Decision(BaseModel):
    """A policy's verdict on one dossier, with the rule and a human-readable reason."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    outcome: Outcome
    rule: str
    reason: str


class DossierPolicy(BaseModel):
    """A registered, parameterised rule over a dossier; params are the subclass's fields."""

    model_config = ConfigDict(extra="forbid")
    name: ClassVar[str]

    def decide(self, dossier: Dossier) -> Decision:
        """Pass or reject `dossier`."""
        raise NotImplementedError


class EvidenceFloor(DossierPolicy):
    """Pass iff the panel's direction and evidence share both clear their floors and no flag rejects.

    Args:
        min_direction: floor on `Dossier.direction`; a None direction (no ok verdict) rejects.
        min_evidence_share: floor on `Dossier.evidence_share`.
        reject_on_veto: reject on any `veto` flag.
        reject_on_codes: further flag codes that reject.
    """

    name: ClassVar[str] = "evidence_floor"
    min_direction: float
    min_evidence_share: float = Field(ge=0, le=1)
    reject_on_veto: bool = True
    reject_on_codes: list[str] = []

    def decide(self, dossier: Dossier) -> Decision:
        """Reject with the first failed condition, naming its numbers."""
        reason = self._failure(dossier)
        if reason is None:
            return Decision(outcome="pass", rule=self.name, reason="direction and evidence share clear their floors")
        return Decision(outcome="reject", rule=self.name, reason=reason)

    def _failure(self, d: Dossier) -> str | None:
        """The first failed condition as text, or None if all hold."""
        for flag in d.flags:
            if (self.reject_on_veto and flag.severity == "veto") or flag.code in self.reject_on_codes:
                return f"flag {flag.code}"
        if d.direction is None:
            return "no ok verdict"
        if d.direction < self.min_direction:
            return f"direction {d.direction:.2f} < {self.min_direction}"
        if d.evidence_share < self.min_evidence_share:
            return f"evidence_share {d.evidence_share:.2f} < {self.min_evidence_share}"
        return None


class LensGate(DossierPolicy):
    """Reject on one lens's verdict: a low stance, a failure or an abstention.

    A missing verdict raises `ValueError`: that is a config bug (the lens is not in the stage
    set), not a candidate outcome.

    Args:
        lens: lens whose verdict is read.
        reject_at_or_below: an ok stance at or below this rejects.
    """

    name: ClassVar[str] = "lens_gate"
    lens: str
    reject_at_or_below: int = -1
    reject_failed: bool = True
    reject_abstained: bool = False

    def decide(self, dossier: Dossier) -> Decision:
        """Apply the lens's status and stance to the flags."""
        verdict = next((v for v in dossier.verdicts if v.lens == self.lens), None)
        if verdict is None:
            raise ValueError(f"lens_gate: no verdict for lens {self.lens!r} in the dossier")
        reason: str | None = None
        if verdict.status == "failed" and self.reject_failed:
            reason = f"{self.lens} failed"
        elif verdict.status == "abstained" and self.reject_abstained:
            reason = f"{self.lens} abstained"
        elif verdict.status == "ok" and verdict.stance is not None and verdict.stance <= self.reject_at_or_below:
            reason = f"{self.lens} stance {verdict.stance} <= {self.reject_at_or_below}"
        if reason is None:
            return Decision(outcome="pass", rule=self.name, reason=f"{self.lens} not rejected")
        return Decision(outcome="reject", rule=self.name, reason=reason)
