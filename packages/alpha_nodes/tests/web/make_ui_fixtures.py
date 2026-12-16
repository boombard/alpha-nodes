"""Write the UI's vitest fixtures (`packages/alpha-nodes-ui/fixtures/*.json`) with the real builders.

    uv run python packages/alpha_nodes/tests/web/make_ui_fixtures.py

`run-view.json` is the toy run's `RunView`, `runs.json` the `RunListItem`s of the toy run and of
the replayed finance campaign's runs, `campaign-view.json` / `campaign-table.json` that campaign's
`CampaignView` and `CampaignTable`, `campaigns.json` its `CampaignListItem` (the list page's
fixture, with a stalled copy added), `company-accepted.json` / `company-price-reject.json` / `company-metric-reject.json` the
`CompanyView`s of BP.L (accepted), SAP.DE (rejected at the price gate) and VOD.L (metric gate), `portfolio.json` / `portfolio-empty.json` the `PortfolioView` of a hand-built one-name portfolio of that campaign (BP.L held, the rest not; OLD.L, a holding with no target, sold in full) and the `PortfolioEmpty` of a store without one, `orders-page.json` / `orders-page-empty.json` the `OrderTicketPage` with a hand-built ticket (a GBp sell, a USD buy with the `no range` flag, a skipped trade, a negative worst case) and with none (import disabled), `accounts.json` the `AccountView`s of two accounts (`fixture`, the orders page's, and `isa` with a fractional US entry), `holdings-draft.json` a `HoldingsDraftView` with one row of each status, `glossary.json` the finance glossary export, `backtests.json` / `backtest.json` the `BacktestListView` and `BacktestView` of a hand-built two-arm, 18-month report saved in a temp store (`python make_ui_fixtures.py backtests` rewrites only these two), `routes.json` the API path table. Python checks each fixture
validates against its model (`test_ui_fixtures.py`), not byte equality: timestamps differ per build.
"""

import importlib
import json
import sys
import tempfile
import types
from datetime import UTC, datetime
from pathlib import Path

TESTS = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parents[3] / "alpha-nodes-ui" / "fixtures"


def _builders() -> types.ModuleType:
    """Import `web/conftest.py` (the store builders) outside pytest, as package `_atests.web`."""
    sys.path[:0] = [str(TESTS), str(TESTS.parents[1] / "lensgraph" / "tests")]
    pkg = types.ModuleType("_atests")
    pkg.__path__ = [str(TESTS)]
    sys.modules["_atests"] = pkg
    return importlib.import_module("_atests.web.conftest")


def _run_items(store, campaign_id: str | None):
    """The `RunListItem` of every run in `store` (a `StoreLocation`), read through the real builder."""
    from alpha_nodes.web.views import SourceNote, run_list_item
    from lensgraph.store.pg_index import PostgresRunIndex

    source = SourceNote(origin="index", live=False, stalled=False, last_activity=None, note=None)
    index = PostgresRunIndex.open(store.index_dsn)
    try:
        links = {}
        if campaign_id:
            links = {link.run_id: campaign_id for link in index.campaign_runs(campaign_id)}
        return [
            run_list_item(r.run_id, index, campaign_id=links.get(r.run_id), source=source)
            for r in index.list_runs()
        ]
    finally:
        index.close()


