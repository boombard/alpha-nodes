"""Toy fixtures for the portfolio contracts: 8 symbols over 2 regions and 3 sectors."""

from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
import yaml
from alpha_nodes.datasets import FX, PRICES
from alpha_nodes.portfolio.models import (
    CostModel,
    PortfolioSpec,
    Quote,
    SignalEvidence,
    SignalScores,
    SignalSpec,
)
from lensgraph.campaign.models import CampaignResult, PopulationSnapshot
from lensgraph.plan import NodeKey, NodeResult
from lensgraph.sources import DuckDBSourceStore, FakeClock
from lensgraph.store.duckdb_index import DuckDBRunIndex
from lensgraph.store.files import FileBlobStore
from lensgraph.store.memory import InMemoryBlobStore
from lensgraph.types import CandidateRef

from .test_returns import SeededFeed, bars

FORMATION = date(2026, 11, 30)
SYMBOLS = ["AAA.L", "BBB.L", "CCC.L", "DDD.L", "EEE", "FFF", "GGG", "HHH"]
MARKETS = ["GB", "GB", "GB", "GB", "US", "US", "US", "US"]
SECTORS = [
    "Financials",
    "Financials",
    "Energy",
    "Health Care",
    "Energy",
    "Energy",
    "Health Care",
    None,
]


@pytest.fixture
def cost_model() -> CostModel:
    return CostModel(
        buy_bps={"GB": 50.0, "US": 10.0}, sell_bps={"GB": 10.0, "US": 10.0},
        flat_fee={"GB": 5.0, "US": 5.0}, fx_bps=50.0, source="prior:toy",
    )  # fmt: skip


@pytest.fixture
def portfolio_spec(cost_model: CostModel) -> PortfolioSpec:
    return PortfolioSpec(cost=cost_model)


@pytest.fixture
def signal_specs() -> list[SignalSpec]:
    return [
        SignalSpec(signal_id="mom_12_1", source="peer_distribution", field="mom_12_1"),
        SignalSpec(
            signal_id="earnings_yield",
            source="fundamental_peer_distribution",
            field="earnings_yield",
        ),
    ]


@pytest.fixture
def evidence() -> list[SignalEvidence]:
    return [
        SignalEvidence(
            signal_id="mom_12_1", market="GB", status="measured", ic_mean=0.04, ic_se=0.01, n_months=120,
            window_start=date(2015, 1, 31), window_end=date(2025, 12, 31), source="lab:signal-lab-momentum",
        ),
        SignalEvidence(
            signal_id="earnings_yield", market="GB", status="prior", ic_mean=0.02,
            window_end=date(2025, 12, 31), source="prior:half-of-momentum-ic",
        ),
    ]  # fmt: skip


@pytest.fixture
def signal_scores(signal_specs: list[SignalSpec], evidence: list[SignalEvidence]) -> SignalScores:
    n = len(SYMBOLS)
    pct: list[float | None] = [i / (n - 1) for i in range(n)]
    no_groups: list[str | None] = [None] * n
    gb_us: list[str | None] = [*["GB"] * 4, *["US"] * 4]
    return SignalScores(
        effective_date=FORMATION,
        signals=signal_specs,
        symbols=SYMBOLS,
        markets=MARKETS,
        sectors=SECTORS,
        percentiles={"mom_12_1": pct, "earnings_yield": [*pct[:-1], None]},
        groups={"mom_12_1": gb_us, "earnings_yield": no_groups},
        weights_used={"GB": {"mom_12_1": 0.6, "earnings_yield": 0.4}, "US": {"mom_12_1": 1.0}},
        composite=[0.1 * i for i in range(n - 1)] + [None],
        evidence=evidence,
    )


@pytest.fixture
def weekly_returns() -> pd.DataFrame:
    """104 weeks of seeded toy returns, one column per symbol."""
    rng = np.random.default_rng(0)
    index = pd.date_range(end=FORMATION, periods=104, freq="W-FRI")
    return pd.DataFrame(rng.normal(0.002, 0.03, (104, len(SYMBOLS))), index=index, columns=SYMBOLS)


@pytest.fixture
def quotes() -> list[Quote]:
    return [
        Quote(symbol=s, price=10.0 + i, currency="GBP" if m == "GB" else "USD",
              fx_to_base=1.0 if m == "GB" else 0.8, listing_country=m, as_of=FORMATION)
        for i, (s, m) in enumerate(zip(SYMBOLS, MARKETS, strict=True))
    ]  # fmt: skip


DAYS = pd.bdate_range("2026-05-04", FORMATION.isoformat())
LATER = pd.bdate_range(FORMATION + timedelta(days=1), "2026-12-11")
CAMPAIGN = "campaign-toy"
ACCEPTED = SYMBOLS  # every name, including the one without a composite


def _closes(symbol: str, n: int, start: float) -> np.ndarray:
    rng = np.random.default_rng(SYMBOLS.index(symbol) + 1)
    return start * np.cumprod(1 + rng.normal(0.001, 0.01, n))


def seed_feed(*, with_later: bool = False, skip: tuple[str, ...] = ()) -> SeededFeed:
    """A feed with bars for every toy symbol through the formation date (and after, if asked) and GBP fx."""
    feed = SeededFeed()
    days = pd.DatetimeIndex(DAYS.append(LATER) if with_later else DAYS)
    for i, symbol in enumerate(SYMBOLS):
        if symbol in skip:
            continue
        closes = _closes(symbol, len(DAYS) + len(LATER), 100.0 + i)
        gbp = symbol.endswith(".L")
        frame = bars(days, closes[: len(days)] * (100 if symbol == "AAA.L" else 1), "GBp" if symbol == "AAA.L" else "GBP" if gbp else "USD")
        feed.prices[symbol] = frame
    all_days = pd.date_range("2026-04-01", "2026-12-31", freq="D")
    feed.fx["GBP"] = pd.DataFrame({"date": all_days, "usd_per_unit": 1.25})
    return feed


