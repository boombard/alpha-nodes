"""Portfolio contracts: signals, evidence, expected returns, policy inputs, target weights and trades.

These are the shared interfaces of the portfolio step (design/finance/portfolio.md); the MVP live
portfolio is one formation date of M13's backtest, so the backtest reuses them unchanged. Everything
here is data and validation: no computation. No model carries AI output (design/finance/portfolio.md,
Boundary).
"""

from datetime import date, datetime
from typing import ClassVar, Literal, Protocol, Self

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from alpha_nodes.peers import FUNDAMENTAL_PEER_FIELDS, PEER_FIELDS

SignalSource = Literal["peer_distribution", "fundamental_peer_distribution"]
"""The only nodes a signal may come from: the two deterministic peer-distribution nodes (never a lens or AI node)."""

EvidenceStatus = Literal["measured", "prior", "unmeasured"]
"""How a signal's IC is known: measured in the signal lab, a ruled prior, or not at all."""

DROPPED_NOTE = "dropped {symbol}: {why}"
"""Format of the note a dropped name leaves in `PortfolioResult.notes`; the web view parses it back (`web/finance/portfolio.py`; built by `build.py`)."""
NO_COMPOSITE_WHY = "no composite score"
"""The `why` of a name dropped for lacking a composite score."""
NO_RETURNS_GAPS_WHY = "gaps in its returns"
"""The `why` of a name dropped for gaps in its returns (other reasons come from the covariance step)."""

WEIGHT_SUM_TOLERANCE = 1e-9


class _Frozen(BaseModel):
    """Base of the portfolio models: immutable, unknown fields rejected."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class PortfolioError(Exception):
    """Base of the portfolio step's failures."""


class EvidenceAfterFormation(PortfolioError):
    """A signal's evidence window ends on or after the formation date (walk-forward guard)."""


class InfeasibleConstraints(PortfolioError):
    """The caps, name limit and budget admit no portfolio."""


class OptimiserFailed(PortfolioError):
    """The optimiser returned a status other than optimal."""


class SignalSpec(_Frozen):
    """One signal that enters the score: a ranked field of a peer-distribution node.

    `markets` are the listing countries where it applies; empty means all.
    """

    signal_id: str
    source: SignalSource
    field: str
    sign: Literal[1, -1] = 1
    markets: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _field_matches_source(self) -> Self:
        allowed = PEER_FIELDS if self.source == "peer_distribution" else FUNDAMENTAL_PEER_FIELDS
        if self.field not in allowed:
            raise ValueError(f"field {self.field!r} is not a {self.source} field")
        return self


class SignalEvidence(_Frozen):
    """Dated evidence on one signal's rank IC in one market (design/finance/portfolio.md, Evidence).

    `source` is `lab:<report or research note>` or `prior:<ruling>`; `window_end` must precede the
    formation date at use (`EvidenceAfterFormation`).
    """

    signal_id: str
    market: str
    status: EvidenceStatus
    ic_mean: float
    ic_se: float | None = None
    n_months: int | None = None
    horizon_months: int = 1
    window_start: date | None = None
    window_end: date
    source: str

    @model_validator(mode="after")
    def _sourced(self) -> Self:
        if self.status in ("prior", "measured") and not self.source.strip():
            raise ValueError(f"{self.status} evidence needs a source")
        return self


class BlendSpec(_Frozen):
    """How signals are combined: IC-proportional, equal or ridge, shrunk to equal, with a cap on prior-IC weight."""

    weighting: Literal["equal", "ic", "ridge"] = "ic"
    """`ridge` (backtest only) is the ridge Fama-MacBeth blend `(R + lambda I)^-1 IC`; the live node rejects it."""
    ridge_lambda: float = Field(default=1.0, gt=0)
    """Ridge penalty on the score correlation matrix (used only when `weighting == "ridge"`)."""
    shrink_to_equal: float = Field(default=0.25, ge=0, le=1)
    max_prior_weight: float = Field(default=0.4, ge=0, le=1)
    pool_markets: float = Field(default=0.0, ge=0, le=1)
    """Share `p` of each signal's per-market IC replaced by its cross-market mean (0 = no pooling);
    see design/finance/portfolio.md, Signal scores."""


