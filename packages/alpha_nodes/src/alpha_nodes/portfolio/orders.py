"""Order ticket: turns a `TradeList` into marketable limit orders for hand placement.

Fits after the trade list in the portfolio pipeline (design/finance/portfolio.md, Orders).
`order_ticket` is pure computation (quotes and bars are fetched by the caller); `build_orders` is the
trading-day step behind `alpha-nodes orders`: it re-sizes a stored portfolio's fixed target weights from
closes as of the trading day against the account's latest holdings snapshot, then adds the limit orders. `render_ticket` prints the result.
"""

from collections.abc import Mapping, Sequence
from datetime import date

import numpy as np
import pandas as pd
from lensgraph.hashing import content_hash
from lensgraph.store.location import StoreLocation

from alpha_nodes.kernels.execution import limit_level, limit_offset, mean_daily_range
from alpha_nodes.portfolio.accounts import Account, HoldingsSnapshot
from alpha_nodes.portfolio.build import (  # pyright: ignore[reportPrivateUsage]
    _load_campaign,
    _quotes,
    campaign_config,
    open_sources_from,
)
from alpha_nodes.portfolio.models import (
    ExecutionSpec,
    Holding,
    Order,
    OrderTicket,
    PortfolioError,
    PortfolioSpec,
    Quote,
    Trade,
    TradeList,
)
from alpha_nodes.portfolio.pg_store import PortfolioStore
from alpha_nodes.portfolio.trades import cash_left, trade_cost, trade_list
from alpha_nodes.units import MINOR_UNITS

NO_RANGE_FLAG = "no range"
"""Flag of an order whose symbol had too few usable bars, so it got the maximum offset."""
PLACEMENT_NOTE = (
    "Place sells first and wait for their fills before placing the buys; expiry Day (not All Sessions)."
)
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
        account_value=spec.account_value, as_of=as_of, orders=orders, skipped=trades.skipped, trades=trades, cash_left_base=cash,
        worst_case_cash_base=worst, notes=notes, execution=execution,
    )  # fmt: skip


def _ticket_id(
    portfolio_id: str, holdings: Sequence[Holding], account_value: float, as_of: date, execution: ExecutionSpec
) -> str:
    """Content hash of the ticket's inputs: portfolio, holdings, account value, trading day and offset rule."""
    payload = [
        portfolio_id, sorted([h.symbol, h.shares] for h in holdings), account_value, as_of.isoformat(),
        execution.model_dump(mode="json"),
    ]  # fmt: skip
    return content_hash(payload)[:16]


NO_HOLDINGS = "account {account!r} has no holdings: run `alpha-nodes holdings import` (screenshots) or `alpha-nodes holdings load` (a YAML) first"
"""`PortfolioError` text when an account has no snapshot to size orders against."""


def _account(store: PortfolioStore, name: str | None) -> Account:
    """The account named `name`, else the only account; `PortfolioError` when it is unknown or ambiguous."""
    if name is None:
        accounts = store.list_accounts()
        if len(accounts) != 1:
            raise PortfolioError("name the account with --account: " + (", ".join(a.name for a in accounts) or "there are none"))
        return accounts[0]
    try:
        return store.get_account(name)
    except KeyError:
        raise PortfolioError(f"no account {name!r}: see `alpha-nodes account list`") from None


def _snapshot(store: PortfolioStore, account: Account) -> HoldingsSnapshot:
    """The account's latest holdings snapshot; `PortfolioError` naming the commands that record one when none exists."""
    snapshot = store.latest_holdings(account.account_id)
    if snapshot is None:
        raise PortfolioError(NO_HOLDINGS.format(account=account.name))
    return snapshot


async def build_orders(
    store: PortfolioStore,
    location: StoreLocation,
    campaign_id: str,
    *,
    account: str | None = None,
    portfolio_id: str | None = None,
    account_value: float | None = None,
    as_of: date | None = None,
    offline: bool = False,
) -> tuple[OrderTicket, HoldingsSnapshot]:
    """The order ticket of a stored portfolio for the trading day `as_of` (default today), without saving it.

    Holdings are the account's latest snapshot, returned with the ticket (`PortfolioError` naming `holdings
    import` and `holdings load` when there is none). The account value is `account_value`, else the snapshot's,
    else a `PortfolioError`: never the portfolio's own value. The sources come from the campaign's stored config.
    See `build_orders_for` for the rest (design/finance/portfolio.md, Orders).
    """
    acct = _account(store, account)
    snapshot = _snapshot(store, acct)
    ticket = await build_orders_for(
        store, location, campaign_id, acct, snapshot, portfolio_id=portfolio_id, account_value=account_value,
        as_of=as_of, offline=offline,
    )  # fmt: skip
    return ticket, snapshot


