"""Shared fixtures: valid canonical frames for the alpha_nodes datasets, and the offline yfinance replay."""

import asyncio
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
import pytest
import yfinance as yf
from alpha_nodes.datasets import FundamentalsSchema
from alpha_nodes.providers.yfinance.history import YFHistoryPayload
from campaign_helpers import (  # pyright: ignore[reportMissingImports]
    RejectIds,
    _config,
    _registry,
    _services,
)
from lensgraph import RunConfig, arun
from lensgraph.campaign import CampaignRegistry, acampaign, default_campaign_registry
from lensgraph.observe import Observer
from lensgraph.sources import FakeClock
from lensgraph.store.location import StoreLocation
from pg_fixtures import location_for
from pydantic import BaseModel
from toy.population import ToyPopulation  # pyright: ignore[reportMissingImports]
from toy.registry import build_registry, build_services  # pyright: ignore[reportMissingImports]

from .ai_lens_helpers import Scripted

if TYPE_CHECKING:
    from .edgar_replay import EdgarReplay
    from .m7_replay import CliCampaign
    from .yf_replay import YFReplay

_FUNDAMENTALS_KEYS = ["period_type", "period_end", "filed_at", "currency"]
YF_FIXTURES = Path(__file__).parent / "fixtures" / "yfinance"


@pytest.fixture
def prices_frame() -> pd.DataFrame:
    """Two valid trading days of GBP prices."""
    return pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-01-05", "2026-01-06"]),
            "open": [100.0, 101.0],
            "high": [102.0, 103.0],
            "low": [99.0, 100.0],
            "close": [101.0, 102.0],
            "volume": pd.array([1000, None], dtype="Int64"),
            "dividends": [0.0, 0.5],
            "split_ratio": [1.0, 1.0],
            "currency": ["GBP", "GBP"],
        }
    )


@pytest.fixture
def profile_frame() -> pd.DataFrame:
    """One profile row with every optional field missing."""
    return pd.DataFrame(
        {
            "name": ["HSBC Holdings"],
            "isin": [None],
            "exchange": ["XLON"],
            "country": [None],
            "trading_currency": ["GBP"],
            "reporting_currency": [None],
            "sector": [None],
            "industry": [None],
            "primary_listing": [None],
            "shares_outstanding": pd.array([None], dtype="float64"),
            "listing_date": pd.to_datetime([None]),
            "business_summary": [None],
        }
    )


@pytest.fixture
def fx_frame() -> pd.DataFrame:
    """One valid FX row."""
    return pd.DataFrame({"date": pd.to_datetime(["2026-01-05"]), "usd_per_unit": [1.27]})


@pytest.fixture
def yf_payload() -> Callable[[str], YFHistoryPayload]:
    """Loader for a recorded yfinance chart payload by file stem, e.g. `prices_BP.L`.

    Returns a fresh copy each call, so tests may mutate it into a constructed variant.
    """

    def load(name: str) -> YFHistoryPayload:
        return YFHistoryPayload.model_validate_json((YF_FIXTURES / f"{name}.json").read_text())

    return load


def yf_frame(payload: YFHistoryPayload) -> pd.DataFrame:
    """Rebuild the `Ticker.history` frame (tz-aware index) that a payload was captured from."""
    frame = pd.DataFrame(payload.data, columns=payload.columns, dtype=float)
    tz = payload.metadata.get("exchangeTimezoneName", "UTC")
    frame.index = pd.DatetimeIndex(pd.to_datetime(payload.index, utc=True), name="Date").tz_convert(
        tz
    )
    return frame


@pytest.fixture
def random_walk() -> Callable[[int, int], np.ndarray]:
    """Factory for seeded positive random-walk price arrays: `random_walk(n, seed)`."""

    def make(n: int = 500, seed: int = 0) -> np.ndarray:
        rng = np.random.default_rng(seed)
        return 100.0 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, n)))

    return make


@pytest.fixture
def replay(monkeypatch: pytest.MonkeyPatch) -> Iterator["YFReplay"]:
    """`yfinance.Ticker` replaced by the recorded fixtures (see yf_replay.py)."""
    from .yf_replay import YFReplay

    stub = YFReplay()
    stub.install(monkeypatch)
    saved = (yf.config.debug.hide_exceptions, yf.config.network.retries)  # the provider sets these
    yield stub
    yf.config.debug.hide_exceptions, yf.config.network.retries = saved


@pytest.fixture
def clock() -> FakeClock:
    """A Wednesday during LSE trading hours, the day after the fixtures' last bar."""
    return FakeClock(datetime(2026, 11, 25, 10, 0, tzinfo=UTC))


@pytest.fixture
def fundamentals_frame() -> pd.DataFrame:
    """Two annual periods in GBP; the older one has no filing date (yfinance-style) and sparse items."""
    nan = float("nan")
    return pd.DataFrame(
        {
            "period_type": ["annual", "annual"],
            "period_end": pd.to_datetime(["2023-12-31", "2024-12-31"]),
            "filed_at": pd.to_datetime([None, "2025-03-01"]),
            "currency": ["GBP", "GBP"],
            "revenue": [1000.0, 1100.0],
            "gross_profit": [400.0, 450.0],
            "operating_income": [100.0, 120.0],
            "net_income": [80.0, 90.0],
            "interest_expense": [nan, 5.0],
            "depreciation_amortization": [20.0, 22.0],
            "operating_cash_flow": [110.0, 130.0],
            "capex": [30.0, 35.0],
            "total_assets": [2000.0, 2100.0],
            "total_liabilities": [1200.0, 1250.0],
            "total_equity": [800.0, 850.0],
            "common_equity": [790.0, 840.0],
            "total_debt": [300.0, 310.0],
            "cash": [150.0, 170.0],
            "shares_diluted": [100.0, 99.0],
            "shares_outstanding": [100.0, 98.0],
        }
    )


