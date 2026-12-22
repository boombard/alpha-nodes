"""Tests of the signal-lab panel loader, all on the offline `price_feed` fixture."""

from collections.abc import Sequence
from datetime import date
from typing import Any

import pandas as pd
import pytest
from alpha_nodes.evaluation.models import PANEL_SCHEMA, LabSpec, MarketSpec, PricePanel
from alpha_nodes.evaluation.panel import load_panel, month_end_sessions
from alpha_nodes.evaluation.signals import compute_signal
from alpha_nodes.universe import ListingScreen
from lensgraph.sources import PostgresSourceStore

from .conftest import PriceFeed

Feed = tuple[PostgresSourceStore, PriceFeed]


def _market(symbols: list[str] | None = None, **extra: object) -> dict:
    return {
        "name": "GB",
        "calendar_mic": "XLON",
        "symbols": symbols,
        "cost": {"buy_bps": 5, "sell_bps": 5},
        **extra,
    }


def _spec(market: dict, **extra: object) -> tuple[LabSpec, MarketSpec]:
    spec = LabSpec.model_validate(
        {
            "markets": [market],
            "signals": ["mom_12_1"],
            "history_start": date(2024, 1, 1),
            "formation_start": date(2025, 1, 1),
            **extra,
        }
    )
    return spec, spec.markets[0]


def _add_symbols(feed: PriceFeed, listed: dict[str, date], sector: str = "Energy") -> None:
    for symbol, day in listed.items():
        feed.listed[symbol] = day
        feed.profiles[symbol] = {"sector": sector, "listing_date": pd.Timestamp(day)}


def _dates(index: pd.DatetimeIndex) -> list[date]:
    return [ts.date() for ts in index]


def _exclusions(panel: PricePanel) -> dict[str, str]:
    return {e.symbol: e.reason for e in panel.coverage.exclusions}


def test_month_end_sessions() -> None:
    dates = month_end_sessions("XLON", date(2024, 1, 1), date(2024, 12, 31))
    assert len(dates) == 12
    assert _dates(dates) == sorted(_dates(dates))
    assert _dates(dates)[2] == date(2024, 3, 28)  # Good Friday 29th, Easter Monday after


async def test_load_panel_pinned_symbols(price_feed: Feed) -> None:
    store, _ = price_feed
    spec, market = _spec(_market(["AAA.L", "BBB.L"]))
    panel = await load_panel(spec, market, store)
    PANEL_SCHEMA.validate(panel.tr)
    PANEL_SCHEMA.validate(panel.close)
    assert list(panel.tr.columns) == ["AAA.L", "BBB.L"]
    assert panel.tr.index.equals(panel.close.index)
    assert panel.tr["AAA.L"].dropna().iloc[0] == pytest.approx(1.0)
    assert panel.tr["BBB.L"].dropna().iloc[0] == pytest.approx(1.0)
    assert panel.tr["BBB.L"].first_valid_index() == pd.Timestamp("2025-06-02")
    assert panel.sectors == {"AAA.L": "Energy", "BBB.L": "Utilities"}
    assert (panel.coverage.members, panel.coverage.with_prices) == (2, 2)
    assert panel.coverage.exclusions == []
    assert panel.coverage.suspect_bars == 0
    assert _dates(panel.formation)[0] == date(2025, 1, 31)


async def test_listed_after_window_never_fetched(price_feed: Feed) -> None:
    store, feed = price_feed
    _add_symbols(feed, {"NEW.L": date(2027, 1, 4)})
    spec, market = _spec(_market(["AAA.L", "NEW.L"]))
    panel = await load_panel(spec, market, store)
    assert _exclusions(panel) == {"NEW.L": "listed after the history window"}
    assert ("prices", "NEW.L") not in feed.fetched
    assert list(panel.tr.columns) == ["AAA.L"]


async def test_listing_date_clips_request_start(price_feed: Feed) -> None:
    store, feed = price_feed
    _add_symbols(feed, {"LATE.L": date(2025, 3, 3)})
    spec, market = _spec(_market(["AAA.L", "LATE.L"]))
    await load_panel(spec, market, store)
    starts = {a.entity: a.interval.start for a in store.attempts("prices") if a.interval}
    assert starts["LATE.L"] == date(2025, 3, 3)
    assert starts["AAA.L"] == spec.history_start  # no listing date known


async def test_no_bars_symbol_is_exclusion_not_abort(price_feed: Feed) -> None:
    store, feed = price_feed
    good = {f"G{i}.L": date(2025, 1, 2) for i in range(7)}
    _add_symbols(feed, good)
    _add_symbols(feed, {"CCC.L": date(2025, 1, 2)})
    spec, market = _spec(_market([*good, "CCC.L"]))
    panel = await load_panel(spec, market, store)
    assert _exclusions(panel) == {"CCC.L": "no bars"}
    assert panel.coverage.with_prices == 7
    assert set(panel.tr.columns) == set(good)


