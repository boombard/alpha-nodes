"""Campaign policies: deterministic pass/reject decisions.

`DossierPolicy` reads a (possibly partial) dossier and serves lens-stage gates and acceptance;
`NodePolicy` reads node outputs and gates a node stage (`MetricGate`). See documentation/design/core/campaigns.md, Campaigns.
"""

from collections.abc import Mapping
from types import UnionType
from typing import Any, ClassVar, Protocol, Self, Union, get_args, get_origin, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..graph import ParamsError
from ..node import Node
from ..types import CandidateRef
from ..verdict import Dossier
from .models import Outcome


@runtime_checkable
class DrawScores(Protocol):
    """What a ranked draw needs from its shared node's output: a score per candidate id.

    See documentation/design/core/campaigns.md, Loop (the draw step). None means "no score" (drawn last).
    """

    def score(self, candidate_id: str) -> float | None: ...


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

    Abstentions split by kind: `reject_abstained` rejects a missing-data abstention only; a
    not-applicable one passes unless `reject_not_applicable` is set (design/core/campaigns.md).

    A missing verdict raises `ValueError`: that is a config bug (the lens is not in the stage
    set), not a candidate outcome.

    Args:
        lens: lens whose verdict is read.
        reject_at_or_below: an ok stance at or below this rejects.
        reject_failed: a failed verdict rejects.
        reject_abstained: a missing-data abstention rejects.
        reject_not_applicable: a not-applicable abstention rejects (default: it passes).
    """

    name: ClassVar[str] = "lens_gate"
    lens: str
    reject_at_or_below: int = -1
    reject_failed: bool = True
    reject_abstained: bool = False  # missing-data abstentions only
    reject_not_applicable: bool = False  # opt in to rejecting a lens that does not apply

    def decide(self, dossier: Dossier) -> Decision:
        """Apply the lens's status and stance to the flags."""
        verdict = next((v for v in dossier.verdicts if v.lens == self.lens), None)
        if verdict is None:
            raise ValueError(f"lens_gate: no verdict for lens {self.lens!r} in the dossier")
        reason: str | None = None
        if verdict.status == "failed" and self.reject_failed:
            reason = f"{self.lens} failed"
        elif verdict.status == "abstained" and verdict.abstain_kind == "not_applicable":
            if self.reject_not_applicable:
                reason = f"{self.lens} not applicable"
        elif verdict.status == "abstained" and self.reject_abstained:
            reason = f"{self.lens} abstained (missing data)"
        elif verdict.status == "ok" and verdict.stance is not None and verdict.stance <= self.reject_at_or_below:
            reason = f"{self.lens} stance {verdict.stance} <= {self.reject_at_or_below}"
        if reason is None:
            return Decision(outcome="pass", rule=self.name, reason=f"{self.lens} not rejected")
        return Decision(outcome="reject", rule=self.name, reason=reason)


class NodePolicy(BaseModel):
    """A registered, parameterised rule over node outputs: the gate of a node stage.

    Unlike a `DossierPolicy` it needs no lens verdicts, so the stage runs only calc nodes and
    rejects before any AI lens is paid for; see documentation/design/core/campaigns.md, Campaigns.
    """

    model_config = ConfigDict(extra="forbid")
    name: ClassVar[str]

    def check(self, nodes: Mapping[str, type[Node]]) -> None:
        """Setup validation against the stage's node classes (by name); raise `ParamsError`."""
        raise NotImplementedError

    def decide_nodes(self, values: Mapping[str, Any], candidate: CandidateRef) -> Decision:
        """Pass or reject one candidate given its output of each stage node (by node name).

        `candidate` is passed so a policy can vary by the candidate's attrs (e.g. its stratum).
        """
        raise NotImplementedError


class MetricThresholds(BaseModel):
    """Thresholds of one `MetricGate` override; both None exempts (the value passes).

    See documentation/design/core/campaigns.md, Campaigns (metric_gate).
    """

    model_config = ConfigDict(extra="forbid")
    reject_below: float | None = None
    reject_at_or_above: float | None = None


