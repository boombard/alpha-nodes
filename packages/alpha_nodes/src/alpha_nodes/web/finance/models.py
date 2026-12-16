"""Finance view models: the campaign table and the company page; see documentation/design/frontend.md, Views.

Every section carries a `SectionStatus` so the page can say why something is missing (not fetched
yet, failed, unavailable) instead of showing a blank. Values the UI shows come as `raw` plus a
formatted `display`. `CandidateView` and `CitedView` are the generic run view models.
"""

from datetime import date, datetime
from typing import Any, Literal

from lensgraph.charts import LineChart
from lensgraph.verdict import DossierReview
from pydantic import Field, PositiveFloat

from ...backtest.models import PerformanceRow
from ...portfolio.models import CostModel, ExecutionSpec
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


class Shown(_ViewModel):
    """A number as `raw` (sorting, maths) plus its formatted `display`; None when unknown."""

    raw: float | None
    display: str | None


class ContributionView(_ViewModel):
    """One signal's part of a name's monthly expected return (`raw` is a monthly decimal)."""

    signal_id: str
    value: Shown


class PortfolioTrade(_ViewModel):
    """The order for one held name. `shares` is float (fractional where the listing allows);
    `shares_display` shows up to 4 decimals, trailing zeros trimmed. `value` and `cost` are in the base currency."""

    side: Literal["buy", "sell"]
    shares: float
    shares_display: str
    price: Shown
    currency: str
    value: Shown
    cost: Shown


class PortfolioRow(_ViewModel):
    """One held name (weight > 0) of the portfolio.

    Args:
        region: the snapshot's `un_region` attr (UN M49 region of the company's place).
        mu_monthly: the monthly expected return (`raw` a decimal); `mu_annual` is it compounded over 12 months.
        flags: from the expected returns: `prior_used`, `no_rank:<signal>`, `ic_unmeasured:<signal>`.
        trade: the order to reach the weight, if one was made.
    """

    symbol: str
    name: str | None
    listing_country: str | None
    region: str | None
    sector: str | None
    weight: Shown
    mu_monthly: Shown
    mu_annual: Shown
    composite: Shown
    contributions: list[ContributionView]
    flags: list[str]
    trade: PortfolioTrade | None


class TradeRow(_ViewModel):
    """One order of the portfolio's trade list: a name in the target or a holding sold in full.

    Args:
        name: the snapshot's name, None for a holding outside the campaign's snapshot.
        exit: True when the name has no target weight, so the order sells the whole holding.
    """

    symbol: str
    name: str | None
    exit: bool
    trade: PortfolioTrade


class NotHeldRow(_ViewModel):
    """An accepted name the portfolio does not hold, with why (no composite / no returns / not chosen)."""

    symbol: str
    name: str | None
    reason: str


class WeightGroup(_ViewModel):
    """Total portfolio weight in one sector or region."""

    label: str
    weight: Shown


class PortfolioSummary(_ViewModel):
    """The portfolio at a glance: formation, policy, risk, cash, group weights, trade cost and turnover."""

    portfolio_id: str
    created_at: datetime
    formation_date: date
    policy: str
    base_currency: str
    account_value: float
    names_held: int
    ex_ante_vol: Shown
    cash: Shown
    sector_weights: list[WeightGroup]
    region_weights: list[WeightGroup]
    total_trade_cost: Shown
    turnover: Shown
    binding: list[str]


class EvidenceRow(_ViewModel):
    """Evidence on one signal in one market: `status` says measured, prior or unmeasured."""

    signal_id: str
    market: str
    status: Literal["measured", "prior", "unmeasured"]
    ic: Shown
    source: str
    window_end: date


class PortfolioView(_ViewModel):
    """The latest stored portfolio of a campaign, served at `routes.PORTFOLIO`.

    Args:
        terms: key -> glossary term id: the column headers (`weight`, `mu`, `composite`, `ic`, `volatility`) and
            the `prior_used` flag chip (`prior`).
        trades: every order of the stored trade list in its order (sells first), exits of holdings with no
            target weight included: `rows` covers only names with a weight, so it cannot list those sells.
        notes: the portfolio's notes verbatim (survivorship, priors, drops).
    """

    kind: Literal["portfolio"] = "portfolio"
    campaign_id: str
    summary: PortfolioSummary
    rows: list[PortfolioRow]
    trades: list[TradeRow]
    not_held: list[NotHeldRow]
    evidence: list[EvidenceRow]
    notes: list[str]
    terms: dict[str, str]


