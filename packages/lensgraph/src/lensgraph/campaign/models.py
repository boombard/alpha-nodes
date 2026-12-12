"""Campaign contracts: spec, population snapshot and result records.

See documentation/design/core/campaigns.md, Campaigns. These are pure data; allocation maths and the loop
live elsewhere (M7.2, M7.5).
"""

from datetime import datetime
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, NonNegativeInt, model_validator

from ..hashing import content_hash
from ..types import CandidateRef


class _Model(BaseModel):
    """Base for campaign models: immutable and strict about unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class RegisteredRef(_Model):
    """A by-name reference to a registered class plus its params (a population or a policy)."""

    name: str
    params: dict[str, Any] = {}


class Stage(_Model):
    """One cumulative lens set, or one node stage, and the optional gate that reads its result.

    A lens stage runs the lenses of stages 0..k and its gate (a `DossierPolicy`) reads the partial
    dossier. A node stage lists `nodes` instead of lenses: it runs just those nodes (no lens, no
    LLM call of its own) and its gate must be a `NodePolicy` reading their outputs.

    Args:
        lenses: lenses newly added at this stage; stage k runs the lenses of stages 0..k.
        nodes: for a node stage, the nodes to run and gate on; excludes `lenses`.
        gate: policy deciding early rejection; None means the stage never rejects (required for a node stage).
    """

    lenses: list[str] = []
    nodes: list[str] = []
    gate: RegisteredRef | None = None

    @model_validator(mode="after")
    def _lenses_xor_nodes(self) -> Self:
        if bool(self.lenses) == bool(self.nodes):
            raise ValueError("a stage needs lenses or nodes, not both and not neither")
        if self.nodes and self.gate is None:
            raise ValueError("a node stage needs a gate")
        return self


class QuotaLevel(_Model):
    """One level of a nested quota: how a parent's share splits over this strata attr's values.

    See documentation/design/core/campaigns.md, Cross strata.

    Args:
        attr: the strata attr this level splits on (must match `CampaignSpec.strata`, in order).
        mode: `equal` over the values present, `proportional` to member count, or `explicit`
            (level 1 only) with `per_value` counts.
        per_value: value -> count; required for `explicit` (summing to `total_min`), forbidden otherwise.
    """

    attr: str
    mode: Literal["equal", "proportional", "explicit"]
    per_value: dict[str, NonNegativeInt] = {}


class Quotas(_Model):
    """How many accepted candidates the campaign wants, in total and per stratum.

    Args:
        total_min: target number of accepted candidates.
        mode: how the total splits over strata; `nested` splits level by level (see `levels`).
        per_stratum_min: stratum -> target; required for `explicit`, forbidden otherwise.
        per_stratum_max: optional cap on accepted candidates per stratum (per cell for cross strata).
        levels: for `nested`, one `QuotaLevel` per strata attr, in order; forbidden otherwise.
    """

    total_min: int = Field(ge=1)
    mode: Literal["equal", "proportional", "explicit", "nested"] = "equal"
    per_stratum_min: dict[str, NonNegativeInt] = {}
    per_stratum_max: int | None = Field(default=None, ge=1)
    levels: list[QuotaLevel] = []

    @model_validator(mode="after")
    def _check_mode(self) -> Self:
        if self.mode == "explicit" and not self.per_stratum_min:
            raise ValueError("mode 'explicit' requires per_stratum_min")
        if self.mode != "explicit" and self.per_stratum_min:
            raise ValueError("per_stratum_min is only allowed with mode 'explicit'")
        cap = self.per_stratum_max
        if cap is not None and any(v > cap for v in self.per_stratum_min.values()):
            raise ValueError(f"per_stratum_min exceeds per_stratum_max ({cap})")
        self._check_levels()
        return self

    def _check_levels(self) -> None:
        if (self.mode == "nested") != bool(self.levels):
            raise ValueError("levels are required for mode 'nested' and only allowed there")
        for i, level in enumerate(self.levels):
            if level.mode == "explicit" and i > 0:
                raise ValueError(f"explicit is only allowed on level 1, not level {i + 1} ({level.attr!r})")
            if (level.mode == "explicit") != bool(level.per_value):
                raise ValueError(f"per_value is required for, and only allowed with, mode 'explicit' (level {i + 1})")
        if self.levels and self.levels[0].mode == "explicit" and sum(self.levels[0].per_value.values()) != self.total_min:
            raise ValueError(f"level 1 per_value must sum to total_min ({self.total_min})")


class Budget(_Model):
    """Hard limits on a campaign; the first one reached stops it."""

    max_evaluated: int = Field(ge=1)
    max_llm_cost_usd: float | None = Field(default=None, gt=0)
    max_wall_s: float | None = Field(default=None, gt=0)


class BetaPrior(_Model):
    """Beta prior over a stratum's pass rate; updated by observed pass/fail."""

    alpha: float = Field(default=1.0, gt=0)
    beta: float = Field(default=1.0, gt=0)


