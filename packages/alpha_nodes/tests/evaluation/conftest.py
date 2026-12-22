"""Fixtures of the signal-lab tests: a toy panel, a lab spec and a fake price feed."""

from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.datasets import FUNDAMENTALS, FX, LISTINGS, PRICES, PROFILE, FundamentalsSchema
from alpha_nodes.evaluation.models import LabSpec, PanelCoverage, PricePanel
from lensgraph.sources import FakeClock, PostgresSourceStore, RawResponse, WorkItem
from lensgraph.sources.models import Dataset, FetchOutcome, ProviderCapabilities, RateLimitPolicy
from lensgraph.store.memory import InMemoryBlobStore
from pg_fixtures import open_source_store

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)

TOY_SECTORS = {
    "A": "Energy", "B": "Energy", "C": "Utilities", "D": "Utilities", "E": "Financials",
    "F": "Financials",
}  # fmt: skip
"""Toy symbols and their sectors; two per sector."""

TOY_DAILY_GROWTH = {"A": 0.0010, "B": 0.0004, "C": 0.0, "D": -0.0002, "E": 0.0006, "F": 0.0002}
"""Per-business-day growth of each toy symbol: `tr = 100 * (1 + g) ** k`, hand-checkable."""

TOY_LATE_SYMBOL = "E"  # first bar on TOY_LATE_START
# More than bar_tolerance_days (7) after lab_spec.formation_start (2021-01-01), so E is genuinely late.
TOY_LATE_START = pd.Timestamp("2021-03-01")
TOY_GAP_SYMBOL = "B"  # no bars between TOY_GAP[0] and TOY_GAP[1], inclusive
TOY_GAP = (pd.Timestamp("2021-06-01"), pd.Timestamp("2021-06-30"))


@pytest.fixture
def toy_panel() -> PricePanel:
    """Six symbols, three sectors, business days 2020-01-01..2022-12-30 (782 bars).

    Symbol s on the k-th bar has `tr = 100 * (1 + TOY_DAILY_GROWTH[s]) ** k`; E is listed late
    and B has a one-month gap (NaN). `close` equals `tr`. Formation dates are month-end bars.
    """
    index = pd.bdate_range("2020-01-01", "2022-12-30")
    k = np.arange(len(index))
    tr = pd.DataFrame({s: 100.0 * (1.0 + g) ** k for s, g in TOY_DAILY_GROWTH.items()}, index=index)
    tr.loc[tr.index < TOY_LATE_START, TOY_LATE_SYMBOL] = np.nan
    tr.loc[TOY_GAP[0] : TOY_GAP[1], TOY_GAP_SYMBOL] = np.nan
    formation = pd.DatetimeIndex(tr.groupby([index.year, index.month]).tail(1).index)
    return PricePanel(
        market="TOY",
        tr=tr,
        close=tr.copy(),
        sectors=dict(TOY_SECTORS),
        formation=formation,
        coverage=PanelCoverage(
            market="TOY",
            members=6,
            with_prices=6,
            exclusions=[],
            late_start=[TOY_LATE_SYMBOL],
            suspect_bars=0,
        ),
    )


@pytest.fixture
def lab_spec() -> LabSpec:
    """One market of pinned symbols, two signals, horizons 1 and 3 months."""
    return LabSpec.model_validate(
        {
            "markets": [
                {
                    "name": "TOY",
                    "calendar_mic": "XNYS",
                    "symbols": list(TOY_SECTORS),
                    "cost": {"buy_bps": 5, "sell_bps": 5},
                }
            ],
            "signals": ["mom_12_1", "rev_1m"],
            "horizons": [1, 3],
            "history_start": date(2020, 1, 1),
            "formation_start": date(2021, 1, 1),
            "min_names": 2,
            "min_group": 2,
        }
    )


