"""`PortfolioView`: the latest stored portfolio of a campaign as the app shows it (design/frontend.md, Views)."""

from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from alpha_nodes.glossary import FINANCE_GLOSSARY_DIR
from alpha_nodes.portfolio.accounts import AccountSettings
from alpha_nodes.portfolio.models import (
    DROPPED_NOTE,
    NO_COMPOSITE_WHY,
    NO_RETURNS_GAPS_WHY,
    CostModel,
    ExpectedReturns,
    PortfolioResult,
    PortfolioSpec,
    SignalEvidence,
    TargetWeights,
    Trade,
    TradeList,
)
from alpha_nodes.portfolio.pg_store import PortfolioStore
from alpha_nodes.web import routes
from alpha_nodes.web.finance import CONTRACT_MODELS, contract_schema, schema_hash
from alpha_nodes.web.finance.models import PortfolioEmpty, PortfolioView
from alpha_nodes.web.finance.portfolio import build_portfolio_view
from alpha_nodes.web.server.app import create_app
from fastapi.testclient import TestClient
from lensgraph.campaign.models import CampaignResult
from lensgraph.glossary import Glossary
from lensgraph.store.files import FileBlobStore
from lensgraph.store.pg_index import PostgresRunIndex
from lensgraph.types import CandidateRef

Saver = Callable[[PortfolioResult], None]
"""The `save` fixture: store a portfolio of the campaign."""
CAMPAIGN = "pf-campaign"
FORMATION = date(2026, 11, 30)
ATTRS = {
    "AAA.L": {"name": "Alpha plc", "sector": "Financials", "listing_country": "GB", "un_region": "Europe"},
    "BBB": {"name": "Beta Inc", "sector": "Energy", "listing_country": "US", "un_region": "Americas"},
    "CCC.L": {"name": "Gamma plc", "sector": "Energy", "listing_country": "GB"},
    "DDD": {"name": "Delta Inc", "sector": None, "listing_country": "US"},
    "EEE": {"name": "Epsilon Inc", "sector": "Health Care", "listing_country": "US"},
    "FFF": {"name": "Zeta Inc", "sector": "Health Care", "listing_country": "US"},
}
SIGNALS = ["mom_12_1", "earnings_yield"]


def _result(portfolio_id: str = "p1", created: int = 1) -> PortfolioResult:
    """AAA.L (60%) and BBB (30%) held, CCC.L scored but not chosen, DDD without composite, EEE without returns;
    OLD.L, a holding outside the snapshot, sold in full."""
    spec = PortfolioSpec(
        cost=CostModel(buy_bps={"GB": 50.0}, sell_bps={"GB": 10.0}, flat_fee={"GB": 5.0}, source="prior:toy")
    )
    expected = ExpectedReturns(
        formation_date=FORMATION, symbols=["AAA.L", "BBB", "CCC.L"], mu=[0.01, 0.02, 0.005],
        composite=[0.5, 0.9, 0.2], scale=0.03, coverage=[2, 1, 2],
        contributions={"mom_12_1": [0.006, 0.02, 0.003], "earnings_yield": [0.004, 0.0, 0.002]},
        flags={"AAA.L": ["prior_used"], "BBB": ["no_rank:earnings_yield", "ic_unmeasured:earnings_yield"], "CCC.L": []},
    )  # fmt: skip
    target = TargetWeights(
        formation_date=FORMATION, policy="mean_variance", weights={"AAA.L": 0.6, "BBB": 0.3, "CCC.L": 0.0},
        cash=0.1, solver_status="optimal", ex_ante_vol=0.15, binding=["max_weight:AAA.L"],
    )  # fmt: skip
    trades = TradeList(
        trades=[
            Trade(symbol="OLD.L", side="sell", shares=40.0, price=5.0, currency="GBP", value_base=200.0, cost_base=0.0),
            Trade(symbol="AAA.L", side="buy", shares=12.3456, price=10.0, currency="GBP", value_base=30_000.0, cost_base=155.0),
            Trade(symbol="BBB", side="buy", shares=100.0, price=150.0, currency="USD", value_base=15_000.0, cost_base=20.0),
        ],
        skipped=[], total_cost_base=175.0, turnover=0.9,
    )  # fmt: skip
    evidence = [
        SignalEvidence(signal_id="mom_12_1", market="GB", status="measured", ic_mean=0.04, ic_se=0.01,
                       window_end=date(2025, 12, 31), source="lab:signal-lab-momentum"),
        SignalEvidence(signal_id="earnings_yield", market="GB", status="prior", ic_mean=0.02,
                       window_end=date(2025, 12, 31), source="prior:half-of-momentum-ic"),
        SignalEvidence(signal_id="earnings_yield", market="US", status="unmeasured", ic_mean=0.0,
                       window_end=date(2025, 12, 31), source=""),
    ]  # fmt: skip
    return PortfolioResult(
        portfolio_id=portfolio_id, campaign_id=CAMPAIGN, created_at=datetime(2026, 12, 1, created, tzinfo=UTC),
        formation_date=FORMATION, spec=spec, scores_effective_date=FORMATION, expected=expected, target=target,
        trades=trades, evidence=evidence,
        notes=[
            "Survivorship: the universe is today's listings.",
            "prior used: earnings_yield in GB (prior:half-of-momentum-ic)",
            DROPPED_NOTE.format(symbol="DDD", why=NO_COMPOSITE_WHY),
            DROPPED_NOTE.format(symbol="EEE", why=NO_RETURNS_GAPS_WHY),
        ],
    )  # fmt: skip


