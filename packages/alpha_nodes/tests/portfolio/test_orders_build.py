"""Tests of `build_orders` (the trading-day re-size), the latest-ticket rule and the generalised quote step.

Run on the toy campaign of `conftest.py`: a stored portfolio built at the formation date, then
orders sized with later closes.
"""

from collections.abc import Callable
from datetime import date
from pathlib import Path

import numpy as np
import pytest
from alpha_nodes.portfolio.accounts import Account, HoldingsSnapshot
from alpha_nodes.portfolio.build import QUOTE_LOOKBACK_DAYS, _quotes, build_portfolio
from alpha_nodes.portfolio.models import (
    Holding,
    OrderTicket,
    PortfolioError,
    PortfolioResult,
    PortfolioSpec,
    SignalScores,
)
from alpha_nodes.portfolio.orders import build_orders
from alpha_nodes.portfolio.pg_store import PortfolioStore
from lensgraph.sources import PostgresSourceStore

from .conftest import (
    CAMPAIGN,
    DAYS,
    FORMATION,
    MARKETS,
    SYMBOLS,
    location_of,
    seed_feed,
    toy_snapshot,
)
from .test_returns import bars as make_bars

LATER_DAY = date(2026, 12, 4)
HOLDINGS = [Holding(symbol="BBB.L", shares=100)]
VALUE = 50_000.0
Sources = Callable[..., PostgresSourceStore]


@pytest.fixture(autouse=True)
def _later_closes(monkeypatch: pytest.MonkeyPatch, toy_sources: Sources) -> None:
    """The sources `build_orders` opens from the stored config hold closes after the formation date too."""
    monkeypatch.setattr(
        "alpha_nodes.portfolio.orders.open_sources_from", lambda raw, store, *, offline: toy_sources(seed_feed(with_later=True))
    )


@pytest.fixture
async def stored(
    make_campaign: Callable[..., Path], toy_sources: Sources, signal_scores: SignalScores, build_spec: PortfolioSpec,
    portfolio_store: PortfolioStore, account: Account,
) -> tuple[Path, PortfolioResult]:
    """(store root, portfolio) built and saved at the formation date from the toy campaign (account `isa`, no holdings yet)."""
    root = make_campaign(signal_scores)
    result = await build_portfolio(CAMPAIGN, build_spec, store=location_of(root), sources=toy_sources(seed_feed()))
    portfolio_store.save_portfolio(result, account.account_id, {})
    return root, result


def hold(
    store: PortfolioStore, account: Account, holdings: list[Holding] | None = None, value: float | None = VALUE, **kw: object
) -> HoldingsSnapshot:
    """Record a snapshot of `account` (default `HOLDINGS`, account value `VALUE`) and return it."""
    snapshot = toy_snapshot(account, HOLDINGS if holdings is None else holdings, account_value=value, **kw)  # pyright: ignore[reportArgumentType]
    store.save_holdings(snapshot)
    return snapshot


async def orders(
    root: Path, store: PortfolioStore, as_of: date = LATER_DAY, **kw: object
) -> OrderTicket:
    """The ticket for the account `isa` (the toy sources are the autouse patched ones)."""
    ticket, _ = await build_orders(store, location_of(root), CAMPAIGN, account="isa", as_of=as_of, **kw)  # pyright: ignore[reportArgumentType]
    return ticket


def shares(ticket: OrderTicket) -> dict[str, float]:
    return {o.symbol: o.shares for o in ticket.orders}


async def test_orders_resized_at_as_of_close(
    stored: tuple[Path, PortfolioResult], portfolio_store: PortfolioStore, account: Account
) -> None:
    """Later closes change the shares, the stored weights stay as they are."""
    root, portfolio = stored
    hold(portfolio_store, account)
    at_formation = await orders(root, portfolio_store, FORMATION)
    at_later = await orders(root, portfolio_store, LATER_DAY)
    assert at_formation.orders and at_later.orders
    assert shares(at_formation) != shares(at_later)
    assert {o.as_of for o in at_later.orders} == {LATER_DAY}
    assert at_later.portfolio_id == portfolio.portfolio_id
    stored_again = portfolio_store.latest_portfolio(CAMPAIGN)
    assert stored_again is not None and stored_again.target == portfolio.target


async def test_orders_sells_come_first(
    stored: tuple[Path, PortfolioResult], portfolio_store: PortfolioStore, account: Account
) -> None:
    root, _ = stored
    hold(portfolio_store, account, [Holding(symbol="FFF", shares=500)])
    ticket = await orders(root, portfolio_store)
    sides = [o.side for o in ticket.orders]
    assert "sell" in sides and sides == sorted(sides, key=lambda s: s != "sell")