def _campaign_fixtures(store, campaign_id: str):
    """The finance campaign's `CampaignView`, `CampaignTable` and `CampaignListItem`s (real builders)."""
    from alpha_nodes.glossary import FINANCE_GLOSSARY_DIR
    from alpha_nodes.registry import build_registry
    from alpha_nodes.web.finance.table import COLUMNS, build_campaign_table
    from alpha_nodes.web.views import SourceNote, build_campaign_view, campaign_list_item
    from lensgraph.glossary import Glossary, contract_model
    from lensgraph.store.files import FileBlobStore
    from lensgraph.store.pg_index import PostgresRunIndex

    source = SourceNote(origin="index", live=False, stalled=False, last_activity=None, note=None)
    glossary, registry = Glossary.load(FINANCE_GLOSSARY_DIR), build_registry()
    terms: dict[str, str] = {}
    for column in COLUMNS:
        node, _, field = column.source.partition(".")
        if column.source.startswith("attrs.") or (model := contract_model(registry.get(node).output)) is None:
            continue
        if term := glossary.term_for(model, field):
            terms[f"{model.__name__}.{field}"] = term
    index = PostgresRunIndex.open(store.index_dsn)
    blobs = FileBlobStore(store.blobs_dir)
    try:
        view = build_campaign_view(campaign_id, index, index, blobs, source=source)
        table = build_campaign_table(
            campaign_id, index, index, blobs, registry, terms, glossary.export(), source=source
        )
    finally:
        index.close()
    item = campaign_list_item(view)
    stalled_source = source.model_copy(update={"stalled": True, "last_activity": datetime(2026, 12, 5, 10, tzinfo=UTC)})
    stalled = item.model_copy(
        update={"campaign_id": "stalled-campaign", "status": "running", "finished_at": None,
                "started_at": datetime(2026, 12, 6, 9, tzinfo=UTC), "source": stalled_source}
    )
    return view, table, [stalled, item]


def _company_fixtures(store, campaign_id: str):
    """`CompanyView`s of an accepted company (BP.L), one rejected at the price gate (SAP.DE) and one at the metric gate (VOD.L)."""
    from alpha_nodes.glossary import FINANCE_GLOSSARY_DIR
    from alpha_nodes.registry import build_registry
    from alpha_nodes.web.finance import build_company_view
    from alpha_nodes.web.views import SourceNote
    from lensgraph.glossary import Glossary
    from lensgraph.store.files import FileBlobStore
    from lensgraph.store.pg_index import PostgresRunIndex

    source = SourceNote(origin="index", live=False, stalled=False, last_activity=None, note=None)
    glossary, registry = Glossary.load(FINANCE_GLOSSARY_DIR).export(), build_registry()
    index = PostgresRunIndex.open(store.index_dsn)
    blobs = FileBlobStore(store.blobs_dir)
    try:
        return {
            name: build_company_view(
                campaign_id, candidate, index, index, blobs, registry,
                store=store, glossary=glossary, source=source,
            )
            for name, candidate in (("company-accepted", "BP.L"), ("company-price-reject", "SAP.DE"), ("company-metric-reject", "VOD.L"))
        }
    finally:
        index.close()