@pytest.fixture
def fundamentals_rows() -> Callable[..., pd.DataFrame]:
    """Factory: `fundamentals_rows({...}, {...})` is a `Fundamentals` fetch frame, one row per dict.

    Each dict holds column overrides (dates as strings); everything else defaults to an annual GBP
    row with `quality == "ok"`, no filing date and every line item missing.
    """
    items = [c for c in FundamentalsSchema.to_schema().columns if c not in _FUNDAMENTALS_KEYS]

    def make(*rows: dict) -> pd.DataFrame:
        base = {"period_type": "annual", "currency": "GBP", "quality": "ok", "filed_at": None}
        frame = pd.DataFrame([{**base, **{c: float("nan") for c in items}, **row} for row in rows])
        if frame.empty:
            frame = pd.DataFrame(columns=[*_FUNDAMENTALS_KEYS, *items, "quality"])
        for col in ("period_end", "filed_at"):
            frame[col] = pd.to_datetime(frame[col])
        return frame

    return make


@pytest.fixture
def news_frame() -> pd.DataFrame:
    """Two news items; the second has no optional text."""
    return pd.DataFrame(
        {
            "id": ["a1", "a2"],
            "published_at": pd.to_datetime(["2026-01-05T09:00:00Z", "2026-01-06T10:30:00Z"], utc=True).as_unit("ns"),
            "headline": ["Profit up", "CEO steps down"],
            "source": ["Wire", None],
            "url": ["https://example.test/a1", None],
            "summary": ["Profits rose.", None],
        }
    )


@pytest.fixture
def edgar_replay(monkeypatch: pytest.MonkeyPatch) -> "EdgarReplay":
    """SEC's HTTP API replaced by the recorded fixtures (see edgar_replay.py)."""
    from .edgar_replay import EdgarReplay

    stub = EdgarReplay()
    stub.install(monkeypatch)
    return stub


@pytest.fixture
def make_model() -> Callable[..., Scripted]:
    """Factory for a scripted stand-in LLM: `make_model(payload, ...)` (see ai_lens_helpers.py)."""
    return Scripted


@pytest.fixture(scope="session")
def quota50_cli(tmp_path_factory: pytest.TempPathFactory, pg_session_dsn_factory: Callable[[], str]) -> "CliCampaign":
    """One `alpha-nodes campaign` run over the m7 replay with quota 50, shared by every test that reads it."""
    from .m7_replay import run_quota50_cli

    return run_quota50_cli(tmp_path_factory.mktemp("quota50_cli"), pg_session_dsn_factory())


TOY_RUN_YAML = Path(__file__).parents[2] / "lensgraph" / "tests" / "toy" / "toy_run.yaml"


class ToyStore(BaseModel):
    """A finished toy store: `location` names its run-index database and its directory (blobs, logs); ids name its run/campaign."""

    location: StoreLocation
    run_id: str | None = None
    campaign_id: str | None = None

    @property
    def root(self) -> Path:
        """The store's directory (`blobs/`, event logs)."""
        return self.location.root


def build_toy_run_store(location: StoreLocation, *, observer: Observer | None = None) -> ToyStore:
    """Run the lensgraph toy panel (`toy/toy_run.yaml`, scripted model) into `location`."""
    config = RunConfig.from_yaml(TOY_RUN_YAML)
    result = asyncio.run(
        arun(config, build_registry(), store=location, services=build_services(), observer=observer)
    )
    return ToyStore(location=location, run_id=result.run_id)


def build_toy_campaign_store(location: StoreLocation, *, observer: Observer | None = None) -> ToyStore:
    """Run a toy campaign into `location`: a gate stage that rejects `archaeon-1`, then acceptance."""
    campaigns: CampaignRegistry = default_campaign_registry()
    campaigns.register_population(ToyPopulation)
    campaigns.register_policy(RejectIds)
    result = asyncio.run(
        acampaign(
            _config(reject_at_gate=["archaeon-1"], total_min=3, batch_size=4),
            _registry(), campaigns, store=location, services=_services(), observer=observer,
        )
    )
    return ToyStore(location=location, campaign_id=result.campaign_id)


@pytest.fixture(scope="session")
def toy_run_store(tmp_path_factory: pytest.TempPathFactory, pg_session_dsn_factory: Callable[[], str]) -> ToyStore:
    """A finished toy run in its own tmp store."""
    return build_toy_run_store(location_for(tmp_path_factory.mktemp("toy_run"), pg_session_dsn_factory()))


@pytest.fixture(scope="session")
def toy_campaign_store(tmp_path_factory: pytest.TempPathFactory, pg_session_dsn_factory: Callable[[], str]) -> ToyStore:
    """A finished toy campaign in its own tmp store."""
    return build_toy_campaign_store(location_for(tmp_path_factory.mktemp("toy_campaign"), pg_session_dsn_factory()))
