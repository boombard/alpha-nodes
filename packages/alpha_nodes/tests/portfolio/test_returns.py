"""Tests of the base-currency returns loader, on a store over a fake price/fx provider (no network)."""

from collections.abc import Callable, Iterator, Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, cast

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.datasets import FX, PRICES
from alpha_nodes.portfolio.returns import load_levels, load_returns
from lensgraph.sources import FakeClock, PostgresSourceStore, RawResponse, WorkItem
from lensgraph.sources.models import Dataset, FetchOutcome, ProviderCapabilities, RateLimitPolicy
from lensgraph.store.memory import InMemoryBlobStore
from pg_fixtures import open_source_store

END = date(2026, 3, 27)  # a Friday
DAYS = pd.bdate_range("2026-01-05", END)  # 13 full weeks, Monday to Friday
FRIDAYS = DAYS[DAYS.day_of_week == 4]


def day(i: int) -> pd.Timestamp:
    """The i-th business day of the test window."""
    return cast(pd.Timestamp, DAYS[i])


def friday(i: int) -> pd.Timestamp:
    """The i-th Friday of the test window."""
    return cast(pd.Timestamp, FRIDAYS[i])


class SeededFeed:
    """Serves `prices` (per symbol) and `fx` (per currency) frames given up front; records what is fetched."""

    name = "seeded"
    library_version = "1"
    capabilities = ProviderCapabilities(
        datasets=frozenset({"prices", "fx"}),
        max_batch=10,
        rate_limit=RateLimitPolicy(concurrency=1, per_second=1000, burst=1000),
    )

    def __init__(self) -> None:
        self.prices: dict[str, pd.DataFrame] = {}
        self.fx: dict[str, pd.DataFrame] = {}
        self.fetched: list[tuple[str, str]] = []
        self.errors: set[str] = set()

    def normaliser_version(self, dataset: str) -> str:
        return "1"

    def fetch(self, dataset: Dataset, items: list[WorkItem]) -> list[FetchOutcome]:
        out = []
        for item in items:
            self.fetched.append((item.dataset, item.entity))
            if item.entity in self.errors:
                out.append(FetchOutcome(item=item, kind="error", message="boom"))
                continue
            source = (self.prices if item.dataset == "prices" else self.fx).get(item.entity)
            if source is None or item.interval is None:
                out.append(FetchOutcome(item=item, kind="empty"))
                continue
            iv = item.interval
            frame = source[
                (source["date"] >= pd.Timestamp(iv.start))
                & (source["date"] <= pd.Timestamp(iv.end))
            ]
            if frame.empty:
                out.append(FetchOutcome(item=item, kind="empty"))
            else:
                out.append(
                    FetchOutcome(item=item, kind="ok", payload=frame, settled_through=iv.end)
                )
        return out

    def normalise(self, dataset: Dataset, raw: RawResponse, payload: Any) -> pd.DataFrame:
        frame = pd.DataFrame(payload).copy().reset_index(drop=True)
        frame["repairs"] = [[] for _ in range(len(frame))]
        if "quality" not in frame:
            frame["quality"] = "ok"
        frame["quality_reasons"] = [[] for _ in range(len(frame))]
        return frame


Setup = tuple[PostgresSourceStore, SeededFeed]


@pytest.fixture
def seeded(tmp_path: Path, pg_dsn) -> Iterator[Setup]:
    feed = SeededFeed()
    store = open_source_store(
        pg_dsn,
        InMemoryBlobStore(),
        {"fx": FX, "prices": PRICES},
        {d: [feed] for d in ("fx", "prices")},
        clock=FakeClock(datetime(2026, 3, 28, 12, tzinfo=UTC)),
    )
    yield store, feed
    store.close()


