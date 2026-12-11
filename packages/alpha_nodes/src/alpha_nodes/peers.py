"""Peer-ranking contracts: the stored peer distribution and the blinded results derived from it.

See documentation/design/finance/lenses.md, Peer ranking (M10) and Fundamental peer ranking (M15).
Models, the shared names of the fundamental peer ranking and two tiny helpers; the kernels, the
shared peer nodes and the rank, risk and market-state nodes build on them.
"""

from collections.abc import Mapping
from datetime import date
from types import MappingProxyType
from typing import Annotated, Final, Literal, Self

import pandas as pd
from lensgraph.units import COUNT, FRACTION, FRACTION_PER_YEAR, NUMBER
from pydantic import BaseModel, ConfigDict, Field, model_validator

PeerField = Literal["mom_12_1", "mom_6_1", "rev_1m", "season_1y", "vol_252", "max_dd_756"]
"""A ranked field; names equal the signal lab's `SignalName`s so lab and lens path stay comparable."""

PEER_FIELDS: tuple[PeerField, ...] = ("mom_12_1", "mom_6_1", "rev_1m", "season_1y", "vol_252", "max_dd_756")
POOL_KEY: Final = "pool"  # `PeerDistribution.groups` key of the pool of every screen member
MIN_PEERS_DEFAULT: Final = 30  # fewer peers with a value than this: fall back to the pool

FundamentalPeerField = Literal[
    "op_margin_mean", "op_margin_min", "roic_pretax_mean", "roe_mean", "capex_to_revenue_mean",
    "fcf_conversion", "revenue_cagr_3y", "earnings_yield", "owner_earnings_yield", "debt_to_equity",
]  # fmt: skip
"""A ranked fundamentals field; see design/finance/lenses.md, Fundamental peer ranking (M15)."""

FUNDAMENTAL_PEER_FIELDS: tuple[FundamentalPeerField, ...] = (
    "op_margin_mean", "op_margin_min", "roic_pretax_mean", "roe_mean", "capex_to_revenue_mean",
    "fcf_conversion", "revenue_cagr_3y", "earnings_yield", "owner_earnings_yield", "debt_to_equity",
)  # fmt: skip
FUNDAMENTAL_FIELD_SOURCES: Final[Mapping[FundamentalPeerField, str]] = MappingProxyType({
    "op_margin_mean": "profitability",
    "op_margin_min": "capital_returns",
    "roic_pretax_mean": "capital_returns",
    "roe_mean": "profitability",
    "capex_to_revenue_mean": "capital_returns",
    "fcf_conversion": "cash_generation",
    "revenue_cagr_3y": "fundamental_trend",
    "earnings_yield": "valuation",
    "owner_earnings_yield": "valuation",
    "debt_to_equity": "balance_sheet",
})  # field -> name of the calc node it comes from
PERIOD_AGE_FIELD: Final = "period_age_days"  # carried per peer in the distribution, never ranked
MAX_PEER_PERIOD_AGE_MONTHS: Final = 18  # a peer whose latest period is older is excluded
SECTOR_REGION_GROUPING: Final = "sector_region"  # `PeerDistribution.grouping` of the fundamentals node
SCREEN_WIDE: Final = "screen"  # the area of the whole-screen sector group, e.g. "Industrials@screen"


def sector_group_key(sector: str, area: str) -> str:
    """Group key of a sector within an area (a UN region or `SCREEN_WIDE`), e.g. "Industrials@Europe"."""
    return f"{sector}@{area}"


def period_older_than(period_end: date, day: date, months: int) -> bool:
    """Whether a period ending `period_end` is more than `months` months old on `day`.

    The same month arithmetic as `valuation_on`'s staleness check; exactly `months` old is not older.
    """
    return pd.Timestamp(period_end) + pd.DateOffset(months=months) < pd.Timestamp(day)