@pytest.fixture
def toy_sources(tmp_path: Path) -> Iterator[Callable[[SeededFeed], DuckDBSourceStore]]:
    """Factory of source stores over a feed; every store it made is closed afterwards."""
    made: list[DuckDBSourceStore] = []

    def make(feed: SeededFeed) -> DuckDBSourceStore:
        store = DuckDBSourceStore(
            tmp_path / f"sources{len(made)}.duckdb", InMemoryBlobStore(), {"fx": FX, "prices": PRICES},
            {d: [feed] for d in ("fx", "prices")}, clock=FakeClock(datetime(2027, 1, 5, 12, tzinfo=UTC)),
        )  # fmt: skip
        made.append(store)
        return store

    yield make
    for store in made:
        store.close()


@pytest.fixture
def build_spec(portfolio_spec: PortfolioSpec) -> PortfolioSpec:
    """Small windows so the toy history (30 weeks) covers them; wide caps for 7 names."""
    return portfolio_spec.model_copy(update={
        "cov_window": 20, "dispersion_windows": 2, "dispersion_window_sessions": 5,
        "max_weight": 0.5, "max_names": 5, "sector_cap": None, "min_trade_value": 100.0,
    })  # fmt: skip


@pytest.fixture
def make_campaign(tmp_path: Path) -> Callable[..., Path]:
    """Write a finished campaign into `tmp_path` (the store root) and return the root.

    `scores` is stored as the draw run's `signal_scores` output unless `draw` is False.
    """

    def make(scores: SignalScores, accepted: list[str] = ACCEPTED, *, draw: bool = True, names: list[str] | None = None) -> Path:
        blobs = FileBlobStore(tmp_path / "blobs")
        snapshot_hash = "snap"
        if names is not None:  # a real snapshot whose members carry a name and listing country (holdings import)
            members = [CandidateRef(id=s, attrs={"name": n, "listing_country": m}) for s, n, m in zip(SYMBOLS, names, MARKETS, strict=True)]
            snapshot_hash = blobs.put(PopulationSnapshot(members=sorted(members, key=lambda c: c.id)))
        index = DuckDBRunIndex(tmp_path / "index.duckdb")
        try:
            index.start_campaign(CAMPAIGN, {}, snapshot_hash)
            if draw:
                index.start_run("run-draw", {})
                index.record_node(
                    "run-draw",
                    NodeResult(key=NodeKey(name="signal_scores", candidate=None), status="ok", output_hash=blobs.put(scores)),
                )  # fmt: skip
                index.finish_run("run-draw", "ok")
                index.record_campaign_run(CAMPAIGN, "run-draw", 0, "draw")
            result = CampaignResult(
                campaign_id=CAMPAIGN, snapshot_hash=snapshot_hash, stop_reason="quotas_met",
                accepted=[CandidateRef(id=s) for s in accepted], strata=[], shortfall=[], draws=[],
                decisions=[], run_ids=[], evaluated=len(accepted), llm_cost_usd=0.0,
            )  # fmt: skip
            index.finish_campaign(CAMPAIGN, "ok", blobs.put(result))
        finally:
            index.close()
        return tmp_path

    return make




@pytest.fixture
def config_file(tmp_path: Path, build_spec: PortfolioSpec) -> Callable[..., Path]:
    """Write a campaign YAML (drawing by signal_scores unless `draw` is None) with a `portfolio:` block."""

    def write(*, draw: str | None = "signal_scores", portfolio: bool = True, **block: Any) -> Path:
        spec: dict[str, Any] = {  # a valid CampaignSpec, so lensgraph's own loader accepts the file
            "population": {"name": "toy_population"}, "strata": "kind", "quotas": {"total_min": 3},
            "stages": [{"lenses": ["growth_lens"]}], "acceptance": {"name": "reject_ids"},
            "budget": {"max_evaluated": 100}, "seed": 1,
        }  # fmt: skip
        if draw:
            spec["draw"] = {"node": draw}
        doc: dict[str, Any] = {"registry": "toy.registry:build_registry", "sources": {"catalog": "x:y", "providers": {"prices": ["seeded"], "fx": ["seeded"]}}, "campaign": spec}
        if portfolio:
            doc["portfolio"] = {**build_spec.model_dump(mode="json"), **block}
        path = tmp_path / "cfg" / "campaign.yaml"
        path.parent.mkdir(exist_ok=True)
        path.write_text(yaml.safe_dump(doc))
        return path

    return write


@pytest.fixture(autouse=True)
def _toy_sources(monkeypatch: pytest.MonkeyPatch, toy_sources: Callable[..., DuckDBSourceStore]) -> list[bool]:
    """Replace the CLI's source-store opener with the seeded toy store; the list records each `offline` flag."""
    seen: list[bool] = []

    def opener(config: Path, store_root: Path, *, offline: bool) -> DuckDBSourceStore:
        seen.append(offline)
        return toy_sources(seed_feed())

    monkeypatch.setattr("alpha_nodes.portfolio.build.open_sources", opener)
    return seen