def bars(
    days: pd.DatetimeIndex,
    close: Callable[[int], float] | np.ndarray,
    ccy: str = "GBP",
    suspect: Sequence[pd.Timestamp] = (),
    rejected: Sequence[pd.Timestamp] = (),
) -> pd.DataFrame:
    """Daily bars on `days`; `close` is an array or a function of the bar number; the given days get that quality flag."""
    closes = (
        np.asarray(close)
        if isinstance(close, np.ndarray)
        else np.array([close(i) for i in range(len(days))])
    )
    return pd.DataFrame(
        {
            "date": days, "open": closes, "high": closes, "low": closes, "close": closes,
            "volume": pd.array([1000] * len(days), dtype="Int64"), "dividends": 0.0, "split_ratio": 1.0,
            "currency": ccy, "quality": ["suspect" if d in suspect else "rejected" if d in rejected else "ok" for d in days],
        }
    )  # fmt: skip


def rates(ccy: str, usd_per_unit: Callable[[pd.Timestamp], float]) -> pd.DataFrame:
    days = pd.date_range("2025-12-01", END, freq="D")
    return pd.DataFrame({"date": days, "usd_per_unit": [usd_per_unit(d) for d in days]})


def growing(i: int) -> float:
    return 100.0 * 1.001**i


async def weekly(store: PostgresSourceStore, symbols: list[str], base: str = "GBP", **kw: Any):
    kwargs: dict[str, Any] = {
        "end": END,
        "periods": 10,
        "frequency": "weekly",
        "base_currency": base,
        "min_obs": 5,
    }
    return await load_returns(store, symbols, **(kwargs | kw))


async def test_weekly_returns_from_week_end_bars(seeded: Setup) -> None:
    store, feed = seeded
    feed.prices["A"] = bars(DAYS, growing)
    matrix = await weekly(store, ["A"])
    closes = pd.Series(growing_values(), index=DAYS)
    expected = closes.loc[FRIDAYS].pct_change().dropna().iloc[-10:]
    assert list(matrix.returns.index) == list(FRIDAYS[-10:])
    np.testing.assert_allclose(matrix.returns["A"].to_numpy(), expected.to_numpy())
    assert matrix.excluded == {} and matrix.suspect_masked == 0 and matrix.frequency == "weekly"


def growing_values() -> np.ndarray:
    return np.array([growing(i) for i in range(len(DAYS))])


async def test_suspect_bar_masks_both_adjacent_returns(seeded: Setup) -> None:
    store, feed = seeded
    suspect_friday = friday(6)
    feed.prices["A"] = bars(DAYS, growing, suspect=[suspect_friday])
    matrix = await weekly(store, ["A"], min_obs=5)
    nan_dates = list(matrix.returns.index[matrix.returns["A"].isna().to_numpy()])
    assert nan_dates == [suspect_friday, friday(7)]
    assert matrix.suspect_masked == 2


async def test_rejected_rows_never_used(seeded: Setup) -> None:
    store, feed = seeded
    values = growing_values()
    clean = bars(DAYS, values)
    spiked = values.copy()
    spiked[DAYS.get_loc(friday(6))] = 100_000.0
    feed.prices["A"] = bars(DAYS, spiked, rejected=[friday(6)])
    feed.prices["B"] = clean
    matrix = await weekly(store, ["A", "B"])
    assert (
        np.nanmax(np.abs(matrix.returns["A"].to_numpy())) < 0.05
    )  # the spike would be a +100000x return
    assert matrix.suspect_masked == 0
    assert matrix.returns["A"].notna().to_numpy().all()


async def test_fx_conversion_to_gbp(seeded: Setup) -> None:
    store, feed = seeded
    feed.prices["U"] = bars(DAYS, lambda i: 50.0, ccy="USD")  # local return 0 every week
    switch = friday(-3)
    feed.fx["GBP"] = rates("GBP", lambda d: 1.25 if d < switch else 1.30)
    matrix = await weekly(store, ["U"], base="GBP")
    fx_return = 1.25 / 1.30 - 1.0  # base value of one USD: 1/1.25 -> 1/1.30
    returns = matrix.returns["U"]
    assert returns.iloc[-3] == pytest.approx(fx_return)
    assert np.delete(returns.to_numpy(), len(returns) - 3) == pytest.approx(0.0, abs=1e-12)


