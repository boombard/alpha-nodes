"""`PortfolioStore` on a real (throwaway) Postgres: migration, accounts, holdings, portfolios, tickets, notices."""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from alpha_nodes.db import FINANCE_MIGRATIONS
from alpha_nodes.portfolio.accounts import Account, AccountSettings, HoldingsSnapshot
from alpha_nodes.portfolio.models import (
    CostModel,
    ExecutionSpec,
    ExpectedReturns,
    Holding,
    Order,
    OrderTicket,
    PortfolioError,
    PortfolioResult,
    PortfolioSpec,
    TargetWeights,
    TradeList,
)
from alpha_nodes.portfolio.pg_store import PortfolioStore
from lensgraph.db.engine import make_engine
from lensgraph.db.migrate import INDEX_MIGRATIONS, current_revision
from lensgraph.store.location import StoreLocation
from lensgraph.store.pg_index import PostgresRunIndex
from pg_fixtures import fetch_rows
from sqlalchemy.exc import IntegrityError

CAMPAIGN = "campaign-a"
DAY = date(2026, 12, 1)
T0 = datetime(2026, 12, 1, 10, tzinfo=UTC)


@pytest.fixture
def start_campaign(store_location: StoreLocation) -> Callable[[str], None]:
    """Start (or restart) a campaign row in the test's index database."""

    def start(campaign_id: str = CAMPAIGN) -> None:
        index = PostgresRunIndex.open(store_location.index_dsn)
        try:
            index.start_campaign(campaign_id, {}, "snap")
        finally:
            index.close()

    return start


def _result(portfolio_id: str, campaign_id: str = CAMPAIGN, *, created: datetime = T0, spec: PortfolioSpec) -> PortfolioResult:
    empty = TradeList(trades=[], skipped=[], total_cost_base=0.0, turnover=0.0)
    return PortfolioResult(
        portfolio_id=portfolio_id, campaign_id=campaign_id, created_at=created, formation_date=DAY, spec=spec,
        scores_effective_date=DAY,
        expected=ExpectedReturns(formation_date=DAY, symbols=["AAA"], mu=[0.01], composite=[0.5], contributions={"s": [0.01]},
                                 scale=0.03, coverage=[1], flags={"AAA": []}),
        target=TargetWeights(formation_date=DAY, policy="mean_variance", weights={"AAA": 0.5}, cash=0.5, solver_status="optimal",
                             ex_ante_vol=0.1, binding=[]),
        trades=empty, evidence=[], notes=["Survivorship"],
    )  # fmt: skip


def _ticket(ticket_id: str, portfolio_id: str, campaign_id: str = CAMPAIGN, as_of: date = DAY) -> OrderTicket:
    empty = TradeList(trades=[], skipped=[], total_cost_base=0.0, turnover=0.0)
    order = Order(symbol="AAA", side="buy", order_type="limit", shares=1.5, level=9.9, level_display=9.9, display_unit="GBP",
                  expiry="day", offset_bps=50.0, close=10.0, as_of=as_of, flags=[])  # fmt: skip
    return OrderTicket(
        ticket_id=ticket_id, campaign_id=campaign_id, portfolio_id=portfolio_id, account_value=5000.0, as_of=as_of, orders=[order],
        skipped=[], trades=empty, cash_left_base=1.0, worst_case_cash_base=0.5, notes=["n"], execution=ExecutionSpec(),
    )  # fmt: skip


def _snapshot(account_id: str, snapshot_id: str, as_of: date = DAY, created: datetime = T0, **kw: Any) -> HoldingsSnapshot:
    return HoldingsSnapshot(
        snapshot_id=snapshot_id, account_id=account_id, as_of=as_of, created_at=created,
        holdings=kw.pop("holdings", [Holding(symbol="AAA", shares=3.0)]), source=kw.pop("source", "manual"), **kw,
    )  # fmt: skip


def test_finance_migration_after_index_baseline(store_location: StoreLocation) -> None:
    engine = make_engine(store_location.index_dsn)
    try:
        assert current_revision(engine, INDEX_MIGRATIONS) is not None
        assert current_revision(engine, FINANCE_MIGRATIONS) == "0001"
    finally:
        engine.dispose()
    refs = fetch_rows(
        store_location.index_dsn,
        "SELECT conrelid::regclass::text, confrelid::regclass::text FROM pg_constraint"
        " WHERE contype = 'f' AND confrelid = 'campaigns'::regclass ORDER BY 1",
    )
    assert refs == [("notices", "campaigns"), ("portfolios", "campaigns")]


def test_open_is_idempotent(store_location: StoreLocation) -> None:
    PortfolioStore.open(store_location).close()
    PortfolioStore.open(store_location).close()


