"""Order ticket: turns a `TradeList` into marketable limit orders for hand placement.

Fits after the trade list in the portfolio pipeline (design/finance/portfolio.md, Orders).
Pure computation: quotes and bars are fetched by the caller.
"""

from collections.abc import Mapping, Sequence
from datetime import date

import numpy as np
import pandas as pd

from alpha_nodes.kernels.execution import limit_level, limit_offset, mean_daily_range
from alpha_nodes.portfolio.models import (
    ExecutionSpec,
    Holding,
    Order,
    OrderTicket,
    PortfolioSpec,
    Quote,
    Trade,
    TradeList,
)
from alpha_nodes.portfolio.trades import cash_left, trade_cost
from alpha_nodes.units import MINOR_UNITS

NO_RANGE_FLAG = "no range"
"""Flag of an order whose symbol had too few usable bars, so it got the maximum offset."""
PLACEMENT_NOTE = "Place sells first and wait for their fills before placing the buys."
"""Note telling the user the order of placement (sells fund the buys)."""
LEVEL_DP = 2
"""Decimal places of a limit level in the broker's display unit."""

_MINOR_OF_MAJOR = {major: (code, scale) for code, (major, scale) in reversed(MINOR_UNITS.items())}
"""Major ISO code -> (minor code, units per major) shown on the ticket (GBP -> GBp, ZAR -> ZAc ...)."""


def _display(currency: str) -> tuple[str, int]:
    """(unit shown on the broker ticket, multiplier from major units) for a listing currency.

    A currency with a minor unit (GBP, ZAR, ILS) is entered in that unit; an assumption checked
    in the TASK-221 demo.
    """
    return _MINOR_OF_MAJOR.get(currency, (currency, 1))


def _order(
    trade: Trade, bars: pd.DataFrame | None, execution: ExecutionSpec, as_of: date
) -> Order:
    """The marketable limit order for one trade, its offset set from the symbol's recent range."""
    rng = float("nan")
    if bars is not None and len(bars):
        rng = mean_daily_range(
            bars["high"].to_numpy(float), bars["low"].to_numpy(float),
            bars["close"].to_numpy(float), execution.range_window,
        )  # fmt: skip
    offset = limit_offset(
        rng, execution.range_mult, execution.min_offset_bps, execution.max_offset_bps
    )
    unit, scale = _display(trade.currency)
    display = limit_level(trade.price * scale, offset, trade.side, LEVEL_DP)
    return Order(
        symbol=trade.symbol, side=trade.side, order_type="limit", shares=trade.shares,
        level=display / scale, level_display=display, display_unit=unit, expiry=execution.expiry,
        offset_bps=offset * 1e4, close=trade.price, as_of=as_of,
        flags=[NO_RANGE_FLAG] if np.isnan(rng) else [],
    )  # fmt: skip


def _limit_cash_effect(order: Order, quote: Quote, spec: PortfolioSpec) -> float:
    """Base-currency cash change versus filling at the sizing close: negative when the limit is worse."""
    sign = 1 if order.side == "sell" else -1
    close_value = order.shares * order.close * quote.fx_to_base
    limit_value = order.shares * order.level * quote.fx_to_base
    cost_change = trade_cost(quote, order.side, limit_value, spec) - trade_cost(
        quote, order.side, close_value, spec
    )
    return sign * (limit_value - close_value) - cost_change


def order_ticket(
    trades: TradeList,
    quotes: Mapping[str, Quote],
    bars: Mapping[str, pd.DataFrame],
    spec: PortfolioSpec,
    execution: ExecutionSpec,
    as_of: date,
    *,
    holdings: Sequence[Holding] = (),
) -> OrderTicket:
    """Turn `trades` into Day marketable-limit orders, sells first (design/finance/portfolio.md, Orders).

    `bars` holds each traded symbol's recent daily high/low/close in major units, suspect rows
    already NaN. A buy limit sits above the sizing close and a sell limit below, by the offset
    rule of `execution`; a symbol with too few usable bars gets the maximum offset and the flag
    `no range`. `holdings` (default none, a fresh account) feeds the cash figures:
    `cash_left_base` is the cash after the trades at their sizing prices, `worst_case_cash_base`
    after every order fills at its limit, costs included. A negative worst case adds a shortfall note.
    """
    ordered = sorted(trades.trades, key=lambda t: t.side != "sell")  # stable: trade-list order within a side
    orders = [_order(t, bars.get(t.symbol), execution, as_of) for t in ordered]
    cash = cash_left(trades, holdings, quotes, spec)
    worst = cash + sum(_limit_cash_effect(o, quotes[o.symbol], spec) for o in orders)
    notes = [PLACEMENT_NOTE]
    if worst < 0:
        notes.append(
            f"worst case: if every order fills at its limit, cash is short by "
            f"{-worst:,.2f} {spec.base_currency}"
        )
    return OrderTicket(
        as_of=as_of, orders=orders, skipped=trades.skipped, trades=trades, cash_left_base=cash,
        worst_case_cash_base=worst, notes=notes, execution=execution,
    )  # fmt: skip