async def test_orders_as_of_before_formation_raises(
    stored: tuple[Path, PortfolioResult], portfolio_store: PortfolioStore, account: Account
) -> None:
    root, _ = stored
    hold(portfolio_store, account)
    with pytest.raises(PortfolioError, match="before the portfolio's formation date"):
        await orders(root, portfolio_store, date(2026, 11, 27))


async def test_orders_without_stored_portfolio_raises(
    make_campaign: Callable[..., Path], signal_scores: SignalScores, portfolio_store: PortfolioStore, account: Account
) -> None:
    hold(portfolio_store, account)
    with pytest.raises(PortfolioError, match="no stored portfolio"):
        await orders(make_campaign(signal_scores), portfolio_store)


async def test_orders_uses_latest_snapshot(
    stored: tuple[Path, PortfolioResult], portfolio_store: PortfolioStore, account: Account
) -> None:
    """The newest snapshot by `as_of` sizes the ticket and is returned with it; an older one is ignored."""
    root, _ = stored
    hold(portfolio_store, account, [Holding(symbol="FFF", shares=500)], as_of=date(2026, 11, 20))
    newest = hold(portfolio_store, account, [Holding(symbol="EEE", shares=500)], as_of=date(2026, 11, 27))
    ticket, snapshot = await build_orders(portfolio_store, location_of(root), CAMPAIGN, account="isa", as_of=LATER_DAY)
    assert snapshot.snapshot_id == newest.snapshot_id
    assert [o.symbol for o in ticket.orders if o.side == "sell"] == ["EEE"]


async def test_orders_without_snapshot_names_commands(
    stored: tuple[Path, PortfolioResult], portfolio_store: PortfolioStore
) -> None:
    root, _ = stored
    with pytest.raises(PortfolioError, match=r"holdings import.*holdings load"):
        await orders(root, portfolio_store)


async def test_orders_unknown_or_ambiguous_account(
    stored: tuple[Path, PortfolioResult], portfolio_store: PortfolioStore, account: Account
) -> None:
    root, _ = stored
    hold(portfolio_store, account)
    with pytest.raises(PortfolioError, match="no account 'nobody'"):
        await build_orders(portfolio_store, location_of(root), CAMPAIGN, account="nobody", as_of=LATER_DAY)
    portfolio_store.create_account("other", "ig", account.settings)
    with pytest.raises(PortfolioError, match="name the account"):
        await build_orders(portfolio_store, location_of(root), CAMPAIGN, as_of=LATER_DAY)


async def test_orders_account_value_precedence(
    stored: tuple[Path, PortfolioResult], portfolio_store: PortfolioStore, account: Account
) -> None:
    """The argument beats the snapshot's value; with neither there is an error (never the portfolio's own value).

    The value sizes this ticket only and leaves the stored portfolio's id and spec alone.
    """
    root, portfolio = stored
    hold(portfolio_store, account, [], value=None)
    with pytest.raises(PortfolioError, match="no account value"):
        await orders(root, portfolio_store)
    given = await orders(root, portfolio_store, account_value=30_000.0)
    assert given.account_value == 30_000.0
    hold(portfolio_store, account, [], value=VALUE)
    from_snapshot = await orders(root, portfolio_store)
    override = await orders(root, portfolio_store, account_value=2 * VALUE)
    assert from_snapshot.account_value == VALUE and override.account_value == 2 * VALUE
    assert override.ticket_id != from_snapshot.ticket_id and override.portfolio_id == from_snapshot.portfolio_id
    assert sum(o.shares for o in override.orders) > 1.5 * sum(o.shares for o in from_snapshot.orders)
    stored_again = portfolio_store.latest_portfolio(CAMPAIGN)
    assert stored_again is not None and stored_again.spec == portfolio.spec


async def test_orders_latest_portfolio_default(
    stored: tuple[Path, PortfolioResult], toy_sources: Sources, build_spec: PortfolioSpec,
    portfolio_store: PortfolioStore, account: Account,
) -> None:
    root, first = stored
    hold(portfolio_store, account)
    second = await build_portfolio(
        CAMPAIGN, build_spec, store=location_of(root), sources=toy_sources(seed_feed(with_later=True)), holdings=HOLDINGS
    )
    portfolio_store.save_portfolio(second, account.account_id, {})
    assert second.portfolio_id != first.portfolio_id
    assert (await orders(root, portfolio_store)).portfolio_id == second.portfolio_id
    assert (await orders(root, portfolio_store, portfolio_id=first.portfolio_id)).portfolio_id == first.portfolio_id
    with pytest.raises(PortfolioError, match="no stored portfolio 'nope'"):
        await orders(root, portfolio_store, portfolio_id="nope")