class PortfolioEmpty(_ViewModel):
    """No portfolio stored yet for the campaign; `command` is the CLI line that builds one."""

    kind: Literal["empty"] = "empty"
    campaign_id: str
    command: str


# --- backtests (design/frontend.md, Views) ---------------------------------------------------------------------------


class BacktestListItem(_ViewModel):
    """One stored backtest report in the list: enough to pick one (`start` and `end` are formation dates)."""

    id: str
    config_name: str
    created_at: datetime
    arms: list[str]
    start: date
    end: date


class BacktestListView(_ViewModel):
    """`GET /api/backtests`: the stored reports, newest first."""

    items: list[BacktestListItem]


class HoldingsPosition(_ViewModel):
    """One symbol in an arm's month: the weight after trading, the trade that got there, and its region and sector."""

    symbol: str
    weight: float
    trade: float
    region: str | None
    sector: str | None


class HoldingsMonth(_ViewModel):
    """An arm's holdings at one formation date; a symbol sold in full shows with weight 0."""

    date: date
    positions: list[HoldingsPosition]


class BacktestView(_ViewModel):
    """`GET /api/backtests/{id}`: one stored report as the Backtests page shows it, built from the report's frames.

    Args:
        performance: the report's performance rows as stored.
        nav: series (every arm and benchmark) -> (formation date, net NAV from 1.0).
        drawdown: same shape: NAV over its running peak minus 1 (0 or negative).
        holdings: arm -> its months, oldest first.
        notes: the report's notes.
        biases: the biases and cost assumptions every report states, always shown.
    """

    id: str
    config_name: str
    created_at: datetime
    start: date
    end: date
    performance: list[PerformanceRow]
    nav: dict[str, list[tuple[date, float]]]
    drawdown: dict[str, list[tuple[date, float]]]
    holdings: dict[str, list[HoldingsMonth]]
    notes: list[str]
    biases: list[str]


# --- write actions: holdings import and the order ticket (design/frontend.md, Server and Views) ---------------------

RowStatus = Literal["ok", "unmatched", "value_mismatch", "no_quote"]
MatchedBy = Literal["alias", "name", "previous", "manual"]


class DraftRowView(_ViewModel):
    """One position row read from a screenshot, with its matched symbol and check result.

    Args:
        name_shown: the name as printed; the key of the user's edit for this row.
        value: the printed value of the row (in `currency`); `close` the latest close per share and `gap` the
            relative gap between the printed value and quantity x close (set when the row was checked).
        value_at_close: quantity x latest close in the value's own currency and unit (pence for a GBp row), the
            figure the printed `value` was compared with (its display carries the currency code); None for an unmatched row, a `no_quote` row, or a row
            with no comparable currency.
        status: `ok`, `unmatched` (no or several candidate symbols), `value_mismatch` or `no_quote`; `note` says why.
    """

    name_shown: str
    quantity: float
    value: Shown
    currency: str | None
    row_text: str
    symbol: str | None
    status: RowStatus
    matched_by: MatchedBy | None
    note: str | None
    close: Shown
    gap: Shown
    value_at_close: Shown


class SymbolOption(_ViewModel):
    """One symbol the review's picker offers: a member of the campaign's screen, with its name."""

    symbol: str
    name: str


class HoldingsDraftView(_ViewModel):
    """What the user reviews after dropping screenshots, served by `routes.HOLDINGS_IMPORT`; nothing is saved yet.

    Args:
        draft_id: the handle to send back to `routes.HOLDINGS_CONFIRM`; drafts live in the server's memory for one hour.
        cash, account_value: as printed on the screens; `suggested_account_value` is the printed value, else printed cash
            plus the holdings at the latest closes (in `base_currency`); None, with `account_value_note` saying why, when the
            screens print neither (IG's never do), so the user always enters the account value.
        all_ok: every row is matched and passed the value check.
        expires_at: when the server forgets the draft.
        members: the campaign's screen members (sorted by symbol), the options of the symbol picker.
    """

    draft_id: str
    campaign_id: str
    rows: list[DraftRowView]
    cash: Shown
    cash_currency: str | None
    account_value: Shown
    suggested_account_value: Shown
    account_value_note: str | None
    base_currency: str
    all_ok: bool
    expires_at: datetime
    members: list[SymbolOption]


