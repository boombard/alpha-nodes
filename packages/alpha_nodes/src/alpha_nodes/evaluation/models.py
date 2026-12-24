"""Contracts of the signal lab: specs, the wide price panel, metric rows and the report.

See documentation/design/finance/evaluation.md, Evaluation, "Signal lab: library decision and design".
Every model is frozen and rejects unknown keys, so a typo in a lab config fails at load time.
Statistics that are undefined (too few dates, zero variance) are `None`, never NaN.
"""

from datetime import date, datetime
from typing import Literal, Self, get_args

import pandas as pd
import pandera.pandas as pa
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, field_validator, model_validator

from alpha_nodes.markets import MICS
from alpha_nodes.universe import ListingScreen

SignalName = Literal[
    "mom_12_1",
    "mom_6_1",
    "rev_1m",
    "rev_1m_neg",
    "vol_252",
    "pct_above_ma_200",
    "ma_slope_200_20",
    "pct_above_ma_200_tr",
    "ma_slope_200_20_tr",
    "max_dd_756",
    "ltrev_60_13",
    "season_1y",
    "season_2_5",
    "beta_252",
    "resid_mom_12_1",
    "earnings_yield",
    "owner_earnings_yield",
    "ebit_ev_yield",
    "book_to_market",
    "cf_yield",
    "earnings_yield_5y",
    "gross_profitability",
    "roic_pretax_mean",
]
"""Signals the lab can evaluate (the numbers are trading-day windows or months). The last six are fundamental
value signals (design/finance/evaluation.md, Signal lab: fundamental signals)."""

Ranking = Literal["market", "sector"]
"""Cross-section a signal is ranked within: the whole market, or each sector separately."""

_FROZEN = ConfigDict(frozen=True, extra="forbid")


def _unique(values: list, what: str) -> None:
    if len(set(values)) != len(values):
        raise ValueError(f"duplicate {what}")


class CostSpec(BaseModel):
    """One-way trading costs of a market, in basis points of traded value."""

    model_config = _FROZEN

    buy_bps: float = Field(ge=0)  # includes taxes (UK stamp duty is 50 bps)
    sell_bps: float = Field(ge=0)

    def round_trip(self) -> float:
        """Cost of buying then selling one unit, as a fraction (not bps)."""
        return (self.buy_bps + self.sell_bps) / 1e4


class PeriodSpec(BaseModel):
    """A named sub-window of formation dates, reported beside the whole window (period "all")."""

    model_config = _FROZEN

    name: str
    start: date
    end: date  # formation dates in [start, end]

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.start > self.end:
            raise ValueError(f"period {self.name!r}: start is after end")
        return self


class MarketSpec(BaseModel):
    """One market to evaluate: its formation calendar, its universe and its costs.

    The universe is exactly one of `population` (a `listing_screen`) or `symbols` (a pinned
    list, e.g. US large caps for a cross-check).
    """

    model_config = _FROZEN

    name: str  # report label, e.g. "GB"
    calendar_mic: str  # formation calendar; must be in `markets.MICS`
    population: ListingScreen | None = None
    symbols: list[str] | None = None
    top_n_by_mcap: int | None = Field(default=None, gt=0)  # population only: keep the largest n
    cost: CostSpec

    @field_validator("calendar_mic")
    @classmethod
    def _known_mic(cls, mic: str) -> str:
        if mic not in MICS:
            raise ValueError(f"unknown calendar MIC {mic!r}")
        return mic

    @model_validator(mode="after")
    def _one_universe(self) -> Self:
        if (self.population is None) == (self.symbols is None):
            raise ValueError("give exactly one of population or symbols")
        if self.symbols is not None:
            if not self.symbols:
                raise ValueError("symbols must not be empty")
            _unique(self.symbols, "symbols")
            if self.top_n_by_mcap is not None:
                raise ValueError("top_n_by_mcap applies to a population only")
        return self


class BandSpec(BaseModel):
    """A holding band for the long-only view: enter at the top bucket, stay while `pct >= exit_pct`.

    See documentation/design/finance/evaluation.md, Signal lab conventions (Band). `LabSpec` checks `exit_pct`
    against `quantiles`: it must lie below the entry percentile `(q - 1) / q`.
    """

    model_config = _FROZEN

    exit_pct: float = Field(default=0.5, gt=0, lt=1)  # peer percentile below which a holding is sold


