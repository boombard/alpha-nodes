"""Spec and report models of the walk-forward portfolio backtest.

See documentation/design/finance/evaluation.md, Portfolio backtest. Pydantic only: no pandas frames at
import time, and nothing imported from `alpha_nodes.evaluation` or `cvxpy`, so the web app can read a stored
report. The two validators that need the lab (the market universe rules and the lab signal names) import it
lazily when they run, never when this module loads. All models are frozen and reject unknown keys.
"""

from __future__ import annotations

import hashlib
from datetime import date, datetime
from typing import TYPE_CHECKING, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from alpha_nodes.portfolio.models import (
    BlendSpec,
    CostModel,
    PortfolioSpec,
    SignalSpec,
    TurnoverControl,
)
from alpha_nodes.universe import ListingScreen

if TYPE_CHECKING:
    import pandas as pd

_FROZEN = ConfigDict(frozen=True, extra="forbid")

Tier = Literal["strong", "t3", "exploratory"]
"""Multiple-testing verdict on an active-return p; same values as `evaluation.report.Tier` (a test pins it), redeclared
because this module must not import `evaluation`."""


class BacktestMarket(BaseModel):
    """One market of the backtest: its formation calendar and its universe (no costs: they come from the portfolio spec).

    Exactly one of `population` (a `listing_screen`) or `symbols` (a pinned list). The universe rules are those of
    `evaluation.models.MarketSpec`, applied by delegating to it.
    """

    model_config = _FROZEN

    name: str  # report label, e.g. "GB"
    calendar_mic: str  # formation calendar; must be in `markets.MICS`
    population: ListingScreen | None = None
    symbols: list[str] | None = None
    top_n_by_mcap: int | None = None  # population only: keep the largest n

    @model_validator(mode="after")
    def _universe_rules(self) -> Self:
        from alpha_nodes.evaluation.models import CostSpec, MarketSpec

        MarketSpec(**self.model_dump(), cost=CostSpec(buy_bps=0, sell_bps=0))
        return self


class EvidenceSpec(BaseModel):
    """Which past months feed the walk-forward IC evidence at each formation date (see Portfolio backtest, no look-ahead)."""

    model_config = _FROZEN

    window: Literal["expanding", "rolling"] = "expanding"
    window_months: int | None = None  # rolling only
    min_months: int = Field(default=36, gt=0)  # fewer months of history: the signal is unmeasured

    @model_validator(mode="after")
    def _rolling_window(self) -> Self:
        if self.window == "rolling" and (
            self.window_months is None or self.window_months < self.min_months
        ):
            raise ValueError("a rolling window needs window_months >= min_months")
        return self


class CandidateSpec(BaseModel):
    """How each month's candidate set is chosen: the top names per region by composite ("quota"), or the whole screen."""

    model_config = _FROZEN

    mode: Literal["quota", "screen"] = "quota"
    per_region: dict[str, int] | None = (
        None  # region label (at `PortfolioSpec.region_level`) -> names kept
    )

    @model_validator(mode="after")
    def _quota_needs_regions(self) -> Self:
        if self.mode == "quota" and (
            not self.per_region or any(n <= 0 for n in self.per_region.values())
        ):
            raise ValueError("quota mode needs per_region with positive counts")
        return self


class ArmSpec(BaseModel):
    """One variant of the backtest: the base spec with some settings replaced (`None` / empty = the base's value)."""

    model_config = _FROZEN

    name: str
    blend: BlendSpec | None = None
    candidates: CandidateSpec | None = None
    evidence: EvidenceSpec | None = None  # walk-forward evidence window; None = the spec's
    portfolio_overrides: dict[str, Any] = {}  # `PortfolioSpec` fields to replace
    turnover: TurnoverControl | None = None  # turnover control; None = the spec's


def _lab_signal_names() -> frozenset[str]:
    """The lab's `SignalName` values (imported lazily to keep `evaluation` out of this module's import)."""
    from typing import get_args

    from alpha_nodes.evaluation.models import SignalName

    return frozenset(get_args(SignalName))


