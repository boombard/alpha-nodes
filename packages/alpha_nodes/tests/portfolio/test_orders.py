"""Tests for the order ticket (design/finance/portfolio.md, Orders)."""

from datetime import date
from typing import Literal

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.portfolio.models import (
    ExecutionSpec,
    Holding,
    PortfolioSpec,
    Quote,
    SkippedTrade,
    TargetWeights,
    Trade,
    TradeList,
)
from alpha_nodes.portfolio.orders import PLACEMENT_NOTE, order_ticket, split_notes
from alpha_nodes.portfolio.trades import trade_list
from pydantic import ValidationError

D = date(2026, 11, 30)


def _q(symbol: str, price: float, country: str = "US", ccy: str = "USD", fx: float = 1.0) -> Quote:
    return Quote(
        symbol=symbol, price=price, currency=ccy, fx_to_base=fx, listing_country=country, as_of=D
    )


def _bars(close: float, rng: float, n: int = 20) -> pd.DataFrame:
    """`n` sessions whose daily range is `rng` of the close."""
    return pd.DataFrame({
        "high": [close * (1 + rng / 2)] * n, "low": [close * (1 - rng / 2)] * n, "close": [close] * n,
    })  # fmt: skip


def _target(weights: dict[str, float]) -> TargetWeights:
    return TargetWeights(
        formation_date=D, policy="t", weights=weights, cash=1 - sum(weights.values()),
        solver_status=None, ex_ante_vol=None, binding=[],
    )  # fmt: skip


@pytest.fixture
def spec(portfolio_spec: PortfolioSpec) -> PortfolioSpec:
    return portfolio_spec.model_copy(
        update={
            "account_value": 10_000.0,
            "min_trade_value": 100.0,
            "cost": portfolio_spec.cost.model_copy(update={"fractional": {"GB": True}}),
        }
    )


@pytest.fixture
def execution() -> ExecutionSpec:
    return ExecutionSpec()


def test_execution_spec_validates_bounds() -> None:
    with pytest.raises(ValidationError):
        ExecutionSpec(range_window=1)
    with pytest.raises(ValidationError):
        ExecutionSpec(min_offset_bps=0)
    with pytest.raises(ValidationError):
        ExecutionSpec(min_offset_bps=300, max_offset_bps=200)


def test_ticket_buy_above_close_sell_below(spec: PortfolioSpec, execution: ExecutionSpec) -> None:
    quotes = {"A": _q("A", 50.0), "B": _q("B", 40.0)}
    holdings = [Holding(symbol="B", shares=100.0)]  # worth 4000, target 0 -> full exit
    trades = trade_list(_target({"A": 0.2}), holdings, quotes, spec)
    bars = {"A": _bars(50.0, 0.02), "B": _bars(40.0, 0.02)}  # offset = 0.5 * 2% = 100 bps
    ticket = order_ticket(trades, quotes, bars, spec, execution, D, holdings=holdings)
    sell, buy = ticket.orders
    assert (sell.side, buy.side) == ("sell", "buy")
    assert buy.level == 50.5 and buy.close == 50.0 and buy.offset_bps == pytest.approx(100)
    assert sell.level == 39.6
    assert buy.order_type == "limit" and buy.expiry == "day" and buy.as_of == D
    assert buy.shares == trades.trades[1].shares


def test_ticket_sells_before_buys(spec: PortfolioSpec, execution: ExecutionSpec) -> None:
    quotes = {s: _q(s, 10.0) for s in "ABC"}
    sides: list[tuple[str, Literal["buy", "sell"]]] = [("A", "buy"), ("B", "sell"), ("C", "buy")]
    trades = TradeList(
        trades=[
            Trade(symbol=s, side=side, shares=10, price=10.0, currency="USD", value_base=100.0, cost_base=5.0)
            for s, side in sides
        ],
        skipped=[], total_cost_base=15.0, turnover=0.0,
    )  # fmt: skip
    ticket = order_ticket(trades, quotes, {s: _bars(10.0, 0.02) for s in "ABC"}, spec, execution, D)
    assert [(o.symbol, o.side) for o in ticket.orders] == [("B", "sell"), ("A", "buy"), ("C", "buy")]
    assert any("sells first" in n for n in ticket.notes)