class DelistGridSpec(BaseModel):
    """Assumptions of the delisting sensitivity grid; see `evaluation.bounds` and
    documentation/research/signal-lab-survivorship.md, section 7 item 4.

    Every default is the note's value. The share anchors, drift caps and mix weights are module constants
    of `evaluation.bounds` (they cite the note) and are not configurable. The grid bounds only the
    dropped-delisting effect, shows the bias required to move a result, and is no measurement.
    """

    model_config = _FROZEN

    fail_terminals: list[float] = [-0.30, -0.55, -1.0]  # terminal returns of failures (Shumway 1997)
    merger_terminals: list[float] = [0.0194, 0.0231]  # NYSE/AMEX and Nasdaq (Shumway Table I); the mixes use the first
    drift_points: list[float] = [0.0, 1 / 3, 2 / 3, 1.0]  # fractions of the pre-delisting drift cap
    low_shares: list[float] = [0.005, 0.012, 0.056]  # per year; bottom and universe low cases
    top_low_shares: list[float] = [0.005]  # per year; the top bucket's low cases, each also in `low_shares`

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        for name in ("fail_terminals", "merger_terminals", "drift_points", "low_shares", "top_low_shares"):
            values: list[float] = getattr(self, name)
            _unique(values, name)
        if not self.fail_terminals or not self.merger_terminals or not self.drift_points:
            raise ValueError("fail_terminals, merger_terminals and drift_points must not be empty")
        if any(not -1.0 <= t <= 0.0 for t in self.fail_terminals):
            raise ValueError("fail_terminals must lie in [-1, 0]")
        if any(t < -1.0 for t in self.merger_terminals):
            raise ValueError("merger_terminals must be at least -1")
        if any(not 0.0 <= k <= 1.0 for k in self.drift_points):
            raise ValueError("drift_points must lie in [0, 1]")
        if any(not 0.0 < s <= 1.0 for s in [*self.low_shares, *self.top_low_shares]):
            raise ValueError("low shares must lie in (0, 1]")
        if not set(self.top_low_shares) <= set(self.low_shares):
            raise ValueError("top_low_shares must be among low_shares (the top-excess pairing needs the same share)")
        return self


class SignalPair(BaseModel):
    """Two signals whose per-date rank correlation the lab reports (`LabSpec.overlaps`)."""

    model_config = _FROZEN

    a: SignalName
    b: SignalName


ArmKind = Literal["restricted", "conditional", "rank_sum"]
"""How an arm combines a value and a profitability signal (design/finance/evaluation.md, Signal lab conventions, Arms)."""


class ArmSpec(BaseModel):
    """A derived signal built from a value and a profitability signal, evaluated beside the plain ones.

    `restricted`: the value where the profitability is present. `conditional`: the value among the
    peers in the upper half of the profitability. `rank_sum`: the mean of the two peer percentiles.
    Every arm is built per ranking, within that ranking's peers. Its `name` labels its rows and
    cannot clash with a `SignalName`; both components must be in `LabSpec.signals`.
    """

    model_config = _FROZEN

    name: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    kind: ArmKind
    value: SignalName
    profitability: SignalName

    @field_validator("name")
    @classmethod
    def _not_a_signal(cls, name: str) -> str:
        if name in get_args(SignalName):
            raise ValueError(f"arm name {name!r} clashes with a signal name")
        return name


class DifferenceSpec(BaseModel):
    """A paired difference `a - b` of two signals or arms, tested per date (`LabReport.differences`)."""

    model_config = _FROZEN

    a: str  # a SignalName in `LabSpec.signals` or an arm name
    b: str