async def test_ticket_id_stable_for_same_inputs(
    stored: tuple[Path, PortfolioResult], portfolio_store: PortfolioStore, account: Account
) -> None:
    root, _ = stored
    hold(portfolio_store, account)
    a, b = await orders(root, portfolio_store), await orders(root, portfolio_store)
    other_day = await orders(root, portfolio_store, date(2026, 12, 3))
    hold(portfolio_store, account, [Holding(symbol="BBB.L", shares=5)])
    other_holdings = await orders(root, portfolio_store)
    assert a.ticket_id == b.ticket_id and len(a.ticket_id) == 16
    assert len({a.ticket_id, other_day.ticket_id, other_holdings.ticket_id}) == 3


async def test_latest_ticket_after_two_saves_same_as_of(
    stored: tuple[Path, PortfolioResult], portfolio_store: PortfolioStore, account: Account
) -> None:
    """Two tickets of one trading day: the one saved last is the latest (`created_at`), not the one with the higher id."""
    root, _ = stored
    snapshot = hold(portfolio_store, account)
    first = await orders(root, portfolio_store, account_value=VALUE)
    second = await orders(root, portfolio_store, account_value=VALUE * 2)
    assert first.as_of == second.as_of and first.ticket_id != second.ticket_id
    assert portfolio_store.latest_ticket(CAMPAIGN) is None
    for ticket in sorted((first, second), key=lambda t: t.ticket_id, reverse=True):  # the higher id goes in first
        portfolio_store.save_ticket(ticket, snapshot.snapshot_id, account.account_id)
    assert portfolio_store.latest_ticket(CAMPAIGN) == min((first, second), key=lambda t: t.ticket_id)
    portfolio_store.save_ticket(first, snapshot.snapshot_id, account.account_id)  # saving again moves it to the front
    assert portfolio_store.latest_ticket(CAMPAIGN) == first


async def test_build_quotes_unchanged(toy_sources: Sources, build_spec: PortfolioSpec) -> None:
    """At the formation date the quote step reads nothing later and returns no bars unless asked."""
    sources = toy_sources(seed_feed(with_later=True))
    markets = dict(zip(SYMBOLS, MARKETS, strict=True))
    quotes, notes, bars = await _quotes(sources, SYMBOLS, markets, build_spec, False, FORMATION)
    assert set(quotes) == set(SYMBOLS) and not notes and not bars
    assert {q.as_of for q in quotes.values()} == {FORMATION}
    assert quotes["AAA.L"].currency == "GBP" and quotes["AAA.L"].price < 1000  # pence converted
    later, _, _ = await _quotes(sources, SYMBOLS, markets, build_spec, False, LATER_DAY)
    assert later["EEE"].price != quotes["EEE"].price


async def test_quotes_bars_in_major_units_with_suspect_nan(toy_sources: Sources, build_spec: PortfolioSpec) -> None:
    """Bars come from the same query, last `bar_sessions` rows, in major units; a stale last close is no quote."""
    feed = seed_feed()
    closes = np.full(len(DAYS), 2000.0)
    feed.prices["AAA.L"] = make_bars(DAYS, closes, "GBp", suspect=[DAYS[-3]])  # pyright: ignore[reportArgumentType]
    sources = toy_sources(feed)
    markets = dict(zip(SYMBOLS, MARKETS, strict=True))
    quotes, _, bars = await _quotes(sources, ["AAA.L", "EEE"], markets, build_spec, False, FORMATION, bar_sessions=5)
    assert quotes["AAA.L"].price == 20.0
    assert len(bars["AAA.L"]) == 5 and list(bars["AAA.L"].columns) == ["high", "low", "close"]
    assert bars["AAA.L"]["close"].iloc[[0, 1, 3, 4]].eq(20.0).all() and np.isnan(bars["AAA.L"]["close"].iloc[2])
    stale, notes, _ = await _quotes(sources, ["EEE"], markets, build_spec, True, date(2026, 12, 31))
    assert not stale and "no quote for EEE" in notes[0] and QUOTE_LOOKBACK_DAYS == 14