def test_account_crud_and_unique_name(portfolio_store: PortfolioStore, account: Account, cost_model: Any) -> None:
    assert portfolio_store.get_account("isa") == account
    assert portfolio_store.get_account(account.account_id) == account
    with pytest.raises(KeyError):
        portfolio_store.get_account("nope")
    with pytest.raises(IntegrityError):
        portfolio_store.create_account("isa", "other", AccountSettings(cost=cost_model))
    other = portfolio_store.create_account("sipp", "ig", AccountSettings(cost=cost_model))
    assert [a.name for a in portfolio_store.list_accounts()] == ["isa", "sipp"]

    updated = portfolio_store.update_account(
        account.account_id, broker="hl", settings=AccountSettings(cost=cost_model, min_trade_value=1000.0)
    )
    assert (updated.name, updated.broker, updated.settings.min_trade_value) == ("isa", "hl", 1000.0)
    assert updated.updated_at > account.updated_at and updated.created_at == account.created_at
    assert portfolio_store.get_account(other.account_id) == other
    with pytest.raises(KeyError):
        portfolio_store.update_account("missing", name="x")


def test_aliases_upsert(portfolio_store: PortfolioStore, account: Account) -> None:
    assert portfolio_store.aliases(account.account_id) == {}
    portfolio_store.save_holdings(_snapshot(account.account_id, "s1"), {"BP PLC": "BP.L", "Foo": "FOO"})
    portfolio_store.save_holdings(_snapshot(account.account_id, "s2"), {"Foo": "FOO.L"})
    assert portfolio_store.aliases(account.account_id) == {"BP PLC": "BP.L", "Foo": "FOO.L"}


def test_latest_holdings_orders_by_as_of_then_created(portfolio_store: PortfolioStore, account: Account) -> None:
    a = account.account_id
    assert portfolio_store.latest_holdings(a) is None
    portfolio_store.save_holdings(_snapshot(a, "old-late", as_of=date(2026, 11, 1), created=T0 + timedelta(days=9)))
    assert (latest := portfolio_store.latest_holdings(a)) and latest.snapshot_id == "old-late"
    portfolio_store.save_holdings(_snapshot(a, "new-early", created=T0))
    portfolio_store.save_holdings(_snapshot(a, "new-late", created=T0 + timedelta(hours=1), holdings=[Holding(symbol="ZZZ", shares=1), Holding(symbol="AAA", shares=2)], account_value=99.0))
    latest = portfolio_store.latest_holdings(a)
    assert latest and latest.snapshot_id == "new-late" and latest.account_value == 99.0
    assert [h.symbol for h in latest.holdings] == ["AAA", "ZZZ"]
    # a same-id save replaces the rows
    portfolio_store.save_holdings(_snapshot(a, "new-late", created=T0 + timedelta(hours=1), holdings=[]))
    assert (again := portfolio_store.latest_holdings(a)) and again.holdings == []


def test_portfolio_roundtrip_and_latest(
    portfolio_store: PortfolioStore, account: Account, start_campaign: Callable[[str], None], build_spec: PortfolioSpec,
    store_location: StoreLocation,
) -> None:
    start_campaign(CAMPAIGN)
    assert portfolio_store.list_portfolios(CAMPAIGN) == [] and portfolio_store.latest_portfolio(CAMPAIGN) is None
    newer = _result("p-new", created=T0 + timedelta(hours=1), spec=build_spec)
    older = _result("p-old", spec=build_spec)
    for result in (newer, older):
        portfolio_store.save_portfolio(result, account.account_id, {"portfolio": {"x": 1}})
    portfolio_store.save_portfolio(older, account.account_id, {"portfolio": {"x": 1}})  # idempotent
    assert portfolio_store.list_portfolios(CAMPAIGN) == [older, newer]
    assert portfolio_store.latest_portfolio(CAMPAIGN) == newer
    assert portfolio_store.get_portfolio(CAMPAIGN, "p-old") == older
    stored = fetch_rows(store_location.index_dsn, "SELECT account_id, campaign_config FROM portfolios WHERE portfolio_id = 'p-old'")
    assert stored == [(account.account_id, {"portfolio": {"x": 1}})]


def test_get_portfolio_missing_raises(portfolio_store: PortfolioStore) -> None:
    with pytest.raises(PortfolioError, match="p-x"):
        portfolio_store.get_portfolio(CAMPAIGN, "p-x")


@pytest.fixture
def with_portfolio(
    portfolio_store: PortfolioStore, account: Account, start_campaign: Callable[[str], None], build_spec: PortfolioSpec
) -> PortfolioResult:
    """A started campaign with one stored portfolio and one holdings snapshot ("s1") for the account."""
    start_campaign(CAMPAIGN)
    result = _result("p1", spec=build_spec)
    portfolio_store.save_portfolio(result, account.account_id, {})
    portfolio_store.save_holdings(_snapshot(account.account_id, "s1"))
    return result