class BacktestSpec(BaseModel):
    """Everything a backtest run is configured by; stored in the report (design: evaluation.md, Portfolio backtest).

    `signals`, `blend`, `candidates` and `portfolio` are the base settings; each arm may override the blend,
    the candidates and fields of the portfolio spec (`resolved`).
    """

    model_config = _FROZEN

    markets: list[BacktestMarket]
    history_start: date  # first bar date of the panels (warm-up for signals and covariance)
    start: date  # first formation date
    end: date | None = None  # None = the last formation date the data supports
    bar_tolerance_days: int = 7  # a first bar later than this after `history_start` is a late start
    signals: list[SignalSpec]
    min_peers: int  # smallest peer group that gets a percentile
    evidence: EvidenceSpec
    blend: BlendSpec
    candidates: CandidateSpec
    portfolio: PortfolioSpec
    turnover: TurnoverControl = TurnoverControl()  # base turnover control (off by default); arms may override it
    arms: list[ArmSpec]
    benchmarks: list[Literal["screen_equal", "candidates_equal"]] = ["screen_equal"]
    cash_rate_annual: float = 0.0  # return on the cash weight

    def resolved(self, arm: ArmSpec) -> tuple[BlendSpec, CandidateSpec, PortfolioSpec]:
        """The blend, candidate and portfolio settings `arm` runs with: its overrides on the base, re-validated."""
        portfolio = PortfolioSpec.model_validate(
            {**self.portfolio.model_dump(), **arm.portfolio_overrides}
        )
        return arm.blend or self.blend, arm.candidates or self.candidates, portfolio

    def turnover_for(self, arm: ArmSpec) -> TurnoverControl:
        """The turnover control `arm` runs with: its own, else the spec's."""
        return arm.turnover or self.turnover

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        for what, names in (
            ("market", [m.name for m in self.markets]),
            ("arm", [a.name for a in self.arms]),
        ):
            if len(set(names)) != len(names):
                raise ValueError(f"duplicate {what} names")
        if not self.arms:
            raise ValueError("give at least one arm")
        if self.start <= self.history_start:
            raise ValueError("start must be after history_start")
        known = _lab_signal_names()
        for signal in self.signals:
            if signal.field not in known:
                raise ValueError(f"signal field {signal.field!r} is not a lab signal")
        for arm in self.arms:
            self.resolved(arm)  # raises on an invalid override
        return self


class MonthRecord(BaseModel):
    """One arm's month: the trades at `formation_date` and the return over the month after it.

    `weights` are after trading, `previous_weights` the drifted ones before (trades = the difference);
    `candidates` maps each candidate to its composite score, i.e. why it was eligible.
    """

    model_config = _FROZEN

    formation_date: date
    weights: dict[str, float]
    previous_weights: dict[str, float]
    candidates: dict[str, float]
    cash: float
    n_candidates: int
    buy_turnover: float
    sell_turnover: float
    cost: float  # fraction of NAV
    gross_return: float
    net_return: float
    binding: list[str]  # constraints active at the optimum
    solver_status: str | None
    notes: list[str] = []


class ArmSeries(BaseModel):
    """One arm's whole run: the resolved settings it ran with and its months."""

    model_config = _FROZEN

    arm: str
    blend: BlendSpec
    candidates: CandidateSpec
    portfolio: PortfolioSpec
    turnover: TurnoverControl = TurnoverControl()  # a report stored before M13.13 has none: off
    months: list[MonthRecord]


class BenchmarkSeries(BaseModel):
    """A benchmark's monthly returns (`BacktestSpec.benchmarks`), dated by formation date."""

    model_config = _FROZEN

    name: str
    dates: list[date]
    returns: list[float]