class LabSpec(BaseModel):
    """A whole lab run: markets, signals, horizons and the formation window."""

    model_config = _FROZEN

    markets: list[MarketSpec] = Field(min_length=1)
    signals: list[SignalName] = Field(min_length=1)
    horizons: list[int] = [1, 3, 6, 12]  # forward-return horizons, months
    rankings: list[Ranking] = ["market", "sector"]
    quantiles: int = Field(default=4, ge=2)  # buckets per cross-section
    history_start: date  # first bar requested
    formation_start: date
    formation_end: date | None = None  # None: last month-end with a 1-month forward return
    periods: list[PeriodSpec] = []  # extra splits; the whole window is always period "all"
    min_names: int = Field(default=20, ge=2)  # fewer names on a date: that date is absent
    min_group: int = Field(default=5, ge=1)  # sector ranking: smaller sectors absent that date
    bar_tolerance_days: int = Field(default=7, ge=0)  # slack when matching a date to a bar
    band: BandSpec | None = None  # None: no banded metrics (MetricRow's banded fields stay None)
    profile_months: int = Field(default=12, ge=0)  # K of the one-month-return horizon profile; 0: none
    delist_grid: DelistGridSpec | None = None  # None: no delisting sensitivity grid
    # Signal-overlap check (return-free): the median per-date rank correlation of each pair, over the formation
    # dates from `overlap_start` (None: from `formation_start`) with at least `overlap_min_names` names holding both.
    overlaps: list[SignalPair] = []
    overlap_start: date | None = None
    overlap_min_names: int = Field(default=40, ge=2)
    arms: list[ArmSpec] = []  # derived signals, evaluated after the plain ones
    differences: list[DifferenceSpec] = []  # paired a - b tests over signals and arms

    @property
    def evaluated(self) -> list[str]:
        """Names of everything the lab evaluates, in report order: the signals, then the arms."""
        return [*self.signals, *(a.name for a in self.arms)]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _unique([m.name for m in self.markets], "market names")
        _unique(self.signals, "signals")
        _unique(self.horizons, "horizons")
        _unique(self.rankings, "rankings")
        if any(h <= 0 for h in self.horizons):
            raise ValueError("horizons must be positive")
        if self.history_start > self.formation_start:
            raise ValueError("history_start is after formation_start")
        if self.formation_end is not None and self.formation_start > self.formation_end:
            raise ValueError("formation_start is after formation_end")
        names = [p.name for p in self.periods]
        _unique(names, "period names")
        if "all" in names:
            raise ValueError('period name "all" is reserved for the whole window')
        _unique([a.name for a in self.arms], "arm names")
        for arm in self.arms:
            for component in (arm.value, arm.profitability):
                if component not in self.signals:
                    raise ValueError(f"arm {arm.name!r}: component {component!r} is not in signals")
        known = {*self.signals, *(a.name for a in self.arms)}
        for diff in self.differences:
            for operand in (diff.a, diff.b):
                if operand not in known:
                    raise ValueError(f"difference operand {operand!r} is neither a signal nor an arm")
        if self.band is not None and self.band.exit_pct >= (self.quantiles - 1) / self.quantiles:
            raise ValueError(f"band.exit_pct must be below the entry percentile {(self.quantiles - 1) / self.quantiles}")
        return self


class PanelExclusion(BaseModel):
    """A symbol left out of a panel and why (e.g. "no bars", "fetch error: ...")."""

    model_config = _FROZEN

    symbol: str
    reason: str


class PanelCoverage(BaseModel):
    """What a market's panel covers: members, priced members, exclusions and data-quality counts."""

    model_config = _FROZEN

    market: str
    members: int  # after top_n_by_mcap
    with_prices: int
    exclusions: list[PanelExclusion]
    late_start: list[str]  # first bar after formation_start + bar_tolerance_days
    suspect_bars: int  # total; `suspect_reasons` splits it by reason
    suspect_reasons: dict[str, int] = {}  # suspect bars per quality reason (a bar can have several)
    notes: list[str] = []  # population notes (e.g. listings not covered)
    no_fundamentals: list[PanelExclusion] = []  # priced symbols kept in the panel with no fundamentals (they stay absent); empty unless loaded


PANEL_SCHEMA = pa.DataFrameSchema(
    columns={r"^.*$": pa.Column(float, pa.Check.gt(0), nullable=True, regex=True)},
    index=pa.Index(
        "datetime64[ns]",
        unique=True,
        checks=pa.Check(lambda s: s.is_monotonic_increasing, name="monotonic_increasing"),
    ),
    coerce=False,
)
"""Wide panel frame: ascending unique bar dates; one float64 column per symbol, NaN = no bar."""


