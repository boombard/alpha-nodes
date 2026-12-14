"""Toy fixtures for the portfolio contracts: 8 symbols over 2 regions and 3 sectors."""

import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd
import pytest
import yaml
from alpha_nodes.datasets import FX, PRICES
from alpha_nodes.portfolio.accounts import Account, AccountSettings, HoldingsSnapshot
from alpha_nodes.portfolio.models import (
    CostModel,
    ExecutionSpec,
    Holding,
    PortfolioSpec,
    Quote,
    SignalEvidence,
    SignalScores,
    SignalSpec,
)
from alpha_nodes.portfolio.pg_store import PortfolioStore
from lensgraph.campaign.models import CampaignResult, PopulationSnapshot
from lensgraph.config import Settings
from lensgraph.plan import NodeKey, NodeResult
from lensgraph.sources import FakeClock, PostgresSourceStore
from lensgraph.store.files import FileBlobStore
from lensgraph.store.location import StoreLocation
from lensgraph.store.memory import InMemoryBlobStore
from lensgraph.store.pg_index import PostgresRunIndex
from lensgraph.types import CandidateRef
from pg_fixtures import open_source_store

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


def toy_cost_model() -> CostModel:
    """The toy cost model (plain function: the UI fixtures and the orders demo build the store outside pytest)."""
    return CostModel(
        buy_bps={"GB": 50.0, "US": 10.0}, sell_bps={"GB": 10.0, "US": 10.0},
        flat_fee={"GB": 5.0, "US": 5.0}, fx_bps=50.0, source="prior:toy",
    )  # fmt: skip


@pytest.fixture
def cost_model() -> CostModel:
    return toy_cost_model()


@pytest.fixture
def portfolio_spec(cost_model: CostModel) -> PortfolioSpec:
    return PortfolioSpec(cost=cost_model)


def toy_signal_specs() -> list[SignalSpec]:
    return [
        SignalSpec(signal_id="mom_12_1", source="peer_distribution", field="mom_12_1"),
        SignalSpec(
            signal_id="earnings_yield",
            source="fundamental_peer_distribution",
            field="earnings_yield",
        ),
    ]


@pytest.fixture
def signal_specs() -> list[SignalSpec]:
    return toy_signal_specs()


def toy_evidence() -> list[SignalEvidence]:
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
def evidence() -> list[SignalEvidence]:
    return toy_evidence()


def toy_signal_scores(signal_specs: list[SignalSpec], evidence: list[SignalEvidence]) -> SignalScores:
    """The toy `SignalScores` over the 8 toy symbols."""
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
def signal_scores(signal_specs: list[SignalSpec], evidence: list[SignalEvidence]) -> SignalScores:
    return toy_signal_scores(signal_specs, evidence)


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


def location_of(root: Path) -> StoreLocation:
    """The store at `root` with the databases the settings name (the autouse `_store_databases` fixture sets them)."""
    return StoreLocation.from_settings(Settings(), root)


def make_toy_sources(dsn: str, feed: SeededFeed) -> PostgresSourceStore:
    """A source store in the database `dsn` over `feed` (plain function: the orders demo builds it outside pytest)."""
    return open_source_store(
        dsn, InMemoryBlobStore(), {"fx": FX, "prices": PRICES},
        {d: [feed] for d in ("fx", "prices")}, clock=FakeClock(datetime(2027, 1, 5, 12, tzinfo=UTC)),
    )  # fmt: skip


@pytest.fixture
def toy_sources(pg_dsn_factory: Callable[[], str]) -> Iterator[Callable[[SeededFeed], PostgresSourceStore]]:
    """Factory of source stores over a feed, each in its own database; every store it made is closed afterwards."""
    made: list[PostgresSourceStore] = []

    def make(feed: SeededFeed) -> PostgresSourceStore:
        store = make_toy_sources(pg_dsn_factory(), feed)
        made.append(store)
        return store

    yield make
    for store in made:
        store.close()


def toy_build_spec(portfolio_spec: PortfolioSpec) -> PortfolioSpec:
    """Small windows so the toy history (30 weeks) covers them; wide caps for 7 names."""
    return portfolio_spec.model_copy(update={
        "cov_window": 20, "dispersion_windows": 2, "dispersion_window_sessions": 5,
        "max_weight": 0.5, "max_names": 5, "sector_cap": None, "min_trade_value": 100.0,
    })  # fmt: skip


@pytest.fixture
def build_spec(portfolio_spec: PortfolioSpec) -> PortfolioSpec:
    return toy_build_spec(portfolio_spec)


def write_campaign(
    root: Path, scores: SignalScores, accepted: list[str] = ACCEPTED, *, draw: bool = True, names: list[str] | None = None,
    config: dict[str, Any] | None = None, location: StoreLocation | None = None,
) -> Path:
    """Write a finished toy campaign into `root` (the store root) and return it.

    The run index it goes to is the settings' (`location_of(root)`) unless `location` is given.

    `scores` is stored as the draw run's `signal_scores` output unless `draw` is False; `names` gives the
    snapshot members a name and listing country (holdings import); `config` is the stored campaign config
    (default empty: fine for routes that never read it, but the campaign view needs a valid `CampaignConfig`).
    """
    blobs = FileBlobStore(root / "blobs")
    snapshot_hash = "snap"
    if names is not None:
        members = [CandidateRef(id=s, attrs={"name": n, "listing_country": m}) for s, n, m in zip(SYMBOLS, names, MARKETS, strict=True)]
        snapshot_hash = blobs.put(PopulationSnapshot(members=sorted(members, key=lambda c: c.id)))
    index = PostgresRunIndex.open((location or location_of(root)).index_dsn)
    try:
        index.start_campaign(CAMPAIGN, config or {}, snapshot_hash)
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
    return root


