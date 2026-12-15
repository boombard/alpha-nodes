"""Shared fixtures of the backtest tests: model builders, a seeded source store and a synthetic two-market panel."""

from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime
from typing import Any

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.backtest.inputs import BacktestPanel
from alpha_nodes.backtest.models import (
    ArmSeries,
    ArmSpec,
    BacktestMarket,
    BacktestReport,
    BacktestSpec,
    BenchmarkSeries,
    CandidateSpec,
    CoverageSummary,
    EvidenceSpec,
    MonthRecord,
    PerformanceRow,
    SymbolInfo,
)
from alpha_nodes.datasets import FX, PRICES, PROFILE
from alpha_nodes.evaluation.models import PanelCoverage, PricePanel
from alpha_nodes.evaluation.synthetic import synthetic_panel
from alpha_nodes.portfolio.build import region_of
from alpha_nodes.portfolio.models import BlendSpec, CostModel, PortfolioSpec, SignalSpec
from lensgraph.sources import FakeClock, PostgresSourceStore, RawResponse, WorkItem
from lensgraph.sources.models import Dataset, FetchOutcome, ProviderCapabilities, RateLimitPolicy
from lensgraph.store.memory import InMemoryBlobStore
from pg_fixtures import open_source_store


@pytest.fixture
def portfolio_spec() -> PortfolioSpec:
    cost = CostModel(
        buy_bps={"GB": 50.0}, sell_bps={"GB": 10.0}, flat_fee={"GB": 5.0}, source="prior:toy"
    )
    return PortfolioSpec(cost=cost)


@pytest.fixture
def spec(portfolio_spec: PortfolioSpec) -> BacktestSpec:
    return BacktestSpec(
        markets=[BacktestMarket(name="GB", calendar_mic="XLON", symbols=["AAA.L", "BBB.L"])],
        history_start=date(2005, 1, 1),
        start=date(2010, 1, 1),
        signals=[SignalSpec(signal_id="mom", source="peer_distribution", field="mom_12_1")],
        min_peers=5,
        evidence=EvidenceSpec(),
        blend=BlendSpec(),
        candidates=CandidateSpec(mode="quota", per_region={"Europe": 24}),
        portfolio=portfolio_spec,
        arms=[
            ArmSpec(name="base"),
            ArmSpec(name="tight", portfolio_overrides={"max_weight": 0.07}),
        ],
    )


def month(formation: date, net: float, **kw) -> MonthRecord:
    base: dict[str, Any] = {
        "formation_date": formation, "weights": {"AAA.L": 0.6}, "previous_weights": {"AAA.L": 0.5, "BBB.L": 0.1},
        "candidates": {"AAA.L": 0.9, "BBB.L": 0.2}, "cash": 0.4, "n_candidates": 2, "buy_turnover": 0.1,
        "sell_turnover": 0.1, "cost": 0.001, "gross_return": net + 0.001, "net_return": net, "binding": ["max_weight"],
        "solver_status": "optimal",
    }  # fmt: skip
    return MonthRecord(**{**base, **kw})


@pytest.fixture
def report(spec: BacktestSpec) -> BacktestReport:
    arm = spec.resolved(spec.arms[0])
    series = ArmSeries(
        arm="base", blend=arm[0], candidates=arm[1], portfolio=arm[2],
        months=[month(date(2010, 1, 29), 0.10), month(date(2010, 2, 26), -0.05)],
    )  # fmt: skip
    return BacktestReport(
        config_name="demo", spec=spec, created_at=datetime(2026, 12, 15, 12, tzinfo=UTC), arms=[series],
        benchmarks=[BenchmarkSeries(name="screen_equal", dates=[date(2010, 1, 29), date(2010, 2, 26)], returns=[0.02, 0.01])],
        rows=[PerformanceRow(
            series="base", versus="screen_equal", months=2, ann_return=0.1, ann_vol=0.2, sharpe=None,
            max_drawdown=-0.05, ann_turnover=1.0, ann_cost=0.01, active_mean=None, active_t=None,
            active_p=None, active_nu=None, holm_p=None, tier=None,
        )],
        symbols={
            "AAA.L": SymbolInfo(listing_country="GB", region="Europe", sector="Energy", currency="GBP", market="GB"),
            "BBB.L": SymbolInfo(listing_country="GB", region="Europe", sector=None, currency="GBP", market="GB"),
        },
        coverage=[CoverageSummary(market="GB", members=2, excluded={"no_prices": 0}, late_starts=0)],
        notes=["survivorship"],
    )  # fmt: skip


