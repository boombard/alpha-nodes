"""Tests of `build_orders` (the trading-day re-size), the ticket store and the generalised quote step.

Run on the toy campaign of `conftest.py`: a stored portfolio built at the formation date, then
orders sized with later closes.
"""

from collections.abc import Callable
from datetime import date
from pathlib import Path

import numpy as np
import pytest
from alpha_nodes.portfolio.build import QUOTE_LOOKBACK_DAYS, _portfolio_id, _quotes, build_portfolio
from alpha_nodes.portfolio.config import PortfolioBlock
from alpha_nodes.portfolio.models import (
    ExecutionSpec,
    Holding,
    OrderTicket,
    PortfolioError,
    PortfolioResult,
    PortfolioSpec,
    SignalScores,
)
from alpha_nodes.portfolio.orders import build_orders
from alpha_nodes.portfolio.store import latest_portfolio, latest_ticket, save_portfolio, save_ticket
from lensgraph.sources import PostgresSourceStore

from .conftest import CAMPAIGN, DAYS, FORMATION, MARKETS, SYMBOLS, location_of, seed_feed
from .test_returns import bars as make_bars

LATER_DAY = date(2026, 12, 4)
HOLDINGS = [Holding(symbol="BBB.L", shares=100)]
Sources = Callable[..., PostgresSourceStore]


@pytest.fixture
async def stored(
    make_campaign: Callable[..., Path], toy_sources: Sources, signal_scores: SignalScores, build_spec: PortfolioSpec
) -> tuple[Path, PortfolioResult]:
    """(store root, portfolio) built and saved at the formation date from the toy campaign."""
    root = make_campaign(signal_scores)
    result = await build_portfolio(CAMPAIGN, build_spec, store=location_of(root), sources=toy_sources(seed_feed()))
    save_portfolio(root, result)
    return root, result


async def orders(
    root: Path, sources: PostgresSourceStore, as_of: date = LATER_DAY, *, holdings: list[Holding] | None = None, **kw: object
) -> OrderTicket:
    return await build_orders(
        CAMPAIGN, store=location_of(root), sources=sources, holdings=HOLDINGS if holdings is None else holdings,
        execution=ExecutionSpec(), as_of=as_of, **kw,  # pyright: ignore[reportArgumentType]
    )


def shares(ticket: OrderTicket) -> dict[str, float]:
    return {o.symbol: o.shares for o in ticket.orders}


async def test_orders_resized_at_as_of_close(stored: tuple[Path, PortfolioResult], toy_sources: Sources) -> None:
    """Later closes change the shares, the stored weights stay as they are."""
    root, portfolio = stored
    sources = toy_sources(seed_feed(with_later=True))
    at_formation = await orders(root, sources, FORMATION)
    at_later = await orders(root, sources, LATER_DAY)
    assert at_formation.orders and at_later.orders
    assert shares(at_formation) != shares(at_later)
    assert {o.as_of for o in at_later.orders} == {LATER_DAY}
    assert at_later.trades.trades[0].price != at_formation.trades.trades[0].price
    assert at_later.portfolio_id == portfolio.portfolio_id
    stored_again = latest_portfolio(root, CAMPAIGN)
    assert stored_again is not None and stored_again.target == portfolio.target


async def test_orders_sells_come_first(stored: tuple[Path, PortfolioResult], toy_sources: Sources) -> None:
    root, _ = stored
    ticket = await orders(root, toy_sources(seed_feed(with_later=True)), holdings=[Holding(symbol="FFF", shares=500)])
    sides = [o.side for o in ticket.orders]
    assert "sell" in sides and sides == sorted(sides, key=lambda s: s != "sell")


async def test_orders_as_of_before_formation_raises(stored: tuple[Path, PortfolioResult], toy_sources: Sources) -> None:
    root, _ = stored
    with pytest.raises(PortfolioError, match="before the portfolio's formation date"):
        await orders(root, toy_sources(seed_feed()), date(2026, 11, 27))


