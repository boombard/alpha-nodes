"""Tests of the backtest panel loader, on a seeded source store (no network) and the synthetic two-market panel."""

from datetime import date

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.backtest.inputs import BacktestPanel
from alpha_nodes.backtest.models import BacktestMarket, BacktestSpec
from alpha_nodes.backtest.panel import load_backtest_panel
from lensgraph.sources import PostgresSourceStore

from .conftest import GBP_USD, SeededFeed, usd_per_gbp

Seeded = tuple[PostgresSourceStore, SeededFeed]

GB = BacktestMarket(name="GB", calendar_mic="XLON", symbols=["AAA.L", "PEN.L"])
US = BacktestMarket(name="US", calendar_mic="XNYS", symbols=["USA"])


def _spec(spec: BacktestSpec, *markets: BacktestMarket, base: str = "GBP") -> BacktestSpec:
    portfolio = spec.portfolio.model_copy(update={"base_currency": base})
    return spec.model_copy(
        update={
            "markets": list(markets),
            "history_start": date(2025, 1, 1),
            "start": date(2025, 6, 1),
            "portfolio": portfolio,
        }
    )


async def test_formation_one_date_per_month(seeded: Seeded, spec: BacktestSpec) -> None:
    store, _ = seeded
    panel = await load_backtest_panel(_spec(spec, GB, US), store)
    formation = panel.formation
    assert formation.is_monotonic_increasing
    assert formation.is_unique
    assert list(zip(formation.year, formation.month, strict=True)) == [(2025, m) for m in range(1, 12)]
    assert [d.date() for d in formation[[0, -1]]] == [date(2025, 1, 31), date(2025, 11, 28)]  # December is incomplete: no month-end yet
    assert formation.isin(panel.base_tr.index).all()


async def test_base_tr_converts_with_fx_on_each_date(seeded: Seeded, spec: BacktestSpec) -> None:
    store, _ = seeded
    panel = await load_backtest_panel(_spec(spec, GB, US), store)
    usd = panel.panels["US"].tr["USA"]
    rate = usd_per_gbp(pd.DatetimeIndex(usd.index))
    np.testing.assert_allclose(panel.base_tr["USA"].dropna(), (usd / rate).dropna())
    np.testing.assert_allclose(panel.base_tr["AAA.L"].dropna(), panel.panels["GB"].tr["AAA.L"].dropna())
    assert panel.currency == {"AAA.L": "GBP", "PEN.L": "GBP", "USA": "USD"}


async def test_pence_quotes_converted_once(seeded: Seeded, spec: BacktestSpec) -> None:
    store, _ = seeded
    in_gbp = await load_backtest_panel(_spec(spec, GB), store)
    np.testing.assert_allclose(in_gbp.base_tr["PEN.L"], in_gbp.base_tr["AAA.L"])  # pence = the same path
    in_usd = await load_backtest_panel(_spec(spec, GB, base="USD"), store)
    tr = in_usd.panels["GB"].tr["PEN.L"]
    rate = usd_per_gbp(pd.DatetimeIndex(tr.index))
    np.testing.assert_allclose(in_usd.base_tr["PEN.L"], tr * rate)  # one GBP rate, no x100 or /100


async def test_region_and_country_from_profile(seeded: Seeded, spec: BacktestSpec) -> None:
    store, _ = seeded
    panel = await load_backtest_panel(_spec(spec, GB, US), store)
    assert panel.listing_country == {"AAA.L": "GB", "PEN.L": "GB", "USA": "US"}
    assert panel.region == {"AAA.L": "Europe", "PEN.L": "Europe", "USA": "Americas"}
    assert panel.sector == {"AAA.L": "Energy", "PEN.L": "Utilities", "USA": "Information Technology"}