GBP_USD = 1.25
"""Known USD per GBP of the synthetic panel's fx (constant), so US base levels are `tr / GBP_USD` in GBP."""


def _market_panel(market: str, suffix: str, seed: int) -> PricePanel:
    """A small synthetic panel of `market` with its symbols renamed `S<i><suffix>`, so markets never share a symbol."""
    base = synthetic_panel(6, 3, seed=seed, sectors=2, drift_dispersion=0.1, listing_spread=0.0)
    names = {c: f"{c}{suffix}" for c in base.tr.columns}
    return base.model_copy(
        update={
            "market": market,
            "tr": base.tr.rename(columns=names),
            "close": base.close.rename(columns=names),
            "sectors": {names[c]: s for c, s in base.sectors.items()},
            "coverage": PanelCoverage(
                market=market, members=6, with_prices=6, exclusions=[], late_start=[], suspect_bars=0
            ),
        }
    )


@pytest.fixture(scope="module")
def synthetic_backtest_panel() -> BacktestPanel:
    """Two markets (GB in GBP, US in USD), six symbols each, base GBP, USD per GBP fixed at `GBP_USD`.

    Built from `evaluation.synthetic` without a store, for the loop and report tests (M13.5-M13.7). Both markets
    share one business-day calendar; `base_tr` is GB's levels as they are and US's divided by `GBP_USD`; `formation`
    is each calendar month's last bar date; `region` is at `un_region` (GB: Europe, US: Americas); sectors come from
    the synthetic panels.
    """
    panels = {"GB": _market_panel("GB", ".L", seed=1), "US": _market_panel("US", "", seed=2)}
    currency = {s: "GBP" if m == "GB" else "USD" for m, p in panels.items() for s in p.tr.columns}
    listing_country = {s: m for m, p in panels.items() for s in p.tr.columns}
    tr = pd.concat([p.tr for p in panels.values()], axis=1)
    rate = pd.Series([1.0 if currency[s] == "GBP" else 1.0 / GBP_USD for s in tr.columns], index=tr.columns)
    index = pd.DatetimeIndex(tr.index)
    return BacktestPanel(
        panels=panels,
        listing_country=listing_country,
        region={s: region_of(c) for s, c in listing_country.items()},
        sector={s: x for p in panels.values() for s, x in p.sectors.items()},
        currency=currency,
        base_tr=tr * rate,
        formation=pd.DatetimeIndex(tr.groupby([index.year, index.month]).tail(1).index),
        coverage={m: p.coverage for m, p in panels.items()},
    )


class SeededFeed:
    """Serves `prices`, `profile` and `fx` frames given up front (per symbol / currency); records every fetch."""

    name = "seeded"
    library_version = "1"
    capabilities = ProviderCapabilities(
        datasets=frozenset({"prices", "profile", "fx"}),
        max_batch=10,
        rate_limit=RateLimitPolicy(concurrency=1, per_second=1000, burst=1000),
    )

    def __init__(self) -> None:
        self.prices: dict[str, pd.DataFrame] = {}
        self.profiles: dict[str, dict[str, Any]] = {}
        self.fx: dict[str, pd.DataFrame] = {}
        self.fetched: list[tuple[str, str]] = []

    def normaliser_version(self, dataset: str) -> str:
        return "1"

    def fetch(self, dataset: Dataset, items: list[WorkItem]) -> list[FetchOutcome]:
        out = []
        for item in items:
            self.fetched.append((item.dataset, item.entity))
            out.append(self._one(item))
        return out

    def _one(self, item: WorkItem) -> FetchOutcome:
        if item.dataset == "profile":
            if item.entity not in self.profiles:
                return FetchOutcome(item=item, kind="empty")
            base = {
                "name": item.entity, "isin": None, "exchange": "XLON", "country": "GB",
                "trading_currency": "GBP", "reporting_currency": "GBP", "sector": "Energy",
                "industry": None, "shares_outstanding": 1e6, "listing_date": pd.NaT,
                "business_summary": None, "primary_listing": None,
            }  # fmt: skip
            payload = pd.DataFrame([{**base, **self.profiles[item.entity]}])
            return FetchOutcome(item=item, kind="ok", payload=payload)
        source = (self.prices if item.dataset == "prices" else self.fx).get(item.entity)
        if source is None or item.interval is None:
            return FetchOutcome(item=item, kind="empty")
        iv = item.interval
        frame = source[(source["date"] >= pd.Timestamp(iv.start)) & (source["date"] <= pd.Timestamp(iv.end))]
        if frame.empty:
            return FetchOutcome(item=item, kind="empty")
        return FetchOutcome(item=item, kind="ok", payload=frame, settled_through=iv.end)

    def normalise(self, dataset: Dataset, raw: RawResponse, payload: Any) -> pd.DataFrame:
        frame = pd.DataFrame(payload).copy().reset_index(drop=True)
        frame["repairs"] = [[] for _ in range(len(frame))]
        if "quality" not in frame:
            frame["quality"] = "ok"
        frame["quality_reasons"] = [[] for _ in range(len(frame))]
        return frame