class PricePanel(BaseModel):
    """A market's wide price panel plus what the signals need: sectors and formation dates.

    Held in memory only, never serialised. `tr` and `close` share index and columns. The fundamental
    signals also need `fundamentals`, `trading_currency` and `fx`, which `load_panel` fills only when a
    requested signal reads them (`fundamentals` is None otherwise).
    """

    model_config = ConfigDict(frozen=True, extra="forbid", arbitrary_types_allowed=True)

    market: str
    tr: pd.DataFrame  # total-return index, PANEL_SCHEMA
    close: pd.DataFrame  # unadjusted close, PANEL_SCHEMA
    sectors: dict[str, str | None]  # symbol -> canonical sector; None when unknown
    formation: pd.DatetimeIndex  # month-end sessions, ascending
    coverage: PanelCoverage
    # Fundamental signals only. None: not loaded. Else symbol -> its `fundamentals` frame (every known filing,
    # rejected ones excluded; a symbol with none is absent from the dict).
    fundamentals: dict[str, pd.DataFrame] | None = None
    trading_currency: dict[str, str] = {}  # symbol -> major-unit currency of its bars (a GBp series is GBP)
    fx: pd.DataFrame | None = None  # `fx` frame (entity, date, usd_per_unit) of every currency the panel needs
    # Memo of `signals.compute_signal` for the fundamental signals (all six come from one pass); never part of equality.
    _memo: dict = PrivateAttr(default_factory=dict)


class TStats(BaseModel):
    """Mean of a per-date series with its EWC, Newey-West and naive t-statistics.

    The EWC t (referred to Student `t_{ewc_dof}`) is the headline; the Newey-West t (LLSW
    bandwidth, fixed-b p-value and 5 % critical value) is the secondary test; the naive t is
    a foil. See documentation/design/finance/evaluation.md, Signal lab conventions, Inference.
    All but `n` are None with fewer than two dates; the EWC fields are None when `ewc_dof`
    is 0; an undefined t has a None t and p.
    """

    model_config = _FROZEN

    mean: float | None
    t_naive: float | None
    t_ewc: float | None
    se_ewc: float | None = None  # |mean / t_ewc|: the EWC standard error; None when the t is undefined or zero
    p_ewc: float | None
    ewc_dof: int | None  # degrees of freedom `nu` of the EWC t
    t_nw: float | None  # Newey-West t, LLSW bandwidth, no small-sample factor
    p_nw: float | None  # fixed-b two-sided p-value of `t_nw`
    nw_crit: float | None  # fixed-b two-sided 5 % critical value for `|t_nw|`
    nw_lag: int | None
    n: int  # dates with a value


class MetricRow(BaseModel):
    """Evaluation of one signal in one market, ranking, horizon and period."""

    model_config = _FROZEN

    market: str
    signal: str  # a SignalName or an arm name
    ranking: Ranking
    horizon: int  # months
    period: str  # a `PeriodSpec` name or "all"
    names_median: float | None  # median names per date with signal and forward return
    ic: TStats  # rank correlation of signal and forward return
    spread: TStats  # top minus bottom bucket, per horizon
    top_excess: TStats  # top bucket minus the cross-section mean, per horizon
    # Survivor means over the dates of the period (bucket mean forward return per date, then averaged);
    # the `m_b` of the delisting grid (see `DelistGridSpec`). None when there is no date.
    bottom_mean: float | None = None
    top_mean: float | None = None
    universe_mean: float | None = None  # cross-section mean of the names with a signal and a forward return
    top_turnover: float | None  # mean share of the top bucket new since t - h
    spread_net: float | None  # spread.mean - (top + bottom turnover) * round_trip
    top_excess_net: float | None  # top_excess.mean - top_turnover * round_trip
    # Holding-band view (LabSpec.band); all None without a band.
    banded_excess: TStats | None = None  # band members minus the cross-section mean, per horizon
    banded_buy_turnover: float | None = None  # mean share of members new since t - h
    banded_excess_net: float | None = None  # banded_excess.mean - (buys * buy_bps + sells * sell_bps) / 1e4


class ProfilePoint(BaseModel):
    """One point of a horizon profile: the IC of the signal against the single month `k` ahead."""

    model_config = _FROZEN

    k: int  # months ahead: the return of month t + k, from t + k - 1 to t + k
    ic: TStats  # rank IC series for this k (no overlap; `tstats` with horizon 1)
    cum_ic: float | None  # sum of the mean ICs for 1..k; None from the first k with an undefined mean