async def test_gbp_minor_unit_listing_same_as_major(seeded: Setup) -> None:
    store, feed = seeded
    values = growing_values()
    feed.prices["PENCE"] = bars(DAYS, values * 100, ccy="GBp")
    feed.prices["POUNDS"] = bars(DAYS, values, ccy="GBP")
    feed.fx["GBP"] = rates("GBP", lambda d: 1.25 + 0.0001 * d.day_of_year)
    matrix = await weekly(store, ["PENCE", "POUNDS"], base="USD")
    np.testing.assert_allclose(matrix.returns["PENCE"], matrix.returns["POUNDS"])
    assert matrix.excluded == {}


async def test_short_history_excluded_with_reason(seeded: Setup) -> None:
    store, feed = seeded
    feed.prices["A"] = bars(DAYS, growing)
    recent = DAYS[-15:]  # three weeks of bars: two returns
    feed.prices["NEW"] = bars(recent, lambda i: 10.0 + i)
    matrix = await weekly(store, ["A", "NEW", "GONE"], min_obs=5)
    assert list(matrix.returns.columns) == ["A"]
    assert matrix.excluded["NEW"].startswith("short history")
    assert "2 returns < 5" in matrix.excluded["NEW"]
    assert matrix.excluded["GONE"] == "no bars"


async def test_complete_fills_holiday_only(seeded: Setup) -> None:
    store, feed = seeded
    feed.prices["A"] = bars(DAYS, growing)
    closed_week = friday(5)
    open_days = DAYS[(DAYS < closed_week - pd.Timedelta(days=4)) | (DAYS > closed_week)]
    feed.prices["B"] = bars(open_days, lambda i: 20.0 * 1.001**i)  # whole week closed
    suspect_friday = friday(7)
    feed.prices["C"] = bars(DAYS, growing, suspect=[suspect_friday])
    matrix = await weekly(store, ["A", "B", "C"], min_obs=5)
    assert np.isnan(matrix.returns.loc[closed_week, "B"])
    assert matrix.holiday_filled == 1
    assert matrix.suspect_masked == 2
    complete = matrix.complete()
    assert list(complete.columns) == ["A", "B"]  # C keeps its masked NaN, so it is dropped
    assert complete.loc[closed_week, "B"] == 0.0
    assert complete.notna().to_numpy().all()
    assert complete["B"].iloc[0] != 0.0


async def test_closure_at_window_edge_is_not_filled(seeded: Setup) -> None:
    store, feed = seeded
    feed.prices["A"] = bars(DAYS, growing)
    feed.prices["B"] = bars(
        DAYS[DAYS < friday(-1) - pd.Timedelta(days=4)], growing
    )  # no bar in the last week
    matrix = await weekly(store, ["A", "B"], min_obs=5)
    assert matrix.holiday_filled == 0
    assert list(matrix.complete().columns) == ["A"]


async def test_offline_never_fetches(seeded: Setup) -> None:
    store, feed = seeded
    feed.prices["A"] = bars(DAYS, growing)
    offline = await weekly(store, ["A"], offline=True)
    assert feed.fetched == []
    assert offline.excluded == {"A": "not stored (offline)"}
    online = await weekly(store, ["A"])
    feed.fetched.clear()
    again = await weekly(store, ["A"], offline=True)
    levels, excluded = await load_levels(
        store, ["A", "Z"], end=END, sessions=10, base_currency="GBP", offline=True
    )
    assert feed.fetched == []
    pd.testing.assert_frame_equal(again.returns, online.returns)
    assert list(levels.columns) == ["A"] and excluded == {"Z": "not stored (offline)"}