class SignalScores(_Frozen):
    """Per-symbol signal percentiles and the blended composite at one date.

    All per-symbol lists align with `symbols`. `weights_used[market][signal_id]` is the blend
    coefficient `b`. `score` satisfies lensgraph's `DrawScores` (ranked draw), checked structurally.
    """

    effective_date: date
    signals: list[SignalSpec]
    symbols: list[str]
    markets: list[str]
    sectors: list[str | None]
    percentiles: dict[str, list[float | None]]
    groups: dict[str, list[str | None]]
    weights_used: dict[str, dict[str, float]]
    composite: list[float | None]
    evidence: list[SignalEvidence]

    @model_validator(mode="after")
    def _aligned(self) -> Self:
        n = len(self.symbols)
        columns = [
            self.markets,
            self.sectors,
            self.composite,
            *self.percentiles.values(),
            *self.groups.values(),
        ]
        if any(len(c) != n for c in columns):
            raise ValueError("every per-symbol list must have one entry per symbol")
        return self

    def index_of(self, symbol: str) -> int | None:
        """Position of `symbol` in the per-symbol lists, or None when it was not scored."""
        try:
            return self.symbols.index(symbol)
        except ValueError:
            return None

    def score(self, candidate_id: str) -> float | None:
        """Composite score of a candidate; None when unknown or without a composite."""
        i = self.index_of(candidate_id)
        return None if i is None else self.composite[i]


class ExpectedReturns(_Frozen):
    """Monthly expected returns with their provenance (design/finance/portfolio.md, Expected returns).

    `mu` is a monthly decimal return; `contributions[signal_id][i]` is that signal's part of `mu[i]`;
    `coverage` counts the signals that ranked each name; `flags` per symbol are from
    `prior_used`, `no_rank:<signal_id>`, `ic_unmeasured:<signal_id>`.
    `scale` is what `composite` was multiplied by: one cross-sectional dispersion (`mu_scale="dispersion"`), or
    one value per symbol, aligned with `symbols` (`mu_scale="own_vol"`: each name's trailing monthly volatility).
    """

    formation_date: date
    symbols: list[str]
    mu: list[float]
    composite: list[float]
    contributions: dict[str, list[float]]
    scale: float | list[float]
    coverage: list[int]
    flags: dict[str, list[str]]


class CostModel(_Frozen):
    """Trading costs by listing country: buy and sell bps, flat fee per trade (base currency), FX bps.

    `buy_bps["GB"]` includes stamp duty. `source` says where the numbers come from.
    `fractional` maps a listing country to whether orders there may be fractional (sized by value);
    a country absent from the map is whole-share, so the empty default means whole shares
    everywhere (design/finance/portfolio.md, Trade list).
    """

    buy_bps: dict[str, float]
    sell_bps: dict[str, float]
    flat_fee: dict[str, float]
    fx_bps: float = 0.0
    fractional: dict[str, bool] = Field(default_factory=dict)
    source: str


class TurnoverControl(_Frozen):
    """Turnover control of a backtest arm: how far each month's trades go towards the target weights.

    Backtest only; the live trade list does not apply it (design/finance/portfolio.md, Turnover control). The
    defaults trade all the way to the target, which is the live behaviour exactly.
    """

    band: float = Field(default=0.0, ge=0)
    """Rebalance band: a name whose target and drifted weights differ by less than this is not traded (a full exit always is). 0 = off."""
    fraction: float = Field(default=1.0, gt=0, le=1)
    """Partial rebalance: each trade moves this fraction of the way from the drifted weight to the target."""

    @property
    def is_off(self) -> bool:
        """True for the defaults: no band, full moves."""
        return self.band == 0.0 and self.fraction == 1.0