STORE_TODAY = datetime(2025, 12, 15, 12, tzinfo=UTC)
DAYS = pd.bdate_range("2025-01-02", "2025-12-12")  # the seeded bars; December is incomplete


def usd_per_gbp(days: pd.DatetimeIndex) -> pd.Series:
    """The seeded GBP rate (USD per pound) on each of `days`, known per date."""
    return pd.Series(1.20 + 0.0005 * days.day_of_year.to_numpy(), index=days)


def bars(closes: np.ndarray, currency: str = "GBP") -> pd.DataFrame:
    """Daily bars on `DAYS` closing at `closes`, quoted in `currency` (e.g. "GBp" for pence)."""
    return pd.DataFrame(
        {
            "date": DAYS, "open": closes, "high": closes, "low": closes, "close": closes,
            "volume": pd.array([1000] * len(DAYS), dtype="Int64"), "dividends": 0.0, "split_ratio": 1.0,
            "currency": currency,
        }
    )  # fmt: skip


def growth(rate: float) -> np.ndarray:
    """A close path `100 * (1 + rate) ** k` over `DAYS`."""
    return 100.0 * (1.0 + rate) ** np.arange(len(DAYS))


@pytest.fixture(scope="module")
def seeded(pg_session_dsn_factory: Callable[[], str]) -> Iterator[tuple[PostgresSourceStore, SeededFeed]]:
    """A module-wide source store (clock `STORE_TODAY`) over a feed holding AAA.L (GBP bars), PEN.L (the same path in
    pence), USA (USD bars; profile US on XNYS), EUR (EUR bars, no EUR rate) and the GBP rate path `usd_per_gbp`.
    Tests only read it (they may add stored data, never change what the feed serves)."""
    feed = SeededFeed()
    feed.prices["AAA.L"] = bars(growth(0.001))
    feed.prices["PEN.L"] = bars(growth(0.001) * 100, "GBp")
    feed.prices["USA"] = bars(growth(0.0005), "USD")
    feed.prices["EUR"] = bars(growth(0.0003), "EUR")
    feed.profiles.update(
        {
            "AAA.L": {"sector": "Energy"},
            "PEN.L": {"sector": "Utilities"},
            "USA": {
                "country": "US", "exchange": "XNYS", "trading_currency": "USD",
                "sector": "Information Technology",
            },
            "EUR": {"country": "DE", "trading_currency": "EUR"},
        }
    )  # fmt: skip
    days = pd.date_range("2024-12-01", "2025-12-31", freq="D")
    feed.fx["GBP"] = pd.DataFrame({"date": days, "usd_per_unit": usd_per_gbp(days).to_numpy()})
    store = open_source_store(
        pg_session_dsn_factory(),
        InMemoryBlobStore(),
        {"prices": PRICES, "profile": PROFILE, "fx": FX},
        {d: [feed] for d in ("prices", "profile", "fx")},
        clock=FakeClock(STORE_TODAY),
    )
    yield store, feed
    store.close()