def _portfolio_fixtures(store, campaign_id: str):
    """`PortfolioEmpty` first, then (after saving a hand-built portfolio of BP.L, with an exit of OLD.L, into the store) the `PortfolioView`."""
    from datetime import date

    from alpha_nodes.portfolio.accounts import AccountSettings
    from alpha_nodes.portfolio.models import (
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
    from alpha_nodes.web.finance.portfolio import build_portfolio_view
    from lensgraph.store.pg_index import PostgresRunIndex

    def build():
        index = PostgresRunIndex.open(store.index_dsn)
        try:
            return build_portfolio_view(campaign_id, store, index)
        finally:
            index.close()

    empty = build()
    formation = date(2026, 11, 30)
    cost = CostModel(buy_bps={"GB": 50.0}, sell_bps={"GB": 10.0}, flat_fee={"GB": 5.0}, source="prior:fixture")
    portfolios = PortfolioStore.open(store)
    account = portfolios.create_account("fixture", "ig", AccountSettings(cost=cost))
    portfolios.save_portfolio(PortfolioResult(
        portfolio_id="fixture", campaign_id=campaign_id, created_at=datetime(2026, 12, 1, 9, tzinfo=UTC),
        formation_date=formation, spec=PortfolioSpec(cost=cost), scores_effective_date=formation,
        expected=ExpectedReturns(
            formation_date=formation, symbols=["BP.L"], mu=[0.01], composite=[0.6], scale=0.02, coverage=[1],
            contributions={"mom_12_1": [0.01]}, flags={"BP.L": ["prior_used", "no_rank:earnings_yield"]},
        ),
        target=TargetWeights(
            formation_date=formation, policy="mean_variance", weights={"BP.L": 0.1}, cash=0.9,
            solver_status="optimal", ex_ante_vol=0.2, binding=["max_weight:BP.L"],
        ),
        trades=TradeList(
            trades=[
                Trade(symbol="OLD.L", side="sell", shares=40.0, price=5.0, currency="GBP", value_base=200.0, cost_base=0.0),
                Trade(symbol="BP.L", side="buy", shares=1000.5, price=4.5, currency="GBP", value_base=5000.0, cost_base=30.0),
            ],
            skipped=[], total_cost_base=30.0, turnover=0.1,
        ),
        evidence=[
            SignalEvidence(signal_id="mom_12_1", market="GB", status="measured", ic_mean=0.04, ic_se=0.01,
                           window_end=date(2025, 12, 31), source="lab:fixture"),
            SignalEvidence(signal_id="earnings_yield", market="GB", status="prior", ic_mean=0.02,
                           window_end=date(2025, 12, 31), source="prior:fixture"),
        ],
        notes=["Survivorship: fixture note.", "prior used: earnings_yield in GB (prior:fixture)"],
    ), account.account_id, {})  # fmt: skip
    portfolios.close()
    return empty, build()


def _orders_fixtures(location, campaign_id: str):
    """(`OrderTicketPage` with a hand-built ticket, `OrderTicketPage` without one, `HoldingsDraftView`) over the saved fixture portfolio."""
    from datetime import date
    from unittest import mock

    from alpha_nodes.portfolio.holdings_import import DraftRow, HoldingsDraft
    from alpha_nodes.portfolio.models import (
        ExecutionSpec,
        Holding,
        Order,
        OrderTicket,
        SkippedTrade,
        Trade,
        TradeList,
    )
    from alpha_nodes.portfolio.orders import PLACEMENT_NOTE
    from alpha_nodes.portfolio.pg_store import PortfolioStore
    from alpha_nodes.web.finance.holdings import (
        Draft,
        build_draft_view,
        build_orders_page,
        cli_commands,
    )
    from lensgraph.llm import LLMProfile, ProfileRegistry

    toy = importlib.import_module("_atests.portfolio.conftest")
    as_of = date(2026, 12, 1)
    trades = TradeList(
        trades=[
            Trade(symbol="BP.L", side="sell", shares=500, price=4.55, currency="GBP", value_base=2275.0, cost_base=7.3),
            Trade(symbol="AAPL", side="buy", shares=12, price=190.0, currency="USD", value_base=1824.0, cost_base=6.8),
        ],
        skipped=[SkippedTrade(symbol="SAP.DE", reason="below the minimum trade value")], total_cost_base=14.1, turnover=0.18,
    )  # fmt: skip
    ticket = OrderTicket(
        ticket_id="fixtureticket01", campaign_id=campaign_id, portfolio_id="fixture", account_value=50_000.0, as_of=as_of,
        orders=[
            Order(symbol="BP.L", side="sell", order_type="limit", shares=500, level=4.5, level_display=450.12, display_unit="GBp",
                  expiry="day", offset_bps=105.0, close=4.55, as_of=as_of, flags=[]),
            Order(symbol="AAPL", side="buy", order_type="limit", shares=12, level=193.8, level_display=193.8, display_unit="USD",
                  expiry="day", offset_bps=200.0, close=190.0, as_of=as_of, flags=["no range"]),
        ],
        skipped=trades.skipped, trades=trades, cash_left_base=120.0, worst_case_cash_base=-35.5,
        notes=[PLACEMENT_NOTE, "worst case: if every order fills at its limit, cash is short by 35.50 GBP", "no close for XYZ within 14 days"],
        execution=ExecutionSpec(),
    )  # fmt: skip
    portfolios = PortfolioStore.open(location)
    try:
        account = portfolios.get_account("fixture")  # created with the fixture portfolio
        snapshot = toy.toy_snapshot(account, [Holding(symbol="BP.L", shares=500)], as_of=as_of, account_value=50_000.0)
        portfolios.save_holdings(snapshot)
        portfolios.save_ticket(ticket, snapshot.snapshot_id, account.account_id)
    finally:
        portfolios.close()
    registry = ProfileRegistry({"dev": LLMProfile(name="dev", model="test")}, model_overrides={"dev": object()})  # no key needed
    portfolios = PortfolioStore.open(location)
    try:
        with mock.patch("alpha_nodes.portfolio.holdings_import.default_registry", lambda: registry):
            page = build_orders_page(campaign_id, portfolios)
            empty = build_orders_page("no-ticket-yet", portfolios)
    finally:
        portfolios.close()
    stamp = datetime(2026, 12, 1, 9, tzinfo=UTC)  # the account's id and times are generated: pin them so the fixture is stable
    pinned = {"account_id": "fixtureaccount", "created_at": stamp, "updated_at": stamp}
    assert page.account is not None and empty.account is not None
    page = page.model_copy(update={"account": page.account.model_copy(update=pinned)})
    empty = empty.model_copy(update={
        "campaign_id": campaign_id, "commands": cli_commands(campaign_id), "account": empty.account.model_copy(update=pinned),
    })
    rows = [
        DraftRow(name_shown="Foxtrot Inc", quantity=20, value=3800.0, currency="GBP", row_text="Foxtrot Inc 20 3,800.00", symbol="FFF",
                 status="ok", matched_by="name", close=190.0, gap=0.0, value_at_close=3800.0),
        DraftRow(name_shown="Odd Name Ltd", quantity=5, row_text="Odd Name Ltd 5", status="unmatched", note="no symbol matches this name"),
        DraftRow(name_shown="BP PLC", quantity=100, value=500.0, currency="GBP", row_text="BP PLC 100 500.00 GBP", symbol="BP.L",
                 status="value_mismatch", matched_by="alias", close=4.55, gap=0.1, value_at_close=455.0,
                 note="printed 500.00, close implies 455.00 GBP"),
        DraftRow(name_shown="Hotel Group", quantity=7, row_text="Hotel Group 7", symbol="HHH", status="no_quote", matched_by="name",
                 note="no recent close"),
    ]  # fmt: skip
    entry = Draft(
        campaign_id=campaign_id, account_id="fixtureaccount", draft=HoldingsDraft(rows=rows), quotes={}, image_hashes=[], meta={},
        expires_at=datetime(2026, 12, 1, 13, tzinfo=UTC),
    )  # fmt: skip
    members = {"BP.L": "BP p.l.c.", "FFF": "Foxtrot Inc", "HHH": "Hotel Group"}
    draft = build_draft_view("fixturedraft01", entry, "GBP", members)
    return page, empty, draft


def _account_fixtures() -> list:
    """The `AccountView`s of `fixture` (the orders page's account, same settings) and `isa` (toy costs, a fractional US entry, a smaller minimum trade).

    Built from `AccountSettings` without a store, with pinned ids and times so the file is stable.
    """
    from alpha_nodes.portfolio.accounts import Account, AccountSettings
    from alpha_nodes.portfolio.models import CostModel
    from alpha_nodes.web.finance.holdings import account_view

    toy = importlib.import_module("_atests.portfolio.conftest")
    fixture_cost = CostModel(buy_bps={"GB": 50.0}, sell_bps={"GB": 10.0}, flat_fee={"GB": 5.0}, source="prior:fixture")
    isa_cost = toy.toy_cost_model().model_copy(update={"fractional": {"US": True}, "source": "prior:isa"})
    stamp = datetime(2026, 12, 1, 9, tzinfo=UTC)
    specs = [
        ("fixtureaccount", "fixture", AccountSettings(cost=fixture_cost)),
        ("isaaccount", "isa", AccountSettings(cost=isa_cost, min_trade_value=250.0)),
    ]
    return [
        account_view(Account(account_id=i, name=n, broker="ig", settings=st, created_at=stamp, updated_at=stamp))
        for i, n, st in specs
    ]


def _backtest_fixtures() -> tuple:
    """The `BacktestListView` and `BacktestView` of a hand-built report (two arms, a benchmark, 18 months, three symbols).

    Saved with `save_backtest` into a temp store and read back through the view builders, with a pinned creation time
    so the file is stable.
    """
    from datetime import date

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
    )  # fmt: skip
    from alpha_nodes.backtest.storage import save_backtest
    from alpha_nodes.portfolio.models import BlendSpec, CostModel, PortfolioSpec, SignalSpec
    from alpha_nodes.web.finance.backtests import build_backtest_list, load_backtest_view

    cost = CostModel(buy_bps={"GB": 50.0}, sell_bps={"GB": 10.0}, flat_fee={"GB": 5.0}, source="prior:fixture")
    portfolio = PortfolioSpec(cost=cost)
    spec = BacktestSpec(
        markets=[BacktestMarket(name="GB", calendar_mic="XLON", symbols=["AAA.L", "BBB.L", "CCC.L"])],
        history_start=date(2005, 1, 1), start=date(2010, 1, 1),
        signals=[SignalSpec(signal_id="mom", source="peer_distribution", field="mom_12_1")],
        min_peers=5, evidence=EvidenceSpec(), blend=BlendSpec(),
        candidates=CandidateSpec(mode="quota", per_region={"Europe": 24}), portfolio=portfolio,
        arms=[ArmSpec(name="base"), ArmSpec(name="tight", portfolio_overrides={"max_weight": 0.07})],
    )  # fmt: skip
    dates = [date(2010 + (m // 12), m % 12 + 1, 28) for m in range(18)]
    wiggle = [0.03, -0.02, 0.015, 0.04, -0.06, 0.02, 0.01, -0.015, 0.025, 0.03, -0.04, 0.02, 0.01, 0.035, -0.03, 0.02, 0.015, -0.01]

    def months(scale: float, weights: dict[str, float]) -> list[MonthRecord]:
        return [
            MonthRecord(
                formation_date=d, weights=weights if i % 2 == 0 else {"AAA.L": 0.5, "CCC.L": 0.3},
                previous_weights={"AAA.L": 0.5, "BBB.L": 0.2} if i == 0 else weights,
                candidates={"AAA.L": 0.9, "BBB.L": 0.4, "CCC.L": 0.2}, cash=0.2, n_candidates=3, buy_turnover=0.1,
                sell_turnover=0.1, cost=0.001, gross_return=scale * w + 0.001, net_return=scale * w, binding=["max_weight"],
                solver_status="optimal",
            )
            for i, (d, w) in enumerate(zip(dates, wiggle, strict=True))
        ]  # fmt: skip

    def arm(name: str, scale: float, weights: dict[str, float]) -> ArmSeries:
        blend, candidates, resolved = spec.resolved(next(a for a in spec.arms if a.name == name))
        return ArmSeries(arm=name, blend=blend, candidates=candidates, portfolio=resolved, months=months(scale, weights))

    def row(series: str, ret: float, dd: float) -> PerformanceRow:
        return PerformanceRow(
            series=series, versus="screen_equal", months=18, ann_return=ret, ann_vol=0.15, sharpe=ret / 0.15,
            max_drawdown=dd, ann_turnover=2.4, ann_cost=0.01, active_mean=0.002, active_t=1.4, active_p=0.17,
            active_nu=17, holm_p=0.3, tier=None,
        )  # fmt: skip

    report = BacktestReport(
        config_name="demo", spec=spec, created_at=datetime(2026, 12, 15, 12, tzinfo=UTC),
        arms=[arm("base", 1.0, {"AAA.L": 0.6, "BBB.L": 0.2}), arm("tight", 0.8, {"AAA.L": 0.4, "BBB.L": 0.3, "CCC.L": 0.1})],
        benchmarks=[BenchmarkSeries(name="screen_equal", dates=dates, returns=[0.6 * w for w in wiggle])],
        rows=[row("base", 0.12, -0.08), row("tight", 0.09, -0.06)],
        symbols={
            "AAA.L": SymbolInfo(listing_country="GB", region="Europe", sector="Energy", currency="GBP", market="GB"),
            "BBB.L": SymbolInfo(listing_country="GB", region="Europe", sector="Financials", currency="GBP", market="GB"),
            "CCC.L": SymbolInfo(listing_country="GB", region="Europe", sector=None, currency="GBP", market="GB"),
        },
        coverage=[CoverageSummary(market="GB", members=3, excluded={"no_prices": 0}, late_starts=0)],
        notes=["base: 2 months were solved with a relaxed constraint"],
    )  # fmt: skip
    with tempfile.TemporaryDirectory() as tmp:
        save_backtest(report, Path(tmp))
        return build_backtest_list(Path(tmp)), load_backtest_view(Path(tmp), report.id)


def _write_backtests(out: Path) -> None:
    """Write `backtests.json` and `backtest.json`."""
    listing, view = _backtest_fixtures()
    (out / "backtests.json").write_text(listing.model_dump_json(indent=1) + "\n")
    (out / "backtest.json").write_text(view.model_dump_json(indent=1) + "\n")


def main(out: Path = OUT) -> None:
    """Build the toy and finance stores in temp dirs and write the three fixture files."""
    from alpha_nodes.glossary import FINANCE_GLOSSARY_DIR
    from alpha_nodes.web import routes
    from alpha_nodes.web.views import SourceNote, build_run_view
    from lensgraph.glossary import Glossary
    from lensgraph.store.files import FileBlobStore
    from lensgraph.store.pg_index import PostgresRunIndex

    glossary = Glossary.load(FINANCE_GLOSSARY_DIR).export()
    builders = _builders()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        from lensgraph.config import Settings
        from lensgraph.store.location import StoreLocation
        from scratch_db import scratch_dsn  # pyright: ignore[reportMissingImports]

        settings = Settings()
        toy_dsn, finance_dsn = scratch_dsn(settings.pg_url), scratch_dsn(settings.pg_url)  # scratch databases on the server LENSGRAPH_PG_URL names

        def place(name: str, dsn: str) -> StoreLocation:
            return StoreLocation.from_settings(settings, Path(tmp) / name).model_copy(update={"index_dsn": dsn, "sources_dsn": dsn})

        toy = builders.build_toy_run_store(place("toy", toy_dsn))
        finance = builders.build_finance_campaign_store(place("finance", finance_dsn))
        source = SourceNote(origin="index", live=False, stalled=False, last_activity=None, note=None)
        index = PostgresRunIndex.open(toy.location.index_dsn)
        try:
            assert toy.run_id is not None
            view = build_run_view(toy.run_id, index, FileBlobStore(toy.location.blobs_dir), source=source)
        finally:
            index.close()
        campaign_view, campaign_table, campaigns = _campaign_fixtures(finance.location, finance.campaign_id)
        companies = _company_fixtures(finance.location, finance.campaign_id)
        portfolio_empty, portfolio = _portfolio_fixtures(finance.location, finance.campaign_id)
        orders_page, orders_empty, holdings_draft = _orders_fixtures(finance.location, finance.campaign_id)
        runs = [*_run_items(toy.location, None), *_run_items(finance.location, finance.campaign_id)]

    def write(name: str, text: str) -> None:
        (out / f"{name}.json").write_text(text + "\n")

    write("run-view", view.model_dump_json(indent=1))
    write("runs", json.dumps([r.model_dump(mode="json") for r in runs], indent=1))
    write("campaign-view", campaign_view.model_dump_json(indent=1))
    write("campaign-table", campaign_table.model_dump_json(indent=1))
    for name, company in companies.items():
        write(name, company.model_dump_json(indent=1))
    write("portfolio-empty", portfolio_empty.model_dump_json(indent=1))
    write("portfolio", portfolio.model_dump_json(indent=1))
    write("orders-page", orders_page.model_dump_json(indent=1))
    write("orders-page-empty", orders_empty.model_dump_json(indent=1))
    write("accounts", json.dumps([a.model_dump(mode="json") for a in _account_fixtures()], indent=1))
    write("holdings-draft", holdings_draft.model_dump_json(indent=1))
    write("glossary", glossary.model_dump_json(indent=1))
    _write_backtests(out)
    write("campaigns", json.dumps([c.model_dump(mode="json") for c in campaigns], indent=1))
    write(
        "routes",
        json.dumps(
            {n: v for n, v in vars(routes).items() if n.isupper() and isinstance(v, str)}, indent=1
        ),
    )
    print(f"wrote fixtures to {out}")


if __name__ == "__main__":
    if sys.argv[1:] == ["backtests"]:
        _write_backtests(OUT)
    else:
        main()