class PortfolioSpec(_Frozen):
    """Everything configurable about one portfolio run: account, constraints, policy, covariance and costs."""

    base_currency: str = "GBP"
    account_value: float = 50_000
    policy: Literal["mean_variance", "top_n_equal"] = "mean_variance"
    max_weight: float = Field(default=0.10, gt=0, le=1)
    """Cap on one name's weight, in (0, 1]."""
    max_names: int = 20
    sector_cap: float | None = 0.25
    region_cap: float | None = Field(default=None, gt=0)
    """Cap on each region's total weight (a name's region is that of its listing country); None = no cap."""
    region_level: Literal["un_region", "un_subregion"] = "un_region"
    """UN M49 level whose labels are the regions: e.g. "Europe" or, at `un_subregion`, "Northern Europe" (GB) vs "Western Europe" (DE)."""
    region_caps: dict[str, float] | None = None
    """Per-region cap by `region_level` label, overriding `region_cap` for that region (values in (0, 1]); a region not listed
    falls back to `region_cap`, or is uncapped when that is None."""
    risk_aversion: float = 1.0
    cov_frequency: Literal["weekly", "daily"] = "weekly"
    cov_window: int = 104
    cov_estimator: Literal["ledoit_wolf", "single_index", "pca"] = "ledoit_wolf"
    """Covariance estimator: Ledoit-Wolf towards a constant-variance target (the live default), towards the single-index
    target, or a PCA factor model. A backtest arm until M13.10 rules (design/finance/portfolio.md, Covariance)."""
    pca_factors: int = Field(default=5, ge=1)
    """Principal factors kept by `cov_estimator="pca"` (capped at the number of names)."""
    mu_scale: Literal["dispersion", "own_vol"] = "dispersion"
    """What multiplies the composite to give `mu`: one cross-sectional dispersion for all names, or each name's own
    trailing monthly volatility (Grinold's form). A backtest arm until M13.10 rules (design/finance/portfolio.md, Expected returns)."""
    dispersion_windows: int = 12
    dispersion_window_sessions: int = 21
    min_trade_value: float = 500.0
    cost: CostModel

    @field_validator("region_caps")
    @classmethod
    def _caps_in_unit_interval(cls, caps: dict[str, float] | None) -> dict[str, float] | None:
        if caps is not None and any(not 0 < c <= 1 for c in caps.values()):
            raise ValueError("region_caps values must be in (0, 1]")
        return caps

    def region_cap_for(self, region: str) -> float | None:
        """The cap on `region`: its `region_caps` entry, else `region_cap` (None = uncapped)."""
        return (self.region_caps or {}).get(region, self.region_cap)


class TargetWeights(_Frozen):
    """A policy's output: long-only weights and cash summing to one; `ex_ante_vol` is annualised."""

    formation_date: date
    policy: str
    weights: dict[str, float]
    cash: float
    solver_status: str | None
    ex_ante_vol: float | None
    binding: list[str]

    @model_validator(mode="after")
    def _sums_to_one(self) -> Self:
        if abs(sum(self.weights.values()) - (1 - self.cash)) > WEIGHT_SUM_TOLERANCE:
            raise ValueError("weights must sum to 1 - cash")
        return self


class Holding(_Frozen):
    """A current position: shares held of one symbol."""

    symbol: str
    shares: float


class Quote(_Frozen):
    """A price for sizing trades: `price` in major units of `currency`, `fx_to_base` converts to the base."""

    symbol: str
    price: float
    currency: str
    fx_to_base: float
    listing_country: str
    as_of: date


class Trade(_Frozen):
    """One order; `value_base` and `cost_base` are in the base currency.

    `shares` is integral unless the listing country is fractional in the `CostModel`.
    """

    symbol: str
    side: Literal["buy", "sell"]
    shares: float
    price: float
    currency: str
    value_base: float
    cost_base: float


class SkippedTrade(_Frozen):
    """A trade not made, with the reason (e.g. below the minimum trade value)."""

    symbol: str
    reason: str


class TradeList(_Frozen):
    """The orders to place, those skipped, their total cost and the turnover they imply."""

    trades: list[Trade]
    skipped: list[SkippedTrade]
    total_cost_base: float
    turnover: float