async def test_load_levels_union_calendar(seeded: Setup) -> None:
    store, feed = seeded
    suspect_day = day(-4)
    feed.prices["A"] = bars(DAYS, growing)
    feed.prices["B"] = bars(DAYS.delete(-2), lambda i: 10.0 * 1.002**i, suspect=[suspect_day])
    feed.prices["U"] = bars(DAYS, lambda i: 30.0, ccy="USD")
    feed.fx["GBP"] = rates("GBP", lambda d: 1.25)
    levels, excluded = await load_levels(
        store, ["A", "B", "U"], end=END, sessions=8, base_currency="GBP"
    )
    assert excluded == {}
    assert list(levels.index) == list(DAYS[-8:])
    assert np.isnan(levels.loc[day(-2), "B"]) and levels["A"].notna().to_numpy().all()
    assert np.isnan(levels.loc[suspect_day, "B"])
    assert levels["U"].iloc[-1] == pytest.approx(levels["U"].iloc[0])  # local level flat, fx flat
    ratio = levels["U"] / levels["A"]
    assert ratio.iloc[0] != pytest.approx(1.0)  # a USD level is converted to GBP, not left alone
    assert levels["A"].iloc[-1] / levels["A"].iloc[0] == pytest.approx(
        growing(len(DAYS) - 1) / growing(len(DAYS) - 8)
    )


def missing_days(*dropped: pd.Timestamp) -> pd.DatetimeIndex:
    """`DAYS` without the given days."""
    return pd.DatetimeIndex(DAYS.difference(pd.DatetimeIndex(dropped)))


async def test_closure_run_over_the_cap_stays_nan(seeded: Setup) -> None:
    store, feed = seeded
    feed.prices["A"] = bars(DAYS, growing)
    two_weeks = [d for d in DAYS if friday(4) - pd.Timedelta(days=4) <= d <= friday(5)]
    feed.prices["B"] = bars(missing_days(*two_weeks), growing)
    matrix = await weekly(store, ["A", "B"], min_obs=5)
    assert matrix.returns["B"].isna().to_numpy().sum() == 2
    assert matrix.holiday_filled == 0
    assert list(matrix.complete().columns) == ["A"]


@pytest.mark.parametrize(("closed", "filled"), [(5, 5), (6, 0)])
async def test_daily_closure_cap_is_five_sessions(seeded: Setup, closed: int, filled: int) -> None:
    store, feed = seeded
    feed.prices["A"] = bars(DAYS, growing)
    feed.prices["B"] = bars(missing_days(*(day(i) for i in range(-20, -20 + closed))), growing)
    matrix = await load_returns(
        store, ["A", "B"], end=END, periods=30, frequency="daily", base_currency="GBP", min_obs=5
    )
    assert matrix.holiday_filled == filled
    assert list(matrix.complete().columns) == (["A", "B"] if filled else ["A"])


async def test_stale_rate_bar_is_not_a_gap_and_never_filled(seeded: Setup) -> None:
    store, feed = seeded
    feed.prices["A"] = bars(DAYS, growing)  # in GBP, the base
    feed.prices["U"] = bars(DAYS, lambda i: 50.0, ccy="USD")
    hole = (friday(4) - pd.Timedelta(days=2), friday(6) - pd.Timedelta(days=1))
    full = rates("GBP", lambda d: 1.25)
    feed.fx["GBP"] = pd.DataFrame(
        full.loc[((full["date"] < hole[0]) | (full["date"] > hole[1])).to_numpy()]
    )
    matrix = await weekly(store, ["A", "U"], min_obs=5)
    assert np.isnan(matrix.returns["U"].loc[friday(5)])  # no rate within 7 days of that week-end
    assert matrix.holiday_filled == 0
    assert list(matrix.complete().columns) == ["A"]


async def test_fx_fetch_failure_is_in_the_exclusion_reason(seeded: Setup) -> None:
    store, feed = seeded
    feed.prices["A"] = bars(DAYS, growing)
    feed.prices["U"] = bars(DAYS, lambda i: 50.0, ccy="USD")
    feed.errors.add("GBP")
    matrix = await weekly(store, ["A", "U"])
    assert matrix.excluded["U"].startswith("no fx rate for GBP (fetch error")
    assert "boom" in matrix.excluded["U"]