@pytest.fixture
def store(tmp_path: Path, store_location) -> Path:
    """A finished campaign (snapshot with attrs; accepted: every name but FFF's rival ordering) and no portfolio yet."""
    from lensgraph.campaign.models import PopulationSnapshot

    blobs = FileBlobStore(tmp_path / "blobs")
    members = [CandidateRef(id=i, attrs=a) for i, a in sorted(ATTRS.items())]
    snapshot_hash = blobs.put(PopulationSnapshot(members=members))
    index = PostgresRunIndex.open(store_location.index_dsn)
    try:
        index.start_campaign(CAMPAIGN, {}, snapshot_hash)
        result = CampaignResult(
            campaign_id=CAMPAIGN, snapshot_hash=snapshot_hash, stop_reason="quotas_met",
            accepted=[CandidateRef(id=i) for i in ("AAA.L", "BBB", "CCC.L", "DDD", "EEE")],
            strata=[], shortfall=[], draws=[], decisions=[], run_ids=[], evaluated=5, llm_cost_usd=0.0,
        )  # fmt: skip
        index.finish_campaign(CAMPAIGN, "ok", blobs.put(result))
    finally:
        index.close()
    return tmp_path


@pytest.fixture
def save(store: Path, store_location) -> Iterator[Saver]:
    """`save(result)`: store the portfolio of the campaign under a test account (the campaign exists once `store` does)."""
    portfolios = PortfolioStore.open(store_location)
    account = portfolios.create_account("pf", "ig", AccountSettings(cost=_result().spec.cost))
    yield lambda result: portfolios.save_portfolio(result, account.account_id, {})
    portfolios.close()


@pytest.fixture
def build(store: Path, store_location) -> Callable[[], PortfolioView | PortfolioEmpty]:
    def run() -> PortfolioView | PortfolioEmpty:
        index = PostgresRunIndex.open(store_location.index_dsn)
        try:
            return build_portfolio_view(CAMPAIGN, store_location, index)
        finally:
            index.close()

    return run


def _view(build: Callable[[], PortfolioView | PortfolioEmpty]) -> PortfolioView:
    view = build()
    assert isinstance(view, PortfolioView)
    return view


def test_portfolio_view_rows_and_summary(save: Saver, store: Path, build: Callable[[], PortfolioView | PortfolioEmpty]) -> None:
    save(_result())
    view = _view(build)
    assert [r.symbol for r in view.rows] == ["AAA.L", "BBB"]  # held only, largest weight first
    a, b = view.rows
    assert (a.name, a.listing_country, a.sector, a.region) == ("Alpha plc", "GB", "Financials", "Europe")
    assert b.region == "Americas"
    assert a.weight.raw == 0.6 and a.weight.display == "60.0%"
    assert a.mu_monthly.raw == 0.01 and a.mu_monthly.display == "1.0%" and a.mu_annual.raw == pytest.approx(1.01**12 - 1)
    assert a.composite.raw == 0.5
    assert {c.signal_id: c.value.raw for c in a.contributions} == {"mom_12_1": 0.006, "earnings_yield": 0.004}
    assert a.flags == ["prior_used"] and b.flags == ["no_rank:earnings_yield", "ic_unmeasured:earnings_yield"]
    assert a.trade is not None and a.trade.side == "buy"
    assert isinstance(a.trade.shares, float) and a.trade.shares == 12.3456 and a.trade.shares_display == "12.3456"
    assert b.trade is not None and b.trade.shares_display == "100"  # trailing zeros trimmed
    s = view.summary
    assert (s.formation_date, s.policy, s.names_held) == (FORMATION, "mean_variance", 2)
    assert s.ex_ante_vol.raw == 0.15 and s.cash.raw == 0.1
    assert {w.label: w.weight.raw for w in s.sector_weights} == {"Financials": 0.6, "Energy": 0.3}
    assert {w.label: w.weight.raw for w in s.region_weights} == {"Europe": 0.6, "Americas": 0.3}
    assert s.total_trade_cost.raw == 175.0 and s.turnover.raw == 0.9
    assert s.binding == ["max_weight:AAA.L"] and s.portfolio_id == "p1"