class HoldingsConfirmRequest(_ViewModel):
    """The body of `routes.HOLDINGS_CONFIRM`.

    Args:
        edits: `name_shown` -> symbol to map a row, or None to skip it (drop it from the holdings).
        quantities: `name_shown` -> corrected quantity (> 0) of a kept row, for a misread quantity; a name the draft
            does not have, or a skipped row, is a 400.
        account_value: base-currency account value to size the ticket for; default the suggested one, else the portfolio's.
    """

    draft_id: str
    edits: dict[str, str | None] = Field(default_factory=dict)
    quantities: dict[str, PositiveFloat] = Field(default_factory=dict)
    account_value: float | None = Field(default=None, gt=0)


class OrderRowView(_ViewModel):
    """One limit order of the ticket, in placement order (`step` counts from 1, sells first).

    `level_display` is what to type into the broker ticket, in `display_unit` (e.g. `GBp`); `offset_bps` is its
    distance from `close`, the price the trade was sized at (`close.raw` in major units, `close.display` in `display_unit`).
    """

    step: int
    symbol: str
    side: Literal["buy", "sell"]
    shares: float
    shares_display: str
    level_display: Shown
    display_unit: str
    expiry: str
    offset_bps: Shown
    close: Shown
    flags: list[str]


class SkippedOrderView(_ViewModel):
    """A trade not made, with the reason."""

    symbol: str
    reason: str


class OrderTicketView(_ViewModel):
    """The monthly order ticket as the app shows it (design/finance/portfolio.md, Orders).

    Args:
        placement: how to place the orders (the placement note: sells first).
        cash_left, worst_case_cash: base currency, after the trades at their sizing prices / after every order fills at its limit.
        shortfall: the "worst case" notes, shown beside the worst-case cash.
        notes: the ticket's other notes verbatim (fetch notes), without the placement note and the shortfall.
    """

    ticket_id: str
    campaign_id: str
    portfolio_id: str
    as_of: date
    base_currency: str
    account_value: Shown
    placement: str
    orders: list[OrderRowView]
    skipped: list[SkippedOrderView]
    cash_left: Shown
    worst_case_cash: Shown
    total_cost: Shown
    turnover: Shown
    shortfall: list[str]
    notes: list[str]


class AccountView(_ViewModel):
    """A broker account as `routes.ACCOUNTS` and `routes.ACCOUNT` serve it (design/frontend.md, Write actions).

    Args:
        account_id: the stable id; the `?account=` parameter and `routes.ACCOUNT` take it (a name also works for `?account=`).
        min_trade_value: the smallest trade, in `base_currency`.
        cost: the account's trading costs (`CostModel`).
        execution: the order-placement rule (`ExecutionSpec`).
    """

    account_id: str
    name: str
    broker: str
    base_currency: str
    min_trade_value: float
    cost: CostModel
    execution: ExecutionSpec
    created_at: datetime
    updated_at: datetime


class AccountUpdate(_ViewModel):
    """The body of `PUT routes.ACCOUNT`: the account's editable fields, all of them (a replace, not a patch).

    The nested `cost` and `execution` are validated by their own models; a bad one is a 422 and nothing is written.
    """

    name: str = Field(min_length=1)
    broker: str = Field(min_length=1)
    base_currency: str = Field(min_length=1)
    min_trade_value: float = Field(ge=0)
    cost: CostModel
    execution: ExecutionSpec


class OrderTicketPage(_ViewModel):
    """The Portfolio tab's orders section, served by `routes.ORDERS` (read-only).

    Args:
        ticket: the campaign's latest stored ticket, or None; it may belong to an older portfolio than the tab's.
        account: the account the import and confirm will use (`?account=`, default the portfolio's), or None when
            the store has no account to default to.
        commands: the CLI route to the same result (`holdings import`, then `orders`; `<config>` is the campaign YAML).
        import_enabled, import_note: whether the in-app screenshot import can run (a stored portfolio and the `dev`
            credential); when not, `import_note` says why.
        max_images, max_image_mb: the upload limits the server enforces (the client checks the same numbers).
        terms: ticket column key (`level`, `offset`, `worst_case_cash`) -> glossary term id.
    """

    campaign_id: str
    ticket: OrderTicketView | None
    account: AccountView | None
    commands: list[str]
    import_enabled: bool
    import_note: str | None
    max_images: int
    max_image_mb: int
    terms: dict[str, str]