class ExecutionSpec(_Frozen):
    """How trades become orders: the marketable-limit offset rule (design/finance/portfolio.md, Orders).

    The offset is `range_mult` x the mean daily range over `range_window` sessions, clipped to
    [`min_offset_bps`, `max_offset_bps`]. `expiry` is Day only in v1.
    """

    range_window: int = Field(default=20, ge=2)
    range_mult: float = 0.5
    min_offset_bps: float = Field(default=20, gt=0)
    max_offset_bps: float = 200
    expiry: Literal["day"] = "day"

    @model_validator(mode="after")
    def _bounds_ordered(self) -> Self:
        if self.min_offset_bps > self.max_offset_bps:
            raise ValueError("min_offset_bps must not exceed max_offset_bps")
        return self


class Order(_Frozen):
    """A marketable limit order placed by hand on top of one `Trade` (design/finance/portfolio.md, Orders).

    `level` is in major units of the listing currency; `level_display` and `display_unit` (e.g.
    `GBp`, `USD`) are what the user types into the broker ticket. `close` is the price the trade was
    sized at, `offset_bps` the distance of the level from it. `flags` holds e.g. `no range`.
    """

    symbol: str
    side: Literal["buy", "sell"]
    order_type: Literal["limit"]
    shares: float
    level: float
    level_display: float
    display_unit: str
    expiry: Literal["day"]
    offset_bps: float
    close: float
    as_of: date
    flags: list[str]


class OrderTicket(_Frozen):
    """The monthly order ticket: orders (sells first), the trades behind them and the cash outlook.

    `cash_left_base` is the cash after the trades at their sizing prices; `worst_case_cash_base`
    after every order fills at its limit. `notes` carries the placement order and any shortfall.
    `account_value` is the account size (in the base currency) the trades were sized for, which
    `alpha-nodes orders --account-value` may set apart from the stored portfolio's. `ticket_id`
    (content hash of the inputs), `campaign_id` and `portfolio_id` are set by `build_orders`
    and are empty on a bare `order_ticket` result.
    """

    ticket_id: str = ""
    campaign_id: str = ""
    portfolio_id: str = ""
    account_value: float
    as_of: date
    orders: list[Order]
    skipped: list[SkippedTrade]
    trades: TradeList
    cash_left_base: float
    worst_case_cash_base: float
    notes: list[str]
    execution: ExecutionSpec


class PortfolioResult(_Frozen):
    """The stored outcome of one portfolio run, with its spec, evidence and notes.

    `notes` always carries the survivorship note and one line per prior used.
    """

    portfolio_id: str
    campaign_id: str
    created_at: datetime
    formation_date: date
    spec: PortfolioSpec
    scores_effective_date: date
    expected: ExpectedReturns
    target: TargetWeights
    trades: TradeList
    evidence: list[SignalEvidence]
    notes: list[str]


class PolicyInputs(_Frozen):
    """What a policy reads. `cov_monthly`, `sectors` and `regions` are aligned with `expected.symbols`
    (`regions` holds each name's UN region, None when unknown); `current` maps symbol to current weight."""

    model_config = ConfigDict(frozen=True, extra="forbid", arbitrary_types_allowed=True)

    formation_date: date
    expected: ExpectedReturns
    cov_monthly: np.ndarray
    sectors: list[str | None]
    regions: list[str | None]
    current: dict[str, float]
    spec: PortfolioSpec

    @model_validator(mode="after")
    def _square(self) -> Self:
        n = len(self.expected.symbols)
        if self.cov_monthly.shape != (n, n):
            raise ValueError("cov_monthly must be square and aligned with expected.symbols")
        if len(self.regions) != n:
            raise ValueError("regions must have one entry per expected.symbols")
        return self


class PortfolioPolicy(Protocol):
    """Swappable weighting policy: inputs to target weights (design/finance/portfolio.md, Policies)."""

    name: ClassVar[str]

    def target_weights(self, inputs: PolicyInputs) -> TargetWeights:
        """Return the long-only target weights for one formation date."""
        ...