class _Frozen(BaseModel):
    """Base of the peer models: immutable, unknown fields rejected."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class PeerGroup(_Frozen):
    """One peer group's field values per symbol and its equal-weight total-return index.

    `values[f][i]` belongs to `symbols[i]`; None means no full window for that field. Fields are
    keyed by name (`str`), so a non-price field set reuses the model. The index (survivors only)
    feeds the M11 market state; it is optional, and empty lists mean no index was built. `index_counts` (empty when absent)
    says how many members had a bar on each index date.
    """

    key: str  # group key: a listing country (ISO alpha-2), `sector_group_key` (sector@area), or POOL_KEY
    symbols: list[str]  # sorted, unique
    values: dict[str, list[float | None]]
    index_dates: list[date] = []  # ascending
    index_levels: list[float] = []  # same length as index_dates; first level 1.0
    index_counts: list[int] = []  # members with a bar on each index date; same length as index_dates

    @model_validator(mode="after")
    def _check_lengths(self) -> Self:
        """Every value list matches `symbols`; the index lists match each other."""
        for f, vals in self.values.items():
            if len(vals) != len(self.symbols):
                raise ValueError(f"values[{f}] has {len(vals)} entries for {len(self.symbols)} symbols")
        if len(self.index_dates) != len(self.index_levels):
            raise ValueError("index_dates and index_levels differ in length")
        if self.index_counts and len(self.index_counts) != len(self.index_dates):
            raise ValueError("index_counts and index_dates differ in length")
        return self


class PeerDistribution(_Frozen):
    """Output of the shared-scope `peer_distribution` node: every peer group at one date."""

    effective_date: date  # ctx.as_of, else the store clock's today
    screen: str  # human label of the peer screen (countries, floors, broker)
    min_peers: int = Field(ge=2)
    groups: dict[str, PeerGroup]  # one per group key of the grouping rule (e.g. listing country), plus POOL_KEY
    fields: list[str]  # the fields every group's `values` carries
    grouping: str  # name of the grouping rule that built the group keys (e.g. "listing_country")
    excluded: dict[str, str] = {}  # symbol -> reason (no prices, fetch error)


class PeerRankResult(_Frozen):
    """A candidate's rank on one field among its peers; blinded (no dates, names or tickers).

    Attributes:
        percentile: `(r - 1) / (n - 1)` among peers plus the candidate; None when not ranked.
        quartile: `bucket_of(percentile, 4) + 1`, 4 = top.
        peer_count: peers with a value, the candidate excluded.
        peer_set: listing country code, `sector_group_key`, POOL_KEY, or "none".
        note: why percentile is None, or the fallback reason.
    """

    field: str  # a ranked field name: `PEER_FIELDS` (price) or `FUNDAMENTAL_PEER_FIELDS`
    percentile: Annotated[float | None, FRACTION] = Field(ge=0, le=1)
    quartile: Annotated[int | None, NUMBER] = Field(ge=1, le=4)
    peer_count: Annotated[int, COUNT] = Field(ge=0)
    peer_set: str
    fallback: bool
    note: str | None = None


class RiskProfileResult(_Frozen):
    """Volatility and drawdown peer percentiles and a level; no dates.

    `drawdown_pct` is `1 - percentile` of max drawdown, so higher means a deeper drawdown than peers. `level` is the tercile of the larger of the two: `< 1/3` low, `<= 2/3` mid,
    else high; None if both are None.
    """

    volatility_pct: Annotated[float | None, FRACTION] = Field(ge=0, le=1)
    drawdown_pct: Annotated[float | None, FRACTION] = Field(ge=0, le=1)
    level: Literal["low", "mid", "high"] | None
    peer_count: Annotated[int, COUNT] = Field(ge=0)
    peer_set: str
    fallback: bool


class MarketStateResult(_Frozen):
    """State of the candidate's peer-group index, for the M11 lens; no dates.

    Attributes:
        constituents: group symbols contributing to the index on its last date.
        market_return_12m: index level now over 252 bars ago, minus 1.
        market_return_24m: the same over 504 bars.
        market_vol_126: realised volatility of the last 126 daily index log returns.
        market_vol_756: the same over 756 returns.
        market_pct_above_ma: level over its 200-bar simple average, minus 1.
        crash_conditions: 24m return below zero and 126-return volatility above the 756 one;
            None if any input is None.
    """

    peer_set: str
    constituents: Annotated[int, COUNT] = Field(ge=0)
    market_return_12m: Annotated[float | None, FRACTION]
    market_return_24m: Annotated[float | None, FRACTION]
    market_vol_126: Annotated[float | None, FRACTION_PER_YEAR]
    market_vol_756: Annotated[float | None, FRACTION_PER_YEAR]
    market_pct_above_ma: Annotated[float | None, FRACTION]
    crash_conditions: bool | None