def test_trade_list_includes_full_exits_in_stored_order(save: Saver, store: Path, build: Callable[[], PortfolioView | PortfolioEmpty]) -> None:
    """A holding with no target weight has no `rows` entry, but its sell must still be in the trade list."""
    save(_result())
    view = _view(build)
    assert [(t.symbol, t.trade.side, t.exit) for t in view.trades] == [
        ("OLD.L", "sell", True), ("AAA.L", "buy", False), ("BBB", "buy", False),
    ]
    old = view.trades[0]
    assert old.name is None and old.trade.shares_display == "40"
    assert view.trades[1].name == "Alpha plc"
    assert "OLD.L" not in {r.symbol for r in view.rows}


def test_not_held_accepted_names_listed_with_reason(save: Saver, store: Path, build: Callable[[], PortfolioView | PortfolioEmpty]) -> None:
    save(_result())
    reasons = {n.symbol: n.reason for n in _view(build).not_held}
    assert set(reasons) == {"CCC.L", "DDD", "EEE"}
    assert reasons["CCC.L"] == "not chosen by the optimiser"
    assert reasons["DDD"] == NO_COMPOSITE_WHY
    assert reasons["EEE"].startswith("no returns") and NO_RETURNS_GAPS_WHY in reasons["EEE"]


def test_evidence_rows_show_prior_status(save: Saver, store: Path, build: Callable[[], PortfolioView | PortfolioEmpty]) -> None:
    save(_result())
    view = _view(build)
    by = {(e.signal_id, e.market): e for e in view.evidence}
    assert by[("mom_12_1", "GB")].status == "measured" and by[("mom_12_1", "GB")].ic.raw == 0.04
    prior = by[("earnings_yield", "GB")]
    assert prior.status == "prior" and prior.source == "prior:half-of-momentum-ic" and prior.window_end == date(2025, 12, 31)
    assert by[("earnings_yield", "US")].status == "unmeasured"
    assert view.notes == _result().notes  # verbatim


def test_empty_state_has_build_command(build: Callable[[], PortfolioView | PortfolioEmpty]) -> None:
    empty = build()
    assert isinstance(empty, PortfolioEmpty)
    assert empty.campaign_id == CAMPAIGN
    assert empty.command == f"alpha-nodes portfolio <config> --campaign {CAMPAIGN}"


def test_latest_portfolio_wins(save: Saver, store: Path, build: Callable[[], PortfolioView | PortfolioEmpty]) -> None:
    save(_result("old", 1))
    save(_result("new", 2))
    assert _view(build).summary.portfolio_id == "new"


def test_column_terms_exist_in_glossary(save: Saver, store: Path, build: Callable[[], PortfolioView | PortfolioEmpty]) -> None:
    save(_result())
    ids = {e.id for e in Glossary.load(FINANCE_GLOSSARY_DIR).export().entries}
    terms = _view(build).terms
    assert terms and set(terms.values()) <= ids
    assert terms["prior"] == "information-coefficient-prior"


def test_route_returns_view_and_empty(save: Saver, store: Path, store_location) -> None:
    client = TestClient(create_app(store_location))
    url = routes.PORTFOLIO.format(campaign_id=CAMPAIGN)
    empty = client.get(url)
    assert empty.status_code == 200 and empty.json()["kind"] == "empty"
    PortfolioEmpty.model_validate(empty.json())
    save(_result())
    full = client.get(url)  # a portfolio built after the first request shows at once (no stale cache)
    assert full.status_code == 200 and full.json()["kind"] == "portfolio"
    assert PortfolioView.model_validate(full.json()).summary.portfolio_id == "p1"
    assert client.get(routes.PORTFOLIO.format(campaign_id="nope")).status_code == 404


def test_view_contract_schema_hash_updated() -> None:
    assert PortfolioView in CONTRACT_MODELS and PortfolioEmpty in CONTRACT_MODELS
    schema = contract_schema()
    assert {"PortfolioView", "PortfolioEmpty"} <= set(schema)
    assert len(schema_hash()) == 16
    generated = (Path(__file__).resolve().parents[3] / "alpha-nodes-ui/src/generic/types/contracts.ts").read_text()
    assert schema_hash() in generated.splitlines()[0] and "export interface PortfolioView" in generated


def test_server_never_fetches_for_portfolio(save: Saver, store: Path, store_location) -> None:
    """Serving a portfolio opens no source store: no raw-blob directory appears and the stored files are untouched."""
    save(_result())
    before = sorted((p.name, p.stat().st_mtime_ns) for p in store.rglob("*") if p.is_file())
    TestClient(create_app(store_location)).get(routes.PORTFOLIO.format(campaign_id=CAMPAIGN))
    after = sorted((p.name, p.stat().st_mtime_ns) for p in store.rglob("*") if p.is_file())
    assert not (store / "raw").exists()
    assert after == before