async def test_chunk_failure_falls_back_per_symbol(price_feed: Feed) -> None:
    store, feed = price_feed
    _add_symbols(feed, {"BAD.L": date(2025, 1, 2), "OK.L": date(2025, 1, 2)})
    feed.errors.add("BAD.L")
    spec, market = _spec(_market(["AAA.L", "BAD.L", "OK.L"]))
    panel = await load_panel(spec, market, store)
    assert set(panel.tr.columns) == {"AAA.L", "OK.L"}
    assert _exclusions(panel)["BAD.L"].startswith("fetch error: ")
    assert "boom" in _exclusions(panel)["BAD.L"]


async def test_late_start_counted(price_feed: Feed) -> None:
    store, _ = price_feed
    spec, market = _spec(_market(["AAA.L", "BBB.L"]))  # BBB.L first bar 2025-06-02
    panel = await load_panel(spec, market, store)
    assert panel.coverage.late_start == ["BBB.L"]


async def test_population_top_n_by_mcap(price_feed: Feed) -> None:
    store, feed = price_feed
    caps = {"S1.L": 1e9, "S2.L": 6e9, "S3.L": 3e9, "S4.L": 5e9, "S5.L": 2e9, "S6.L": 4e9}
    _add_symbols(feed, {s: date(2025, 1, 2) for s in caps})
    feed.listings["GB"] = [
        {"symbol": s, "name": s, "exchange": "XLON", "currency": "GBP", "price": 10.0,
         "market_cap": cap, "avg_volume_3m": 1e6}
        for s, cap in caps.items()
    ]  # fmt: skip
    market = _market(
        population=ListingScreen(countries=["GB"], min_mcap_usd=0, min_adv_usd=0),
        top_n_by_mcap=3,
    )
    market.pop("symbols")
    spec, mkt = _spec(market)
    panel = await load_panel(spec, mkt, store)
    assert list(panel.tr.columns) == ["S2.L", "S4.L", "S6.L"]
    assert panel.coverage.members == 3


async def test_offline_missing_symbol_reported(price_feed: Feed) -> None:
    store, feed = price_feed
    spec, market = _spec(_market(["AAA.L"]))
    await load_panel(spec, market, store)
    fetched = len(feed.fetched)
    spec, market = _spec(_market(["AAA.L", "BBB.L"]))
    panel = await load_panel(spec, market, store, offline=True)
    assert len(feed.fetched) == fetched  # nothing fetched
    assert list(panel.tr.columns) == ["AAA.L"]
    assert _exclusions(panel) == {"BBB.L": "not stored (offline)"}


async def test_formation_end_default_leaves_one_month(price_feed: Feed) -> None:
    store, _ = price_feed
    spec, market = _spec(_market(["AAA.L"]))  # bars to 2026-11-30, a month-end session
    panel = await load_panel(spec, market, store)
    assert _dates(panel.formation)[-1] == date(2026, 10, 30)
    spec, market = _spec(_market(["AAA.L"]), formation_end=date(2025, 6, 30))
    panel = await load_panel(spec, market, store)
    assert _dates(panel.formation)[-1] == date(2025, 6, 30)