class PerformanceRow(BaseModel):
    """Summary statistics of one series, optionally against another (`versus`) with the active-return test.

    `active_*` is the EWC t on monthly active returns; `holm_p` is Holm-adjusted within the row's `family`.
    Undefined statistics are None.
    """

    model_config = _FROZEN

    series: str
    versus: str | None
    family: Literal["benchmark", "arm"] = "benchmark"
    """What `versus` is: a benchmark, or the `base` arm (arm-vs-base rows). Each is its own Holm family."""
    months: int
    ann_return: float
    ann_vol: float
    sharpe: float | None
    max_drawdown: float
    ann_turnover: float | None
    ann_cost: float | None
    active_mean: float | None
    active_t: float | None
    active_p: float | None
    active_nu: int | None
    holm_p: float | None
    tier: Tier | None


class SymbolInfo(BaseModel):
    """Static facts about a symbol the report's frames join on (what the portfolio constraints used)."""

    model_config = _FROZEN

    listing_country: str
    region: str | None
    sector: str | None
    currency: str
    market: str


class CoverageSummary(BaseModel):
    """A plain summary of the lab's `PanelCoverage` for one market, so the report needs no `evaluation` import."""

    model_config = _FROZEN

    market: str
    members: int
    excluded: dict[str, int]  # exclusion reason -> names
    late_starts: int


def _spec_json(spec: BacktestSpec) -> str:
    """The spec JSON the report id hashes. Turnover control is left out while it is off everywhere, so a spec that
    does not use it (every report stored before M13.13) keeps its id."""
    off = spec.turnover.is_off and all(a.turnover is None for a in spec.arms)
    return spec.model_dump_json(exclude={"turnover": True, "arms": {"__all__": {"turnover"}}} if off else None)


def report_id(spec: BacktestSpec, created_at: datetime) -> str:
    """`bt-` + first 12 hex of the SHA-256 of the spec JSON and the creation time."""
    digest = hashlib.sha256(f"{_spec_json(spec)}|{created_at.isoformat()}".encode()).hexdigest()
    return f"bt-{digest[:12]}"


class BacktestReport(BaseModel):
    """The immutable result of one backtest run, stored as one JSON file (design: evaluation.md, Portfolio backtest,
    Storage and exploration). The three frame methods are the exploration API for notebooks and the web app.

    `id` is derived from `spec` and `created_at`; a stored report with a different id is rejected.
    """

    model_config = _FROZEN

    id: str = ""  # filled from `spec` and `created_at` when absent
    config_name: str
    spec: BacktestSpec
    created_at: datetime  # UTC-aware, from the store clock
    arms: list[ArmSeries]
    benchmarks: list[BenchmarkSeries]
    rows: list[PerformanceRow]
    symbols: dict[str, SymbolInfo]
    coverage: list[CoverageSummary]
    notes: list[str]

    @model_validator(mode="before")
    @classmethod
    def _fill_id(cls, data: Any) -> Any:
        if isinstance(data, dict) and "id" not in data:
            spec = BacktestSpec.model_validate(data["spec"])
            created = data["created_at"]
            if not isinstance(created, datetime):
                created = datetime.fromisoformat(str(created))
            data = {**data, "id": report_id(spec, created)}
        return data

    @model_validator(mode="after")
    def _id_matches_content(self) -> Self:
        if self.id != report_id(self.spec, self.created_at):
            raise ValueError("id does not match the spec and created_at")
        return self

    def returns_frame(self) -> pd.DataFrame:
        """Long frame of monthly returns: date, series, kind (arm | benchmark), gross, net, cost, buy_turnover,
        sell_turnover, nav (net returns compounded from 1.0). Benchmarks have gross = net, zero cost, NaN turnover."""
        import pandas as pd

        rows: list[dict[str, Any]] = []
        for arm in self.arms:
            nav = 1.0
            for m in arm.months:
                nav *= 1 + m.net_return
                rows.append({
                    "date": m.formation_date, "series": arm.arm, "kind": "arm", "gross": m.gross_return,
                    "net": m.net_return, "cost": m.cost, "buy_turnover": m.buy_turnover,
                    "sell_turnover": m.sell_turnover, "nav": nav,
                })  # fmt: skip
        for bench in self.benchmarks:
            nav = 1.0
            for d, r in zip(bench.dates, bench.returns, strict=True):
                nav *= 1 + r
                rows.append({
                    "date": d, "series": bench.name, "kind": "benchmark", "gross": r, "net": r, "cost": 0.0,
                    "buy_turnover": float("nan"), "sell_turnover": float("nan"), "nav": nav,
                })  # fmt: skip
        columns = [
            "date",
            "series",
            "kind",
            "gross",
            "net",
            "cost",
            "buy_turnover",
            "sell_turnover",
            "nav",
        ]
        return pd.DataFrame(rows, columns=columns)

    def weights_frame(self) -> pd.DataFrame:
        """Long frame of holdings: date, arm, symbol, weight (after trading), previous_weight (drifted, before),
        trade (weight - previous_weight), composite (None when not a candidate), listing_country, region, sector."""
        import pandas as pd

        rows: list[dict[str, Any]] = []
        for arm in self.arms:
            for m in arm.months:
                for symbol in sorted(set(m.weights) | set(m.previous_weights)):
                    weight = m.weights.get(symbol, 0.0)
                    previous = m.previous_weights.get(symbol, 0.0)
                    info = self.symbols.get(symbol)
                    rows.append({
                        "date": m.formation_date, "arm": arm.arm, "symbol": symbol, "weight": weight,
                        "previous_weight": previous, "trade": weight - previous,
                        "composite": m.candidates.get(symbol),
                        "listing_country": info.listing_country if info else None,
                        "region": info.region if info else None, "sector": info.sector if info else None,
                    })  # fmt: skip
        columns = ["date", "arm", "symbol", "weight", "previous_weight", "trade", "composite",
                   "listing_country", "region", "sector"]  # fmt: skip
        return pd.DataFrame(rows, columns=columns)

    def performance_frame(self) -> pd.DataFrame:
        """One row per `PerformanceRow`."""
        import pandas as pd

        return pd.DataFrame(
            [r.model_dump() for r in self.rows], columns=list(PerformanceRow.model_fields)
        )