def test_ticket_gbp_pence_display(spec: PortfolioSpec, execution: ExecutionSpec) -> None:
    quotes = {"U": _q("U", 50.0), "L": _q("L", 10.0, "GB", "GBP")}
    trades = trade_list(_target({"U": 0.2, "L": 0.2}), [], quotes, spec)
    bars = {"U": _bars(50.0, 0.02), "L": _bars(10.0, 0.02)}
    ticket = order_ticket(trades, quotes, bars, spec, execution, D)
    by = {o.symbol: o for o in ticket.orders}
    assert (by["L"].display_unit, by["L"].level_display, by["L"].level) == ("GBp", 1010.0, 10.1)
    assert (by["U"].display_unit, by["U"].level_display, by["U"].level) == ("USD", 50.5, 50.5)


def test_ticket_fractional_gb_shares_kept(spec: PortfolioSpec, execution: ExecutionSpec) -> None:
    quotes = {"L": _q("L", 3000.0, "GB", "GBP")}
    trades = trade_list(_target({"L": 0.10}), [], quotes, spec)
    ticket = order_ticket(trades, quotes, {"L": _bars(3000.0, 0.02)}, spec, execution, D)
    assert ticket.orders[0].shares == 0.3333


def test_ticket_no_range_flag_uses_max_offset(spec: PortfolioSpec, execution: ExecutionSpec) -> None:
    quotes = {"A": _q("A", 50.0), "B": _q("B", 50.0)}
    trades = trade_list(_target({"A": 0.2, "B": 0.2}), [], quotes, spec)
    sparse = _bars(50.0, 0.02)
    sparse.loc[:, ["high", "low"]] = np.nan  # no usable bar
    ticket = order_ticket(trades, quotes, {"A": sparse}, spec, execution, D)  # B has no bars at all
    for order in ticket.orders:
        assert order.flags == ["no range"]
        assert order.offset_bps == pytest.approx(200)
        assert order.level == 51.0


def test_ticket_worst_case_cash_below_cash_left(spec: PortfolioSpec, execution: ExecutionSpec) -> None:
    quotes = {"A": _q("A", 50.0), "B": _q("B", 40.0)}
    holdings = [Holding(symbol="B", shares=100.0)]
    trades = trade_list(_target({"A": 0.2}), holdings, quotes, spec)
    bars = {"A": _bars(50.0, 0.02), "B": _bars(40.0, 0.02)}
    ticket = order_ticket(trades, quotes, bars, spec, execution, D, holdings=holdings)
    assert ticket.worst_case_cash_base < ticket.cash_left_base
    # sell 100 B at 39.6 not 40 (-40), buy 40 A at 50.5 not 50 (-20), plus a little cost on the buy
    shares_a = trades.trades[1].shares
    gap = 100 * 0.4 + shares_a * 0.5
    assert ticket.cash_left_base - ticket.worst_case_cash_base == pytest.approx(gap, abs=1.0)
    assert ticket.notes and not any("short" in n for n in ticket.notes)


def test_ticket_shortfall_note_when_worst_case_negative(spec: PortfolioSpec, execution: ExecutionSpec) -> None:
    quotes = {"A": _q("A", 50.0)}
    trades = trade_list(_target({"A": 0.9999}), [], quotes, spec)  # spends nearly all cash
    wide = _bars(50.0, 0.4)  # offset capped at 200 bps, so the limit costs ~2% more than close
    ticket = order_ticket(trades, quotes, {"A": wide}, spec, execution, D)
    assert ticket.cash_left_base >= 0
    assert ticket.worst_case_cash_base < 0
    assert any("short" in n and f"{-ticket.worst_case_cash_base:,.2f}" in n for n in ticket.notes)


def test_ticket_carries_trade_list_skips(spec: PortfolioSpec, execution: ExecutionSpec) -> None:
    quotes = {"A": _q("A", 50.0)}
    trades = trade_list(_target({"A": 0.2, "Z": 0.1}), [], quotes, spec)  # Z has no quote
    ticket = order_ticket(trades, quotes, {"A": _bars(50.0, 0.02)}, spec, execution, D)
    assert ticket.skipped == [SkippedTrade(symbol="Z", reason="missing quote")]
    assert ticket.trades == trades
    assert ticket.execution == execution


def test_split_notes_separates_shortfall_and_drops_placement() -> None:
    notes = [PLACEMENT_NOTE, "worst case: cash is short by 5.00 GBP", "no price for X"]
    assert split_notes(notes) == (["worst case: cash is short by 5.00 GBP"], ["no price for X"])
    assert split_notes([PLACEMENT_NOTE]) == ([], [])