async def test_orders_without_stored_portfolio_raises(
    make_campaign: Callable[..., Path], toy_sources: Sources, signal_scores: SignalScores
) -> None:
    with pytest.raises(PortfolioError, match="no stored portfolio"):
        await orders(make_campaign(signal_scores), toy_sources(seed_feed()))


async def test_orders_account_value_override(stored: tuple[Path, PortfolioResult], toy_sources: Sources) -> None:
    """The override sizes this ticket only, is recorded on it and leaves the stored portfolio's id and spec alone."""
    root, portfolio = stored
    sources = toy_sources(seed_feed(with_later=True))
    base = await orders(root, sources, holdings=[])
    bigger = await orders(root, sources, holdings=[], account_value=portfolio.spec.account_value * 2)
    assert base.account_value == portfolio.spec.account_value
    assert bigger.account_value == portfolio.spec.account_value * 2
    assert bigger.ticket_id != base.ticket_id and bigger.portfolio_id == base.portfolio_id
    assert sum(o.shares for o in bigger.orders) > 1.5 * sum(o.shares for o in base.orders)


async def test_orders_latest_portfolio_default(
    stored: tuple[Path, PortfolioResult], toy_sources: Sources, build_spec: PortfolioSpec
) -> None:
    root, first = stored
    sources = toy_sources(seed_feed(with_later=True))
    second = await build_portfolio(
        CAMPAIGN, build_spec, store=location_of(root), sources=sources, holdings=[Holding(symbol="BBB.L", shares=10)]
    )
    save_portfolio(root, second)
    assert second.portfolio_id != first.portfolio_id
    assert (await orders(root, sources)).portfolio_id == second.portfolio_id
    assert (await orders(root, sources, portfolio_id=first.portfolio_id)).portfolio_id == first.portfolio_id
    with pytest.raises(PortfolioError, match="no stored portfolio 'nope'"):
        await orders(root, sources, portfolio_id="nope")


async def test_ticket_id_stable_for_same_inputs(stored: tuple[Path, PortfolioResult], toy_sources: Sources) -> None:
    root, _ = stored
    sources = toy_sources(seed_feed(with_later=True))
    a, b = await orders(root, sources), await orders(root, sources)
    other_day = await orders(root, sources, date(2026, 12, 3))
    other_holdings = await orders(root, sources, holdings=[Holding(symbol="BBB.L", shares=5)])
    assert a.ticket_id == b.ticket_id and len(a.ticket_id) == 16
    assert len({a.ticket_id, other_day.ticket_id, other_holdings.ticket_id}) == 3


async def test_ticket_saved_and_latest(stored: tuple[Path, PortfolioResult], toy_sources: Sources) -> None:
    root, _ = stored
    sources = toy_sources(seed_feed(with_later=True))
    early, late = await orders(root, sources, date(2026, 12, 2)), await orders(root, sources, LATER_DAY)
    assert latest_ticket(root, CAMPAIGN) is None
    path = save_ticket(root, late)
    save_ticket(root, early)
    assert path == root / "portfolios" / CAMPAIGN / "orders" / f"{late.ticket_id}.json"
    assert OrderTicket.model_validate_json(path.read_text()) == late
    assert latest_ticket(root, CAMPAIGN) == late


def test_execution_block_not_in_portfolio_id(build_spec: PortfolioSpec, signal_scores: SignalScores) -> None:
    """An `execution:` sub-block stays out of the stored spec, so the portfolio id is unchanged."""
    plain = PortfolioBlock.model_validate(build_spec.model_dump(mode="json"))
    with_execution = PortfolioBlock.model_validate(
        {**build_spec.model_dump(mode="json"), "execution": {"range_mult": 0.9, "range_window": 10}}
    )
    assert with_execution.execution == ExecutionSpec(range_mult=0.9, range_window=10)
    assert with_execution.spec == plain.spec == build_spec
    assert _portfolio_id(CAMPAIGN, with_execution.spec, signal_scores, []) == _portfolio_id(
        CAMPAIGN, plain.spec, signal_scores, []
    )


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