class MetricGate(NodePolicy):
    """Reject on a numeric field of one node's output; a missing (None) value passes.

    A missing value is not evidence of low quality, so it is left to the later AI lenses.

    Args:
        node: stage node whose output is read; its output contract must be a pydantic model.
        field: numeric field of that output.
        reject_below: a value strictly below this rejects.
        reject_at_or_above: a value at or above this rejects.
        by_attr: candidate attr (e.g. `sector`) whose value selects an override; None disables overrides.
        overrides: attr value (compared as `str`) to thresholds. An override replaces both default
            thresholds for the matching candidates; one with both thresholds None exempts them.
            A candidate without the attr, or with an unlisted value, uses the defaults.
    """

    name: ClassVar[str] = "metric_gate"
    node: str
    field: str
    reject_below: float | None = None
    reject_at_or_above: float | None = None
    by_attr: str | None = None
    overrides: dict[str, MetricThresholds] = {}

    @model_validator(mode="after")
    def _has_threshold(self) -> Self:
        if self.reject_below is None and self.reject_at_or_above is None:
            raise ValueError("metric_gate needs reject_below or reject_at_or_above")
        return self

    def check(self, nodes: Mapping[str, type[Node]]) -> None:
        """`node` must be a stage node and `field` a numeric (int or float, optionally None) field of its pydantic output; `overrides` need `by_attr`."""
        if self.overrides and self.by_attr is None:
            raise ParamsError("metric_gate: overrides need by_attr (the candidate attr that selects one)")
        cls = nodes.get(self.node)
        if cls is None:
            raise ParamsError(f"metric_gate: node {self.node!r} is not in the stage; stage nodes: {sorted(nodes)}")
        fields = getattr(cls.output, "model_fields", None)
        if fields is None or self.field not in fields:
            raise ParamsError(f"metric_gate: node {self.node!r} has no output field {self.field!r}")
        annotation = fields[self.field].annotation
        members = get_args(annotation) if get_origin(annotation) in (Union, UnionType) else (annotation,)
        if not any(m in (int, float) for m in members) or any(m not in (int, float, type(None)) for m in members):
            raise ParamsError(f"metric_gate: field {self.node}.{self.field} is not numeric ({annotation})")

    def _thresholds(self, candidate: CandidateRef) -> tuple[MetricThresholds, str]:
        """Thresholds for `candidate` and the reason suffix naming the override (empty for the defaults)."""
        if self.by_attr is not None:
            raw = candidate.attrs.get(self.by_attr)
            key = None if raw is None else str(raw)
            if key in self.overrides:
                return self.overrides[key], f" ({self.by_attr}={key})"
        return MetricThresholds(reject_below=self.reject_below, reject_at_or_above=self.reject_at_or_above), ""

    def decide_nodes(self, values: Mapping[str, Any], candidate: CandidateRef) -> Decision:
        """Compare the field with the candidate's thresholds (default or override); None passes."""
        value = getattr(values[self.node], self.field)
        label = f"{self.node}.{self.field}"
        limits, suffix = self._thresholds(candidate)
        if value is None:
            return Decision(outcome="pass", rule=self.name, reason=f"{label} missing; passes")
        if limits.reject_below is None and limits.reject_at_or_above is None:
            return Decision(outcome="pass", rule=self.name, reason=f"{label} exempt{suffix}")
        if limits.reject_below is not None and value < limits.reject_below:
            return Decision(outcome="reject", rule=self.name,
                            reason=f"{label} {value:.4g} < {limits.reject_below}{suffix}")
        if limits.reject_at_or_above is not None and value >= limits.reject_at_or_above:
            return Decision(outcome="reject", rule=self.name,
                            reason=f"{label} {value:.4g} >= {limits.reject_at_or_above}{suffix}")
        return Decision(outcome="pass", rule=self.name, reason=f"{label} not rejected{suffix}")
