"""M4 demo gate offline: `runs/m4_prices.yaml` replayed from the recorded yfinance fixtures."""

import asyncio
import shutil
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from alpha_nodes.nodes.fetch import FxRates, Prices, Profile
from alpha_nodes.registry import build_registry
from lensgraph import RunConfig, arun
from lensgraph.sources import DuckDBSourceStore, FakeClock, build_source_store
from lensgraph.store.files import FileBlobStore
from lensgraph.types import CandidateRef

from .m7_replay import StoreRun, offline_replay
from .yf_replay import YFReplay

RUN_YAML = Path(__file__).parents[3] / "runs" / "m4_prices.yaml"
LAST_FIXTURE_DAY = date(2026, 11, 24)
TODAY = date(2026, 11, 25)
SYMBOLS = ["BP.L", "HSBA.L", "VOD.L", "ASML.AS", "SAP.DE", "NESN.SW", "NOVO-B.CO", "AAPL"]
FX_CURRENCIES = {"GBP", "EUR", "CHF", "SEK", "NOK", "DKK", "PLN"}

Runner = Callable[..., Any]


def make_config(symbols: list[str], prices_days: int = 700) -> RunConfig:
    """`runs/m4_prices.yaml` over `symbols`, with lookbacks that fit the 2-year fixtures.

    The shipped config asks for ten years; the fixtures hold two (prices) and one (fx), and a
    longer request would correctly be flagged as truncated history.
    """
    cfg = RunConfig.from_yaml(RUN_YAML)
    return cfg.model_copy(
        update={
            "candidates": [CandidateRef(id=s) for s in symbols],
            "nodes": {"prices": {"lookback_days": prices_days}, "fx": {"lookback_days": 360}},
        }
    )


async def _run_config(
    root: Path, clock: FakeClock, symbols: list[str] = SYMBOLS, *, offline: bool = False
) -> Any:
    """Run the config on the fake clock into `root` (the same store every call)."""
    cfg = make_config(symbols)
    assert cfg.sources is not None
    store = build_source_store(cfg.sources, root, FileBlobStore(root / "blobs"), clock=clock, offline=offline)
    try:
        return await arun(cfg, build_registry(), store_root=root, services={"sources": store})
    finally:
        store.close()


@pytest.fixture
def run_once(tmp_path: Path, clock: FakeClock) -> Runner:
    """Run the config on the fake clock into `tmp_path` (the same store every call)."""

    async def run(symbols: list[str] = SYMBOLS, *, offline: bool = False) -> Any:
        return await _run_config(tmp_path, clock, symbols, offline=offline)

    return run


@pytest.fixture(scope="module")
def default_run(tmp_path_factory: pytest.TempPathFactory) -> StoreRun:
    """The config over `SYMBOLS`, run once; read-only tests share it and re-run tests copy its store."""
    root = tmp_path_factory.mktemp("m4_default")
    with offline_replay() as (_, clock):
        return StoreRun(root=root, result=asyncio.run(_run_config(root, clock)))


def open_store(root: Path, clock: FakeClock) -> DuckDBSourceStore:
    """Reopen the run's source store for inspection (close it before the next run)."""
    cfg = make_config(SYMBOLS)
    assert cfg.sources is not None
    return build_source_store(cfg.sources, root, FileBlobStore(root / "blobs"), clock=clock)


def output(result: Any, node: str, candidate: str | None) -> pd.DataFrame:
    """The frame a node produced for a candidate (None for the shared fx node)."""
    return next(v for k, v in result.values.items() if k.name == node and k.candidate == candidate)


def test_registry_and_catalog_expose_the_fetch_nodes() -> None:
    assert {"fx", "prices", "profile"} <= set(build_registry().names())
    assert (Prices().lookback_days or 0) >= 3653
    assert Profile.dataset == "profile"
    assert FxRates().entities == ["GBP", "EUR", "CHF", "SEK", "NOK", "DKK", "PLN"]


@pytest.mark.e2e
async def test_offline_rerun_serves_from_the_store(
    run_once: Runner, replay: YFReplay, default_run: StoreRun, tmp_path: Path
) -> None:
    assert all(r.status == "ok" for r in default_run.result.results.values())
    shutil.copytree(default_run.root, tmp_path, dirs_exist_ok=True)
    result = await run_once(offline=True)
    assert all(r.status == "ok" for r in result.results.values())
    assert replay.calls == []


@pytest.mark.e2e
def test_gbp_minor_unit_normalised_in_run_output(default_run: StoreRun) -> None:
    """Also the store round trip of the repairs (`test_yf_history` covers the normaliser alone)."""
    prices = output(default_run.result, "prices", "BP.L")
    assert set(prices["currency"]) == {"GBP"}
    last = prices.iloc[-1]
    assert last["close"] == pytest.approx(5.444, rel=1e-3)  # 544.4 GBp from the fixture
    assert all("minor_unit" in repairs for repairs in prices["repairs"].tolist())


@pytest.mark.e2e
async def test_live_bar_never_stored(
    run_once: Runner, replay: YFReplay, clock: FakeClock, tmp_path: Path
) -> None:
    replay.add_bar("BP.L", TODAY, close=999.0)  # Yahoo serving today's still-forming bar
    await run_once(["BP.L"])
    store = open_store(tmp_path, clock)
    try:
        stored = store.query("prices", "BP.L", None).frame
        attempts = store.attempts("prices", "BP.L")
    finally:
        store.close()
    assert pd.Timestamp(TODAY) not in set(stored["date"])
    assert max(stored["date"].tolist()) == pd.Timestamp(LAST_FIXTURE_DAY)
    assert "unsettled" in {a.kind for a in attempts}


@pytest.mark.e2e
async def test_unknown_ticker_is_empty_not_failure(
    run_once: Runner, replay: YFReplay, clock: FakeClock, tmp_path: Path
) -> None:
    symbols = ["BP.L", "NOSUCH.L"]
    first = await run_once(symbols)
    assert all(r.status == "ok" for r in first.results.values())
    assert len(output(first, "prices", "NOSUCH.L")) == 0
    assert "close" in output(first, "prices", "NOSUCH.L").columns
    store = open_store(tmp_path, clock)
    try:
        assert "empty" in {a.kind for a in store.attempts("prices", "NOSUCH.L")}
    finally:
        store.close()
    replay.calls.clear()
    await run_once(symbols)
    assert [c for c in replay.calls if c.symbol == "NOSUCH.L"] == []


@pytest.mark.e2e
def test_fx_rates_cover_all_currencies(default_run: StoreRun) -> None:
    fx = output(default_run.result, "fx", None)
    assert set(fx["entity"]) == FX_CURRENCIES


def test_shipped_run_config_matches_the_m4_spec() -> None:
    cfg = RunConfig.from_yaml(RUN_YAML)
    assert [c.id for c in cfg.candidates] == [
        "BP.L", "HSBA.L", "VOD.L", "SHEL.L", "ULVR.L", "ASML.AS",
        "SAP.DE", "MC.PA", "NESN.SW", "NOVO-B.CO", "AAPL",
    ]  # fmt: skip
    assert cfg.targets == ["prices", "profile", "fx"]
    assert cfg.registry == "alpha_nodes.registry:build_registry"
    assert cfg.sources is not None
    assert cfg.sources.catalog == "alpha_nodes.catalog:CATALOG"
    assert cfg.sources.providers == {"prices": ["yfinance"], "profile": ["yfinance"], "fx": ["yfinance"]}