class ProfileRow(BaseModel):
    """The horizon profile of one signal in one market, ranking and period, for k = 1..K.

    See documentation/design/finance/evaluation.md, Signal lab conventions, Horizon profile.
    """

    model_config = _FROZEN

    market: str
    signal: str  # a SignalName or an arm name
    ranking: Ranking
    period: str  # a `PeriodSpec` name or "all"
    points: list[ProfilePoint]


class GridCell(BaseModel):
    """One cell of the delisting grid: one return value combined with one share.

    See `evaluation.bounds`. `change` is the spread change `-delta` in a bottom row set, the top-excess
    change `delta_top - delta_universe` (paired universe cell) in a top row set, and None in the universe
    row set. All values are fractions per holding period, not percent.
    """

    model_config = _FROZEN

    share_kind: str  # "anchor" (Eisdorfer Table 2) or the annual low-case rate, e.g. "0.5%/yr"
    share: float  # share of the bucket's names delisting within the horizon
    terminal: float  # failure terminal return; in a merger-only top row, the merger terminal
    drift: float  # fraction of the drift cap
    ret: float  # `R_hp` of the row
    delta: float  # `share x (R_hp - m_b)`
    restored_mean: float  # `m_b + delta`
    change: float | None


class BreakEven(BaseModel):
    """The smallest share at which one return value moves the statistic by one standard error.

    The statistic's full change counts, including (in the top row sets) the paired universe term; the
    share is the bucket's own share. Top row sets have one break-even per return value and share kind,
    because the universe share the pairing ties to the top share differs by kind.
    """

    model_config = _FROZEN

    terminal: float
    drift: float
    ret: float
    share_kind: str | None = None  # top row sets: the share path ("anchor" or a low rate); else None
    share: float | None  # None: "none" (the change has the wrong sign, or the standard error is undefined)


class GridRowSet(BaseModel):
    """One row set of the grid at one horizon: its cells and its break-even shares."""

    model_config = _FROZEN

    name: Literal["bottom", "top_merger", "top_mixed", "universe"]
    statistic: Literal["spread", "top_excess"]  # what the break-even is measured against
    survivor_mean: float  # `m_b`
    se: float | None  # EWC standard error of the statistic
    cells: list[GridCell]
    break_evens: list[BreakEven]


class DelistGrid(BaseModel):
    """The delisting grid of one metric row (market, signal, ranking, horizon, period)."""

    model_config = _FROZEN

    market: str
    signal: str  # a SignalName or an arm name
    ranking: Ranking
    horizon: int
    period: str
    anchors: dict[str, float]  # bucket -> Eisdorfer-anchor share at this horizon
    row_sets: list[GridRowSet]


class StageTiming(BaseModel):
    """Wall time of one run stage, e.g. "panel:GB", "signals", "metrics"."""

    model_config = _FROZEN

    stage: str
    seconds: float


class OverlapRow(BaseModel):
    """Per-date rank correlation of two signals in one market: its median and quartiles over dates.

    No forward return is involved (see `LabSpec.overlaps`). The statistics are `None` when no date had
    enough names holding both signals; `n_dates` counts the dates that did.
    """

    model_config = _FROZEN

    market: str
    a: SignalName
    b: SignalName
    n_dates: int
    median: float | None
    q25: float | None
    q75: float | None


class DifferenceRow(BaseModel):
    """Paired difference `a - b` in one market, ranking, horizon and period (`LabSpec.differences`).

    Each statistic is the `TStats` of the per-date difference of the two operands' series, over the
    dates where both are defined. The nets subtract row b's net from row a's.
    """

    model_config = _FROZEN

    market: str
    a: str
    b: str
    ranking: Ranking
    horizon: int
    period: str
    ic: TStats
    spread: TStats
    top_excess: TStats
    spread_net: float | None
    top_excess_net: float | None


class LabReport(BaseModel):
    """Result of a lab run; serialised to JSON for the report and the demo."""

    model_config = _FROZEN

    spec: LabSpec
    created_at: datetime  # UTC-aware, from the store clock
    coverage: list[PanelCoverage]
    rows: list[MetricRow]
    profiles: list[ProfileRow] = []  # empty when `spec.profile_months` is 0
    delist_grids: list[DelistGrid] = []  # empty without `spec.delist_grid`
    overlaps: list[OverlapRow] = []  # empty without `spec.overlaps`
    differences: list[DifferenceRow] = []  # empty without `spec.differences`
    timings: list[StageTiming]
    notes: list[str]  # always includes the survivorship note