@pytest.fixture
def make_campaign(tmp_path: Path, _store_databases: StoreLocation) -> Callable[..., Path]:
    """Write a finished campaign into `tmp_path` (the store root) and return the root; see `write_campaign`."""

    def make(scores: SignalScores, accepted: list[str] = ACCEPTED, *, draw: bool = True, names: list[str] | None = None) -> Path:
        return write_campaign(tmp_path, scores, accepted, draw=draw, names=names)

    return make


BROKER_SIDE = {"base_currency", "cost", "min_trade_value", "account_value"}
"""`PortfolioSpec` fields that are not block fields: the account holds them (account value comes from holdings)."""


def toy_account_settings(spec: PortfolioSpec, execution: dict[str, Any] | None = None) -> AccountSettings:
    """The account settings equal to `spec`'s broker-side fields (plus an optional `execution` override)."""
    return AccountSettings(
        base_currency=spec.base_currency, min_trade_value=spec.min_trade_value, cost=spec.cost,
        execution=ExecutionSpec(**(execution or {})),
    )  # fmt: skip


def write_config(
    path: Path, build_spec: PortfolioSpec, *, draw: str | None = "signal_scores", portfolio: bool = True,
    account: str = "toy", **block: Any,
) -> Path:
    """Write a campaign YAML at `path` (drawing by signal_scores unless `draw` is None) with a `portfolio:` block
    naming `account` and holding `build_spec`'s optimiser fields (`block` overrides them)."""
    spec: dict[str, Any] = {  # a valid CampaignSpec, so lensgraph's own loader accepts the file
        "population": {"name": "toy_population"}, "strata": "kind", "quotas": {"total_min": 3},
        "stages": [{"lenses": ["growth_lens"]}], "acceptance": {"name": "reject_ids"},
        "budget": {"max_evaluated": 100}, "seed": 1,
    }  # fmt: skip
    if draw:
        spec["draw"] = {"node": draw}
    doc: dict[str, Any] = {"registry": "toy.registry:build_registry", "sources": {"catalog": "x:y", "providers": {"prices": ["seeded"], "fx": ["seeded"]}}, "campaign": spec}
    if portfolio:
        fields = build_spec.model_dump(mode="json", exclude=BROKER_SIDE)
        doc["portfolio"] = {"account": account, **fields, **block}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(doc))
    return path


@pytest.fixture
def config_file(tmp_path: Path, build_spec: PortfolioSpec, portfolio_store: PortfolioStore) -> Callable[..., Path]:
    """Write a campaign YAML (drawing by signal_scores unless `draw` is None) with a `portfolio:` block.

    The block names the account `toy`, created in the test's database with `build_spec`'s broker-side
    fields; `execution=` sets the account's execution rule, other keywords override block fields.
    """

    def write(*, draw: str | None = "signal_scores", portfolio: bool = True, execution: dict[str, Any] | None = None, **block: Any) -> Path:
        try:
            portfolio_store.get_account("toy")
        except KeyError:
            portfolio_store.create_account("toy", "ig", toy_account_settings(build_spec, execution))
        return write_config(tmp_path / "cfg" / "campaign.yaml", build_spec, draw=draw, portfolio=portfolio, **block)

    return write


@pytest.fixture
def _store_databases(store_env: StoreLocation) -> StoreLocation:
    """Point the settings at this test's databases, so a CLI run with `--store <root>` finds them.

    `make_campaign` and the stores the CLI tests build request it; tests that need no database do not pay for one.
    """
    return store_env


@pytest.fixture(autouse=True)
def _toy_sources(monkeypatch: pytest.MonkeyPatch, toy_sources: Callable[..., PostgresSourceStore]) -> list[bool]:
    """Replace the openers of the source store (from a campaign file, and from a stored campaign config) with the seeded toy store; the list records each `offline` flag."""
    seen: list[bool] = []

    def opener(config: Path, store: StoreLocation, *, offline: bool) -> PostgresSourceStore:
        seen.append(offline)
        return toy_sources(seed_feed())

    def opener_from(raw: Any, store: StoreLocation, *, offline: bool) -> PostgresSourceStore:
        seen.append(offline)
        return toy_sources(seed_feed())

    monkeypatch.setattr("alpha_nodes.portfolio.build.open_sources", opener)
    monkeypatch.setattr("alpha_nodes.portfolio.orders.open_sources_from", opener_from)
    return seen

def toy_snapshot(
    account: Account, holdings: list[Holding], *, as_of: date = FORMATION, account_value: float | None = None,
    created_at: datetime | None = None, snapshot_id: str | None = None, source: Literal["manual", "import"] = "manual",
) -> HoldingsSnapshot:
    """A holdings snapshot of `account` (manual unless `source` says otherwise), with a fresh id unless given."""
    return HoldingsSnapshot(
        snapshot_id=snapshot_id or uuid.uuid4().hex, account_id=account.account_id, as_of=as_of,
        created_at=created_at or datetime.now(UTC), holdings=holdings, account_value=account_value, source=source,
    )  # fmt: skip


@pytest.fixture
def portfolio_store(store_location: StoreLocation) -> Iterator[PortfolioStore]:
    """A `PortfolioStore` on this test's own database (index and finance sets migrated)."""
    store = PortfolioStore.open(store_location)
    yield store
    store.close()


@pytest.fixture
def account(portfolio_store: PortfolioStore, cost_model: CostModel) -> Account:
    """A toy broker account (toy cost model, default settings otherwise)."""
    return portfolio_store.create_account("isa", "ig", AccountSettings(cost=cost_model))