async def build_orders_for(
    store: PortfolioStore,
    location: StoreLocation,
    campaign_id: str,
    account: Account,
    snapshot: HoldingsSnapshot,
    *,
    portfolio_id: str | None = None,
    account_value: float | None = None,
    as_of: date | None = None,
    offline: bool = False,
) -> OrderTicket:
    """`build_orders` against a given `snapshot` (not yet saved: the app's import confirm sizes the ticket first).

    The portfolio (`portfolio_id`, default the campaign's latest) keeps its target weights; the trades are
    sized again by `trade_list` from closes on or before `as_of` against the snapshot's holdings. Execution-day
    prices size orders and never build the portfolio. `PortfolioError` when no portfolio is stored, `as_of`
    precedes its formation date or no account value is known.
    """
    holdings = snapshot.holdings
    as_of = as_of or date.today()
    stored = store.latest_portfolio(campaign_id) if portfolio_id is None else store.get_portfolio(campaign_id, portfolio_id)
    if stored is None:
        raise PortfolioError(f"no stored portfolio for campaign {campaign_id}: run `alpha-nodes portfolio` first")
    if as_of < stored.formation_date:
        raise PortfolioError(
            f"as-of {as_of} is before the portfolio's formation date {stored.formation_date}: "
            "orders are sized at or after formation"
        )
    value = account_value if account_value is not None else snapshot.account_value
    if value is None:
        raise PortfolioError("no account value: pass --account-value (the holdings snapshot recorded none)")
    execution = account.settings.execution
    spec = stored.spec.model_copy(update={"account_value": value})
    scores, _ = _load_campaign(location, campaign_id)
    markets = dict(zip(scores.symbols, scores.markets, strict=True))
    sources = open_sources_from(campaign_config(location, campaign_id).get("sources"), location, offline=offline)
    try:
        quotes, notes, bars = await _quotes(
            sources, [*stored.target.weights, *(h.symbol for h in holdings)], markets, spec, offline, as_of,
            bar_sessions=execution.range_window,
        )  # fmt: skip
    finally:
        sources.close()  # pyright: ignore[reportAttributeAccessIssue]
    trades = trade_list(stored.target, holdings, quotes, spec)
    ticket = order_ticket(trades, quotes, bars, spec, execution, as_of, holdings=holdings)
    return ticket.model_copy(update={
        "ticket_id": _ticket_id(stored.portfolio_id, holdings, spec.account_value, as_of, execution),
        "campaign_id": campaign_id, "portfolio_id": stored.portfolio_id, "notes": [*ticket.notes, *notes],
    })  # fmt: skip


def _shares(value: float) -> str:
    """Share count to up to 4 decimals, trailing zeros trimmed (as the portfolio summary shows them)."""
    return f"{value:.4f}".rstrip("0").rstrip(".")


def split_notes(notes: Sequence[str]) -> tuple[list[str], list[str]]:
    """(shortfall notes, other notes) of a ticket's notes, with the placement note dropped.

    The shortfall notes are the "worst case" lines; the CLI printout and the app's ticket view both show them
    beside the worst-case cash and the rest under notes (design/finance/portfolio.md, Orders).
    """
    shortfall = [n for n in notes if n.startswith("worst case")]
    other = [n for n in notes if n != PLACEMENT_NOTE and n not in shortfall]
    return shortfall, other


def render_ticket(ticket: OrderTicket, base_currency: str) -> str:
    """Text of the ticket: placement note, orders in placement order, skipped trades, cash and other notes.

    Each order row reads side, symbol, shares, order type, limit level with its display unit, expiry and flags.
    """
    shortfall, other = split_notes(ticket.notes)
    lines = [
        (
            f"order ticket {ticket.ticket_id} (campaign {ticket.campaign_id}, portfolio {ticket.portfolio_id}, "
            f"as of {ticket.as_of}, account {ticket.account_value:,.0f} {base_currency})"
        ),
        PLACEMENT_NOTE,
        "orders:",
    ]
    for o in ticket.orders:
        flags = f"  [{', '.join(o.flags)}]" if o.flags else ""
        lines.append(
            f"  {o.side.upper():<4} {o.symbol:<12} {_shares(o.shares):>8}  {o.order_type}  "
            f"{o.level_display:,.{LEVEL_DP}f} {o.display_unit}  {o.expiry.capitalize()}{flags}"
        )
    lines += [f"  skipped {s.symbol}: {s.reason}" for s in ticket.skipped]
    lines.append(f"cash left: {ticket.cash_left_base:,.2f} {base_currency}")
    lines.append(f"worst-case cash: {ticket.worst_case_cash_base:,.2f} {base_currency}")
    lines += [f"  {n}" for n in shortfall]
    if other:
        lines += ["notes:", *(f"  {n}" for n in other)]
    return "\n".join(lines)