STANDING_BIASES = [
    (
        "Survivorship: universes are current listings, so names that were delisted are missing "
        "(research/signal-lab-survivorship.md); the sign of the net bias is unknown."
    ),
    "The screen uses today's market cap (`top_n_by_mcap`): look-ahead in selection.",
    "Price-only signals: fundamental signals are not backtested (no point-in-time history in free data).",
    "There is no AI gate: candidates are the top names by composite.",
    "Whole shares are ignored: weights are continuous.",
]
"""The biases every backtest report states whatever the run (design/finance/evaluation.md, Biases every report states)."""
BENCHMARK_BIAS = "Benchmarks are gross of costs and rebalance monthly at no cost."


def cost_line(cost: CostModel) -> str:
    """One cost model in a line: bps ranges by listing country, fees, FX and source."""

    def span(d: dict[str, float]) -> str:
        return f"{min(d.values()):g}-{max(d.values()):g}" if d else "-"

    return (
        f"buy {span(cost.buy_bps)} bps, sell {span(cost.sell_bps)} bps by listing country, flat fee "
        f"{span(cost.flat_fee)} per trade, FX {cost.fx_bps:g} bps (source: {cost.source})"
    )


def report_biases(report: BacktestReport) -> list[str]:
    """The biases and assumptions of `report`, one plain line each: the standing biases, one cost line per distinct
    cost model (naming its arms) and the benchmark note. Shared by the text report and the web Backtests view,
    so both state the same thing; lives here (not in `report`) so the web needs no `evaluation` import."""
    costs: dict[str, list[str]] = {}
    for arm in report.arms:
        costs.setdefault(cost_line(arm.portfolio.cost), []).append(arm.arm)
    return [
        *STANDING_BIASES,
        *(f"Costs ({', '.join(names)}): {line}." for line, names in costs.items()),
        BENCHMARK_BIAS,
    ]