class ReviewRule(_Model):
    """How post-panel review flags act: data only here, applied by the loop (M7.5).

    Args:
        reviewer: registered `DossierReviewer` class name.
        reject_on_flags: review flag codes that turn an acceptance into a reject.
        evidence: names of registered nodes the reviewer reads next to the dossier as context inputs
            (optional inputs, citable as `<node>.<field>`; run-level context such as a signal shared by
            all candidates); see design/core/review.md, Assessment brief and post-panel review.
    """

    reviewer: str
    reject_on_flags: list[str] = Field(min_length=1)
    evidence: list[str] = []


class DrawSpec(_Model):
    """Ranked draw: order each stratum by a shared node's scores instead of a seeded shuffle.

    See documentation/design/core/campaigns.md, Loop (the draw step).

    Args:
        node: registered shared node whose output satisfies `DrawScores`; it runs once before the first batch, linked as a run with batch number 0 (shared with the first batch) and stage "draw".
        descending: draw the highest score first (False: the lowest first).
    """

    node: str
    descending: bool = True


class CampaignSpec(_Model):
    """The whole campaign definition; see documentation/design/core/campaigns.md, Campaigns.

    Args:
        strata: name of the `CandidateRef.attrs` key the population fills with the stratum; or a list
            of keys, where each combination of values is one stratum named by the values joined with
            " / " (cross strata, see design/core/campaigns.md).
        stages: cumulative lens stages, optionally with node stages between; the last (lens) stage's
            dossier goes to `acceptance`.
        acceptance: registered dossier policy deciding acceptance.
        review: optional reject-only post-acceptance review.
        seed: seeds draws, so a campaign is reproducible.
        draw: optional ranked draw; None keeps the seeded shuffle.
    """

    population: RegisteredRef
    strata: str | list[str]
    quotas: Quotas
    stages: list[Stage] = Field(min_length=1)
    acceptance: RegisteredRef
    review: ReviewRule | None = None
    budget: Budget
    batch_size: int = Field(default=20, ge=1)
    seed: int
    prior: BetaPrior = BetaPrior()
    draw: DrawSpec | None = None

    @model_validator(mode="after")
    def _lenses_unique(self) -> Self:
        seen: set[str] = set()
        for stage in self.stages:
            for lens in stage.lenses:
                if lens in seen:
                    raise ValueError(f"lens {lens!r} appears in more than one stage")
                seen.add(lens)
        if not self.stages[-1].lenses:
            raise ValueError("the last stage must be a lens stage: acceptance reads its dossier")
        attrs = self.strata_attrs
        if not attrs or len(set(attrs)) != len(attrs):
            raise ValueError("strata needs at least one attr, each named once")
        if self.quotas.mode == "nested" and [lv.attr for lv in self.quotas.levels] != attrs:
            raise ValueError(f"quota levels must list the strata attrs {attrs} in order")
        return self

    @property
    def strata_attrs(self) -> list[str]:
        """`strata` as a list of attr names (one element when it is a plain string)."""
        return [self.strata] if isinstance(self.strata, str) else list(self.strata)

    def stage_lenses(self, k: int) -> list[str]:
        """Cumulative lenses of stages 0..k, in stage order."""
        return [lens for stage in self.stages[: k + 1] for lens in stage.lenses]