async def test_single_symbol_chunk_failure_is_not_retried(
    price_feed: Feed, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, feed = price_feed
    _add_symbols(feed, {"BAD.L": date(2025, 1, 2)})
    feed.errors.add("BAD.L")
    calls: list[tuple[str, tuple[str, ...]]] = []
    real = store.ensure

    async def spy(dataset: str, entities: Sequence[str], *args: object, **kwargs: object) -> None:
        calls.append((dataset, tuple(entities)))
        await real(dataset, entities, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(store, "ensure", spy)
    spec, market = _spec(_market(["BAD.L"]))
    panel = await load_panel(spec, market, store)
    assert _exclusions(panel)["BAD.L"].startswith("fetch error: ")
    assert calls.count(("prices", ("BAD.L",))) == 1


async def test_all_excluded_market_gives_empty_panel(price_feed: Feed) -> None:
    store, feed = price_feed
    feed.profiles["CCC.L"] = {}  # profile present, bars absent
    spec, market = _spec(_market(["CCC.L"]))
    panel = await load_panel(spec, market, store)
    assert panel.tr.empty
    assert panel.close.empty
    assert panel.sectors == {}
    assert len(panel.formation) == 0
    assert (panel.coverage.members, panel.coverage.with_prices) == (1, 0)
    assert _exclusions(panel) == {"CCC.L": "no bars"}


async def test_panel_counts_suspect_reasons(price_feed: Feed, monkeypatch: pytest.MonkeyPatch) -> None:
    store, feed = price_feed
    plain = feed.normalise
    reasons = [["non_session_bar"], ["non_session_bar", "missing_sessions:1"], ["stale"]]

    def labelled(dataset: Any, raw: Any, payload: Any) -> pd.DataFrame:
        frame = plain(dataset, raw, payload)
        if dataset.name == "prices":
            frame["quality"] = ["suspect" if i < 3 else "ok" for i in range(len(frame))]
            frame["quality_reasons"] = [reasons[i] if i < 3 else [] for i in range(len(frame))]
        return frame

    monkeypatch.setattr(feed, "normalise", labelled)
    spec, market = _spec(_market(["AAA.L"]))
    cov = (await load_panel(spec, market, store)).coverage
    assert cov.suspect_bars == 3
    assert cov.suspect_reasons == {"non_session_bar": 2, "missing_sessions:1": 1, "stale": 1}


# --- fundamentals (TASK-292) ---

FUND_ROW = {"period_end": "2025-06-30", "filed_at": "2025-09-01", "net_income": 10.0, "shares_outstanding": 5.0}


def _fund_spec(symbols: list[str], **extra: object) -> tuple[LabSpec, MarketSpec]:
    return _spec(_market(symbols), signals=["earnings_yield"], **extra)


def _fetched(feed: PriceFeed, dataset: str) -> list[str]:
    return [e for d, e in feed.fetched if d == dataset]


async def test_price_only_spec_loads_no_fundamentals(price_feed: Feed) -> None:
    store, feed = price_feed
    feed.fundamentals["AAA.L"] = [FUND_ROW]
    panel = await load_panel(*_spec(_market(["AAA.L"])), store)
    assert panel.fundamentals is None
    assert panel.fx is None
    assert _fetched(feed, "fundamentals") == [] and _fetched(feed, "fx") == []
    assert panel.coverage.no_fundamentals == []


async def test_fundamental_signal_loads_fundamentals_and_reports_missing(price_feed: Feed) -> None:
    store, feed = price_feed
    feed.fundamentals["AAA.L"] = [FUND_ROW]  # BBB.L has none
    panel = await load_panel(*_fund_spec(["AAA.L", "BBB.L"]), store)
    assert panel.fundamentals is not None and list(panel.fundamentals) == ["AAA.L"]
    assert panel.trading_currency == {"AAA.L": "GBP", "BBB.L": "GBP"}
    assert [(e.symbol, e.reason) for e in panel.coverage.no_fundamentals] == [("BBB.L", "no fundamentals")]
    assert list(panel.tr.columns) == ["AAA.L", "BBB.L"]  # still priced
    yields = compute_signal("earnings_yield", panel, 7)
    assert bool(yields["BBB.L"].isna().all())
    assert bool(yields["AAA.L"].notna().any())
    assert _fetched(feed, "fx") == []  # trading and reporting currency are both GBP


async def test_overlap_pair_signal_also_loads_fundamentals(price_feed: Feed) -> None:
    store, feed = price_feed
    feed.fundamentals["AAA.L"] = [FUND_ROW]
    spec, market = _spec(_market(["AAA.L"]), overlaps=[{"a": "mom_12_1", "b": "cf_yield"}])
    assert (await load_panel(spec, market, store)).fundamentals is not None


async def test_fundamentals_fetch_error_is_a_counted_absence(price_feed: Feed) -> None:
    store, feed = price_feed
    feed.fundamentals["AAA.L"] = [FUND_ROW]
    feed.fundamentals["BBB.L"] = [FUND_ROW]
    feed.fundamentals_errors.add("BBB.L")
    panel = await load_panel(*_fund_spec(["AAA.L", "BBB.L"]), store)
    assert {e.symbol: e.reason for e in panel.coverage.no_fundamentals}["BBB.L"].startswith("fetch error: ")
    assert panel.fundamentals is not None and list(panel.fundamentals) == ["AAA.L"]


async def test_offline_never_fetches_fundamentals_or_fx(price_feed: Feed) -> None:
    store, feed = price_feed
    feed.fundamentals["AAA.L"] = [{**FUND_ROW, "currency": "USD"}]
    spec, market = _fund_spec(["AAA.L"])
    await load_panel(spec, market, store)  # online: stores prices, profile, fundamentals and the GBP rate
    fetched = len(feed.fetched)
    panel = await load_panel(spec, market, store, offline=True)
    assert len(feed.fetched) == fetched
    assert panel.fundamentals is not None and "AAA.L" in panel.fundamentals

    await load_panel(*_spec(_market(["BBB.L"])), store)  # BBB.L's prices are stored, its fundamentals are not
    fetched = len(feed.fetched)
    spec, market = _fund_spec(["AAA.L", "BBB.L"])
    panel = await load_panel(spec, market, store, offline=True)
    assert len(feed.fetched) == fetched
    assert {e.symbol: e.reason for e in panel.coverage.no_fundamentals} == {"BBB.L": "not stored (offline)"}


async def test_fx_loaded_for_currency_pairs_that_differ(price_feed: Feed) -> None:
    store, feed = price_feed
    feed.fundamentals["AAA.L"] = [{**FUND_ROW, "currency": "USD"}]
    panel = await load_panel(*_fund_spec(["AAA.L"]), store)
    assert panel.fx is not None
    assert set(panel.fx["entity"]) == {"GBP"}  # USD needs no rate
    assert _fetched(feed, "fx") == ["GBP"]
    out = compute_signal("earnings_yield", panel, 7)["AAA.L"].dropna()
    assert len(out) > 0
    assert bool((out > 0).all())
