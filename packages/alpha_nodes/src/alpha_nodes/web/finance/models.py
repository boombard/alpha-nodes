"""Finance view models: the campaign table and the company page; see documentation/design/frontend.md, Views.

Every section carries a `SectionStatus` so the page can say why something is missing (not fetched
yet, failed, unavailable) instead of showing a blank. Values the UI shows come as `raw` plus a
formatted `display`. `CandidateView` and `CitedView` are the generic run view models.
"""

from datetime import date, datetime
from typing import Any, Literal

from lensgraph.charts import LineChart
from lensgraph.verdict import DossierReview
from pydantic import Field

from ..views.models import CandidateView, CitedView, SourceNote, _ViewModel

SectionState = Literal["ok", "not_fetched", "failed", "unavailable"]


class SectionStatus(_ViewModel):
    """Whether a section's data is present, and if not, why.

    Args:
        stage: not_fetched: the stage label that would have fetched it; None if none would.
        lenses: not_fetched: the lenses of that stage that need it.
        error: failed: the node error; unavailable: the reason.
        derived: ok: the nodes no stage ran, which the viewer computed from this company's stored
            inputs (design/frontend.md, F3); empty when everything shown was stored by the run.
    """

    state: SectionState
    stage: str | None = None
    lenses: list[str] = Field(default_factory=list)
    error: str | None = None
    derived: list[str] = Field(default_factory=list)


class Fact(_ViewModel):
    """One labelled value: `raw` for sorting and maths, `display` for showing; `term` is its glossary id."""

    key: str
    label: str
    term: str | None
    raw: Any
    display: str | None
    status: SectionStatus


class Column(_ViewModel):
    """A campaign table column.

    Args:
        source: where its values come from: "attrs.<key>" or "<node>.<field>".
        numeric: right-align and sort numerically.
    """

    key: str
    label: str
    term: str | None
    numeric: bool
    source: str


class Cell(_ViewModel):
    """One table cell: `raw` to sort on, `display` to show, `status` for why it may be empty."""

    raw: str | float | int | None
    display: str | None
    status: SectionState


class CampaignRow(_ViewModel):
    """One candidate of a campaign table.

    Args:
        outcome: None while the candidate is drawn but not decided.
        stage, rule, reason: from the candidate's last decision.
        cells: `Column.key` -> cell.
    """

    candidate: str
    name: str | None
    stratum: str
    batch: int
    outcome: Literal["pass", "reject"] | None
    stage: str | None
    rule: str | None
    reason: str | None
    overall_stance: float | None
    run_id: str | None
    cells: dict[str, Cell]


class CampaignTable(_ViewModel):
    """The campaign's candidates as a table, served at `routes.CAMPAIGN_TABLE`."""

    schema_version: Literal[1] = 1
    campaign_id: str
    columns: list[Column]
    rows: list[CampaignRow]
    source: SourceNote


class LensStance(_ViewModel):
    """One lens in the verdict strip; `not_run_stage` names the stage that would have run it."""

    lens: str
    status: Literal["ok", "failed", "abstained", "not_run"]
    stance: int | None
    confidence: float | None
    not_run_stage: str | None


class VerdictStrip(_ViewModel):
    """The campaign outcome and per-lens stances at the top of the company page."""

    outcome: Literal["pass", "reject"] | None
    stopped_at: str | None
    rule: str | None
    reason: str | None
    overall_stance: float | None
    lenses: list[LensStance]
    review_flags: list[str]


class CompanyHeader(_ViewModel):
    """Identity, profile facts and key metrics of the company; `attrs` are the snapshot attributes."""

    candidate: str
    name: str | None
    attrs: dict[str, Any]
    profile: list[Fact]
    profile_status: SectionStatus
    business_summary: str | None
    key_metrics: list[Fact]
    data_date: date | None


class StatementLine(_ViewModel):
    """One statement line; `values`, `display` and `caveats` are parallel to `FinancialsSection.periods`."""

    key: str
    label: str
    term: str | None
    values: list[float | None]
    display: list[str | None]
    caveats: list[list[str]]


class FinancialsSection(_ViewModel):
    """Financial statements by period, with currency, scale and provider."""

    status: SectionStatus
    currency: str | None
    scale: str | None
    provider: str | None
    periods: list[date]
    lines: list[StatementLine]
    notes: list[str]


class PriceSection(_ViewModel):
    """Price charts and facts, and (with its own status) the valuation charts and facts."""

    status: SectionStatus
    charts: list[LineChart]
    facts: list[Fact]
    valuation_status: SectionStatus
    valuation_charts: list[LineChart]
    valuation_facts: list[Fact]


class VerdictsSection(_ViewModel):
    """The candidate's verdicts and the values they cite.

    Args:
        anchors: `CitedView.id` -> "<tab>#<anchor>" of where that value is shown on the page.
    """

    status: SectionStatus
    candidate: CandidateView | None
    cited: dict[str, CitedView]
    anchors: dict[str, str]


class ReviewSection(_ViewModel):
    """The post-panel review of the dossier, if one ran."""

    status: SectionStatus
    review: DossierReview | None


class DatasetProvenance(_ViewModel):
    """Where one dataset came from: provider, size, latest known-at time and suspect rows."""

    dataset: str
    node: str
    status: SectionStatus
    provider: str | None
    rows: int
    known_at_max: datetime | None
    suspect_rows: list[dict[str, Any]]


class DataSection(_ViewModel):
    """Data provenance for the company page."""

    status: SectionStatus
    datasets: list[DatasetProvenance]
    fx_notes: list[str]


class CompanyView(_ViewModel):
    """One company in a campaign as plain data, served at `routes.COMPANY`."""

    schema_version: Literal[1] = 1
    campaign_id: str
    candidate: str
    run_id: str | None
    header: CompanyHeader
    verdict: VerdictStrip
    financials: FinancialsSection
    price: PriceSection
    verdicts: VerdictsSection
    review: ReviewSection
    data: DataSection
    source: SourceNote