class Exclusion(_Model):
    """A population member left out of the snapshot, with the reason (e.g. missing stratum attr)."""

    id: str
    reason: str


class PopulationSnapshot(_Model):
    """The frozen candidate pool a campaign draws from; its hash is recorded in the result.

    `notes` are population-level remarks that are not per-member exclusions (e.g. a part of the
    universe the data source could not cover); they are part of the hash.
    """

    members: list[CandidateRef]
    excluded: list[Exclusion] = []
    notes: list[str] = []

    @model_validator(mode="after")
    def _unique_sorted(self) -> Self:
        ids = [m.id for m in self.members]
        if len(set(ids)) != len(ids):
            raise ValueError("snapshot member ids must be unique")
        if ids != sorted(ids):
            raise ValueError("snapshot members must be sorted by id")
        return self

    def snapshot_hash(self) -> str:
        """Content hash of the snapshot (members, exclusions and notes)."""
        return content_hash(self.model_dump(mode="json"))


Outcome = Literal["pass", "reject"]
"""A gate, acceptance or review decision; there is no "refer" outcome."""

StopReason = Literal[
    "quotas_met", "budget_evaluated", "budget_cost", "budget_wall_time", "exhausted", "cost_unknown"
]
"""Why a campaign stopped."""


class DrawRecord(_Model):
    """One candidate drawn into a batch. `score` is why it came first under a ranked draw; it lives only on `CampaignResult.draws` for now (not in the index or app views)."""

    batch: int
    stratum: str
    candidate: str
    score: float | None = None  # the draw node's score for this candidate; None when unranked or unscored


class CandidateDecision(_Model):
    """One gate/acceptance/review decision about a candidate.

    Args:
        stage: "stage[<k>]", "acceptance" or "review".
        rule: name of the policy (or review flag) that decided.
        run_id: the per-candidate run that produced the dossier decided on.
    """

    candidate: str
    stratum: str
    batch: int
    stage: str
    outcome: Outcome
    rule: str
    reason: str
    run_id: str


class StratumStats(_Model):
    """Per-stratum campaign statistics.

    Args:
        rejected_at: stage label -> count of rejections.
        pass_rate: posterior mean under the campaign's prior.
    """

    stratum: str
    target: int
    available: int
    drawn: int
    rejected_at: dict[str, int] = {}
    accepted: int
    pass_rate: float


class Shortfall(_Model):
    """A stratum that did not reach its target; quotas are never relaxed silently."""

    stratum: str
    target: int
    accepted: int
    reason: Literal["exhausted", "stopped"]


class CampaignResult(_Model):
    """Everything a campaign produced: accepted set, stats, shortfall, and the audit trail."""

    campaign_id: str
    snapshot_hash: str
    stop_reason: StopReason
    accepted: list[CandidateRef]
    strata: list[StratumStats]
    shortfall: list[Shortfall]
    draws: list[DrawRecord]
    decisions: list[CandidateDecision]
    run_ids: list[str]
    evaluated: int
    llm_cost_usd: float


class CampaignRecord(_Model):
    """A campaign's own row in the run index, as read back; see design/core/artifact-store.md, Artifact store and run index.

    Args:
        config: the campaign config as stored (its JSON dump).
        snapshot_hash: blob hash of the population snapshot the campaign drew from.
        started_at: UTC-aware, as `RunInfo`.
        finished_at: None while running.
        status: "running", then "ok", "aborted" or "failed".
        result_hash: blob hash of the `CampaignResult`; None until an "ok" finish.
    """

    campaign_id: str
    config: dict[str, Any]
    snapshot_hash: str
    started_at: datetime
    finished_at: datetime | None
    status: str
    result_hash: str | None


class CampaignRunLink(_Model):
    """One per-candidate-set run a campaign used, with the batch and stage ("stage[k]" or "review") it served."""

    run_id: str
    batch: int
    stage: str