def test_latest_ticket_by_created_at(portfolio_store: PortfolioStore, account: Account, with_portfolio: PortfolioResult) -> None:
    a = account.account_id
    assert portfolio_store.latest_ticket(CAMPAIGN) is None
    later_asof, earlier_asof = _ticket("t1", "p1", as_of=date(2026, 12, 5)), _ticket("t2", "p1", as_of=date(2026, 11, 1))
    portfolio_store.save_ticket(later_asof, "s1", a)
    portfolio_store.save_ticket(earlier_asof, "s1", a)  # saved last, so newest, though its as_of is older
    assert portfolio_store.latest_ticket(CAMPAIGN) == earlier_asof
    portfolio_store.save_ticket(later_asof, "s1", a)  # same id: idempotent upsert, now the most recent save
    assert portfolio_store.latest_ticket(CAMPAIGN) == later_asof


def test_latest_ticket_and_portfolio_account_filter(
    portfolio_store: PortfolioStore, account: Account, with_portfolio: PortfolioResult, cost_model: CostModel
) -> None:
    other = portfolio_store.create_account("other", "ig", AccountSettings(cost=cost_model))
    assert portfolio_store.latest_portfolio_account_id(CAMPAIGN) == account.account_id
    assert portfolio_store.latest_portfolio_account_id("no-campaign") is None
    portfolio_store.save_holdings(_snapshot(other.account_id, "s2"))
    mine, theirs = _ticket("t-mine", "p1"), _ticket("t-theirs", "p1")
    portfolio_store.save_ticket(mine, "s1", account.account_id)
    portfolio_store.save_ticket(theirs, "s2", other.account_id)  # newest overall
    assert portfolio_store.latest_ticket(CAMPAIGN) == theirs
    assert portfolio_store.latest_ticket(CAMPAIGN, account.account_id) == mine
    assert portfolio_store.latest_ticket(CAMPAIGN, other.account_id) == theirs
    assert portfolio_store.latest_ticket("no-campaign", other.account_id) is None


def test_confirm_import_is_atomic(portfolio_store: PortfolioStore, account: Account, with_portfolio: PortfolioResult) -> None:
    a = account.account_id
    bad = _ticket("t-bad", "no-such-portfolio")  # the foreign key to portfolios fails
    snapshot = _snapshot(a, "s-new", as_of=date(2026, 12, 9), source="import")
    with pytest.raises(IntegrityError):
        portfolio_store.confirm_import(snapshot, {"BP PLC": "BP.L"}, bad)
    latest = portfolio_store.latest_holdings(a)
    assert latest and latest.snapshot_id == "s1"
    assert portfolio_store.aliases(a) == {} and portfolio_store.notices(CAMPAIGN) == []

    good = _ticket("t-good", "p1")
    portfolio_store.confirm_import(snapshot, {"BP PLC": "BP.L"}, good)
    latest = portfolio_store.latest_holdings(a)
    assert latest and latest.snapshot_id == "s-new" and latest.source == "import"
    assert portfolio_store.aliases(a) == {"BP PLC": "BP.L"}
    assert portfolio_store.latest_ticket(CAMPAIGN) == good
    assert [(n.kind, n.fields) for n in portfolio_store.notices(CAMPAIGN)] == [("ticket_saved", {"ticket_id": "t-good"})]


def test_notices_seq_and_after(portfolio_store: PortfolioStore, start_campaign: Callable[[str], None]) -> None:
    start_campaign("c1")
    start_campaign("c2")
    first = portfolio_store.append_notice("c1", "ticket_saved", T0, ticket_id="t")
    other = portfolio_store.append_notice("c2", "x", T0)
    second = portfolio_store.append_notice("c1", "portfolio_saved", T0 + timedelta(seconds=1), portfolio_id="p", n=2)
    assert first < other < second
    both = portfolio_store.notices("c1")
    assert [(n.seq, n.kind, n.fields) for n in both] == [
        (first, "ticket_saved", {"ticket_id": "t"}), (second, "portfolio_saved", {"portfolio_id": "p", "n": 2})
    ]  # fmt: skip
    assert both[0].at == T0 and both[0].campaign_id == "c1"
    assert [n.seq for n in portfolio_store.notices("c1", after_seq=first)] == [second]
    assert portfolio_store.notices("c1", after_seq=second) == []
    assert portfolio_store.notices("nobody") == []


def test_campaign_restart_cascades(
    portfolio_store: PortfolioStore, account: Account, with_portfolio: PortfolioResult, start_campaign: Callable[[str], None]
) -> None:
    portfolio_store.save_ticket(_ticket("t1", "p1"), "s1", account.account_id)
    portfolio_store.append_notice(CAMPAIGN, "ticket_saved", T0)
    start_campaign(CAMPAIGN)  # restarting the id discards its rows in the index, and the finance rows with them
    assert portfolio_store.list_portfolios(CAMPAIGN) == []
    assert portfolio_store.latest_ticket(CAMPAIGN) is None
    assert portfolio_store.notices(CAMPAIGN) == []
    latest = portfolio_store.latest_holdings(account.account_id)
    assert latest and latest.snapshot_id == "s1"  # holdings belong to the account, not the campaign