async def test_listing_country_is_the_exchange_country_not_the_domicile(
    seeded: Seeded, spec: BacktestSpec
) -> None:
    """A US-listed company domiciled in Bermuda (profile country BM, exchange XNYS) is a US listing."""
    store, feed = seeded
    feed.profiles["USA"]["country"] = "BM"
    panel = await load_backtest_panel(_spec(spec, GB, US), store)
    assert panel.listing_country["USA"] == "US"
    assert panel.region["USA"] == "Americas"


async def test_symbol_in_two_markets_raises(seeded: Seeded, spec: BacktestSpec) -> None:
    store, _ = seeded
    twin = BacktestMarket(name="GB2", calendar_mic="XLON", symbols=["AAA.L"])
    with pytest.raises(ValueError, match="AAA.L"):
        await load_backtest_panel(_spec(spec, GB, twin), store)


async def test_offline_never_fetches(seeded: Seeded, spec: BacktestSpec) -> None:
    store, feed = seeded
    pinned = BacktestMarket(name="GB", calendar_mic="XLON", symbols=["AAA.L", "NEW.L"])
    await load_backtest_panel(_spec(spec, BacktestMarket(name="GB", calendar_mic="XLON", symbols=["AAA.L"])), store)
    feed.fetched.clear()
    panel = await load_backtest_panel(_spec(spec, pinned), store, offline=True)
    assert feed.fetched == []
    assert list(panel.base_tr.columns) == ["AAA.L"]
    assert {e.symbol: e.reason for e in panel.coverage["GB"].exclusions} == {"NEW.L": "not stored (offline)"}


async def test_symbol_without_fx_is_a_coverage_exclusion(seeded: Seeded, spec: BacktestSpec) -> None:
    store, _ = seeded
    market = BacktestMarket(name="GB", calendar_mic="XLON", symbols=["AAA.L", "EUR"])
    panel = await load_backtest_panel(_spec(spec, market), store)
    assert list(panel.base_tr.columns) == ["AAA.L"] and list(panel.panels["GB"].tr.columns) == ["AAA.L"]
    assert {e.symbol: e.reason for e in panel.coverage["GB"].exclusions} == {"EUR": "no fx rate for EUR"}
    assert panel.coverage["GB"].with_prices == 1


def test_synthetic_backtest_panel_aligned(synthetic_backtest_panel: BacktestPanel) -> None:
    p = synthetic_backtest_panel
    symbols = [s for panel in p.panels.values() for s in panel.tr.columns]
    assert len(symbols) == len(set(symbols)) == 12
    assert list(p.base_tr.columns) == symbols
    for mapping in (p.listing_country, p.region, p.sector, p.currency):
        assert set(mapping) == set(symbols)
    assert p.base_tr.index.equals(p.panels["GB"].tr.index)
    assert p.formation.is_unique and p.formation.isin(p.base_tr.index).all()
    assert len({(d.year, d.month) for d in p.formation}) == len(p.formation)
    us = p.panels["US"].tr
    np.testing.assert_allclose(p.base_tr[us.columns].to_numpy(), us.to_numpy() / GBP_USD)
    assert set(p.coverage) == set(p.panels)


async def test_dropped_symbol_leaves_no_dates(seeded: Seeded, spec: BacktestSpec) -> None:
    store, feed = seeded
    january = pd.DatetimeIndex(["2025-12-15"])  # only the dropped name has a bar on the store's today
    eur = feed.prices["EUR"]
    feed.prices["EUR2"] = pd.concat([eur, eur.iloc[: len(january)].assign(date=january)], ignore_index=True)
    feed.profiles["EUR2"] = feed.profiles["EUR"]
    market = BacktestMarket(name="GB", calendar_mic="XLON", symbols=["AAA.L", "EUR2"])
    panel = await load_backtest_panel(_spec(spec, market), store)
    last = date(2025, 12, 12)
    assert "EUR2" not in panel.base_tr.columns
    assert max(d.date() for d in panel.base_tr.index) == last
    assert max(d.date() for d in panel.formation) <= last
    assert panel.base_tr.notna().any(axis=1).all()