class PriceFeed:
    """A non-yfinance provider serving `listings`, `profile`, `fx`, `fundamentals` and `prices` from dicts.

    Prices are a seeded random walk per symbol from its listing date (`listed`) to the clock's
    today, sliced to the requested interval. Switches, per symbol: `no_bars` answers `empty`,
    `errors` answers `error` for prices and `fundamentals_errors` for fundamentals. `fundamentals` maps a symbol to row dicts (column
    overrides on an all-missing GBP annual row); `fetched` records every (dataset, entity) asked for.
    """

    name = "pricefeed"
    library_version = "fake-1"
    capabilities = ProviderCapabilities(
        datasets=frozenset({"listings", "profile", "fx", "fundamentals", "prices"}),
        max_batch=10,
        rate_limit=RateLimitPolicy(concurrency=1, per_second=1000, burst=1000),
    )

    def __init__(
        self,
        listed: dict[str, date],
        today: date,
        listings: dict[str, list[dict[str, Any]]] | None = None,
        profiles: dict[str, dict[str, Any]] | None = None,
        fx: dict[str, float] | None = None,
        fundamentals: dict[str, list[dict[str, Any]]] | None = None,
    ) -> None:
        self.listed, self.today = listed, today
        self.listings, self.profiles, self.fx = listings or {}, profiles or {}, fx or {}
        self.fundamentals = fundamentals or {}
        self.no_bars: set[str] = set()
        self.errors: set[str] = set()
        self.fundamentals_errors: set[str] = set()
        self.fetched: list[tuple[str, str]] = []

    def normaliser_version(self, dataset: str) -> str:
        return "1"

    def _walk(self, symbol: str) -> pd.DataFrame:
        days = pd.bdate_range(self.listed[symbol], self.today)
        rng = np.random.default_rng(sum(map(ord, symbol)))
        close = 100.0 * np.exp(np.cumsum(rng.normal(0.0002, 0.01, len(days))))
        return pd.DataFrame(
            {"date": days, "open": close, "high": close * 1.01, "low": close * 0.99,
             "close": close, "volume": pd.array([1000] * len(days), dtype="Int64"),
             "dividends": 0.0, "split_ratio": 1.0, "currency": "GBP"}
        )  # fmt: skip

    def fetch(self, dataset: Dataset, items: list[WorkItem]) -> list[FetchOutcome]:
        out = []
        for item in items:
            self.fetched.append((item.dataset, item.entity))
            out.append(self._fetch_one(item))
        return out

    def _fetch_one(self, item: WorkItem) -> FetchOutcome:
        entity, iv = item.entity, item.interval
        if item.dataset == "prices":
            if entity in self.errors:
                return FetchOutcome(item=item, kind="error", message="boom")
            if entity in self.no_bars or entity not in self.listed or iv is None:
                return FetchOutcome(item=item, kind="empty")
            frame = self._walk(entity)
            frame = frame[
                (frame["date"] >= pd.Timestamp(iv.start)) & (frame["date"] <= pd.Timestamp(iv.end))
            ]
            if frame.empty:
                return FetchOutcome(item=item, kind="empty")
            return FetchOutcome(item=item, kind="ok", payload=frame, settled_through=iv.end)
        if item.dataset == "fundamentals":
            if entity in self.fundamentals_errors:
                return FetchOutcome(item=item, kind="error", message="boom")
            if entity not in self.fundamentals:
                return FetchOutcome(item=item, kind="empty")
            items = [c for c in FundamentalsSchema.to_schema().columns if c not in ("period_type", "period_end", "filed_at", "currency")]
            base = {"period_type": "annual", "currency": "GBP", "filed_at": pd.NaT, **dict.fromkeys(items, float("nan"))}
            frame = pd.DataFrame([{**base, **row} for row in self.fundamentals[entity]])
            for col in ("period_end", "filed_at"):
                frame[col] = pd.to_datetime(frame[col])
            return FetchOutcome(item=item, kind="ok", payload=frame)
        if item.dataset == "listings" and entity in self.listings:
            return FetchOutcome(item=item, kind="ok", payload=pd.DataFrame(self.listings[entity]))
        if item.dataset == "profile" and entity in self.profiles:
            base = {
                "name": entity, "isin": None, "exchange": "XLON", "country": "GB",
                "trading_currency": "GBP", "reporting_currency": "GBP", "sector": "Energy",
                "industry": None, "shares_outstanding": 1e6, "listing_date": pd.NaT,
                "business_summary": None, "primary_listing": None,
            }  # fmt: skip
            return FetchOutcome(
                item=item, kind="ok", payload=pd.DataFrame([{**base, **self.profiles[entity]}])
            )
        if item.dataset == "fx" and entity in self.fx and iv is not None:
            days = pd.date_range(iv.start, iv.end, freq="D")
            payload = pd.DataFrame({"date": days, "usd_per_unit": self.fx[entity]})
            return FetchOutcome(item=item, kind="ok", payload=payload, settled_through=iv.end)
        return FetchOutcome(item=item, kind="empty")

    def normalise(self, dataset: Dataset, raw: RawResponse, payload: Any) -> pd.DataFrame:
        frame = pd.DataFrame(payload).copy()
        frame["repairs"] = [[] for _ in range(len(frame))]
        frame["quality"] = "ok"
        frame["quality_reasons"] = [[] for _ in range(len(frame))]
        return frame


@pytest.fixture
def price_feed(tmp_path: Path, pg_dsn) -> Iterator[tuple[PostgresSourceStore, PriceFeed]]:
    """A `PostgresSourceStore` over a `PriceFeed` on a `FakeClock` (today 2026-11-30).

    Symbols AAA.L (listed 2025-01-02), BBB.L (2025-06-02) and CCC.L (listed, no bars).
    """
    feed = PriceFeed(
        {"AAA.L": date(2025, 1, 2), "BBB.L": date(2025, 6, 2)},
        NOW.date(),
        profiles={"AAA.L": {}, "BBB.L": {"sector": "Utilities"}},
        fx={"GBP": 1.25},
    )
    feed.no_bars.add("CCC.L")
    feed.listed["CCC.L"] = date(2025, 1, 2)
    store = open_source_store(
        pg_dsn,
        InMemoryBlobStore(),
        {"listings": LISTINGS, "profile": PROFILE, "fx": FX, "fundamentals": FUNDAMENTALS, "prices": PRICES},
        {d: [feed] for d in ("listings", "profile", "fx", "fundamentals", "prices")},
        clock=FakeClock(NOW),
    )
    yield store, feed
    store.close()
