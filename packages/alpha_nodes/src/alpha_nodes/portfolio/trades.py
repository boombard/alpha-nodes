"""Trade list sizing: target weights, current holdings and quotes to share orders.

Fits after the policy step in the portfolio pipeline (design/finance/portfolio.md, Trade list).
Pure computation, no I/O except `load_holdings`; the user places the orders by hand.
"""

import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Literal

import yaml

from alpha_nodes.portfolio.models import (
    Holding,
    PortfolioError,
    PortfolioSpec,
    Quote,
    SkippedTrade,
    TargetWeights,
    Trade,
    TradeList,
)

FRACTION_DP = 4
"""Decimal places of a fractional order's share count (rounded down). An assumption for a broker that allows fractions; IG UK does not (the MVP config sets `fractional` false everywhere)."""


class MissingCostEntry(PortfolioError):
    """The cost model has no entry for a quote's listing country (fails loudly rather than guessing)."""


def load_holdings(path: Path) -> list[Holding]:
    """Read a YAML list of `{symbol, shares}` mappings into holdings: the reader behind `alpha-nodes holdings load`."""
    return [Holding.model_validate(row) for row in yaml.safe_load(path.read_text()) or []]


def _fractional(quote: Quote, spec: PortfolioSpec) -> bool:
    """Whether the quote's listing country allows fractional orders (`CostModel.fractional`)."""
    return spec.cost.fractional.get(quote.listing_country, False)


def _floor(x: float, fractional: bool) -> float:
    """Round `x` shares down: to `FRACTION_DP` places when fractional, else to a whole share.

    Rounds to 9 places first so float noise (e.g. 0.30000000000000004 x 1e4) never costs a step.
    """
    if not fractional:
        return math.floor(x)
    scale = 10**FRACTION_DP
    return math.floor(round(x * scale, 9)) / scale


def _unit_value(quote: Quote) -> float:
    """Value of one share in the base currency."""
    return quote.price * quote.fx_to_base


def cost_rates(country: str, currency: str, side: str, spec: PortfolioSpec, symbol: str = "") -> tuple[float, float]:
    """(flat fee, proportional rate) of a trade in a listing: side and market bps, plus FX bps when `currency` is not the base.

    The one cost rule of the live trade list and the backtest (design/finance/portfolio.md, Trade list). The flat fee is
    in base currency; the rate is a fraction of the trade value. Raises `MissingCostEntry` (naming `symbol`) when the
    cost model lacks `country`.
    """
    cost = spec.cost
    try:
        bps = (cost.buy_bps if side == "buy" else cost.sell_bps)[country]
        flat = cost.flat_fee[country]
    except KeyError:
        raise MissingCostEntry(f"no cost entry for listing country {country!r} (symbol {symbol})") from None
    if currency != spec.base_currency:
        bps += cost.fx_bps
    return flat, bps / 1e4


def _cost_rates(quote: Quote, side: str, spec: PortfolioSpec) -> tuple[float, float]:
    """`cost_rates` for a quote's listing."""
    return cost_rates(quote.listing_country, quote.currency, side, spec, quote.symbol)


def trade_cost(quote: Quote, side: str, value: float, spec: PortfolioSpec) -> float:
    """Flat fee + side and market bps + FX bps when the listing currency is not the base currency."""
    flat, rate = _cost_rates(quote, side, spec)
    return flat + value * rate


def _affordable_shares(quote: Quote, wanted: float, cash: float, spec: PortfolioSpec) -> float:
    """Largest share count up to `wanted` whose value plus cost fits within `cash` (0 if none).

    Whole shares, or `FRACTION_DP` places in a fractional country.
    """
    flat, rate = _cost_rates(quote, "buy", spec)
    unit = _unit_value(quote)
    fit = (
        _floor((cash - flat) / (unit * (1 + rate)), _fractional(quote, spec)) if cash > flat else 0
    )
    return max(0, min(wanted, fit))


def trade_list(
    target: TargetWeights,
    holdings: Sequence[Holding],
    quotes: Mapping[str, Quote],
    spec: PortfolioSpec,
) -> TradeList:
    """Size the orders that move `holdings` to `target`; sells come first, then buys.

    In a whole-share country buys round down to whole shares, sells to whole shares never above the
    shares held (a fractional remainder stays), and a held symbol with no target is sold in full
    (whole shares). In a fractional country (`CostModel.fractional`) buys are sized by value and
    sells likewise, both rounded down to `FRACTION_DP` places, a full exit sells the whole holding
    and `one share exceeds target` never applies. Buys are funded from cash:
    uninvested cash plus sell proceeds net of costs; a buy is cut to what fits, walking held symbols first (top-ups) then new
    names in target order, and skipped
    when nothing fits (`insufficient cash`). `spec.min_trade_value` applies to buys and partial sells
    (`below minimum trade`), not to full exits. A buy whose target cannot afford one share is skipped
    (`one share exceeds target`); a held or target symbol with no quote is skipped (`missing quote`).
    Turnover is sum |trade value| / (2 x account value).
    """
    held = {h.symbol: h.shares for h in holdings}
    sells: list[Trade] = []
    wanted_buys: list[tuple[Quote, float]] = []
    skipped: list[SkippedTrade] = []

    for symbol in [*held, *(s for s in target.weights if s not in held)]:
        quote = quotes.get(symbol)
        if quote is None:
            skipped.append(SkippedTrade(symbol=symbol, reason="missing quote"))
            continue
        unit = _unit_value(quote)
        weight = target.weights.get(symbol, 0.0)
        current = held.get(symbol, 0.0)
        delta = weight * spec.account_value - current * unit
        fractional = _fractional(quote, spec)
        if delta > 0:
            shares = _floor(delta / unit, fractional)
            if shares == 0 and not fractional:
                skipped.append(SkippedTrade(symbol=symbol, reason="one share exceeds target"))
            else:
                wanted_buys.append((quote, shares))
            continue
        full_exit = weight == 0
        if fractional:
            shares = current if full_exit else min(_floor(-delta / unit, True), current)
        else:
            shares = (
                math.floor(current) if full_exit else min(round(-delta / unit), math.floor(current))
            )
        if shares == 0:
            continue
        value = shares * unit
        if not full_exit and value < spec.min_trade_value:
            skipped.append(SkippedTrade(symbol=symbol, reason="below minimum trade"))
            continue
        sells.append(_make_trade(quote, "sell", shares, spec))

    cash = spec.account_value - sum(
        n * _unit_value(quotes[s]) for s, n in held.items() if s in quotes
    )
    cash += sum(t.value_base - t.cost_base for t in sells)
    buys: list[Trade] = []
    for quote, wanted in wanted_buys:
        unit = _unit_value(quote)
        shares = _affordable_shares(quote, wanted, cash, spec)
        if wanted * unit < spec.min_trade_value:
            skipped.append(SkippedTrade(symbol=quote.symbol, reason="below minimum trade"))
        elif shares == 0 or shares * unit < spec.min_trade_value:
            skipped.append(SkippedTrade(symbol=quote.symbol, reason="insufficient cash"))
        else:
            trade = _make_trade(quote, "buy", shares, spec)
            cash -= trade.value_base + trade.cost_base
            buys.append(trade)

    trades = [*sells, *buys]
    return TradeList(
        trades=trades,
        skipped=skipped,
        total_cost_base=sum(t.cost_base for t in trades),
        turnover=sum(t.value_base for t in trades) / (2 * spec.account_value),
    )


def _make_trade(
    quote: Quote, side: Literal["buy", "sell"], shares: float, spec: PortfolioSpec
) -> Trade:
    """Build the `Trade` for `shares` of `quote`, with its value and cost in the base currency."""
    value = shares * _unit_value(quote)
    return Trade(
        symbol=quote.symbol, side=side, shares=shares, price=quote.price, currency=quote.currency,
        value_base=value, cost_base=trade_cost(quote, side, value, spec),
    )  # fmt: skip


def cash_left(
    result: TradeList,
    holdings: Sequence[Holding],
    quotes: Mapping[str, Quote],
    spec: PortfolioSpec,
) -> float:
    """Base-currency cash after executing `result`: account value less post-trade positions and costs.

    A held symbol with no quote counts as zero value: this understates holdings (so overstates cash by
    that position's value), as its value is unknown.
    """
    shares = {h.symbol: h.shares for h in holdings}
    for t in result.trades:
        shares[t.symbol] = shares.get(t.symbol, 0.0) + (t.shares if t.side == "buy" else -t.shares)
    invested = sum(n * _unit_value(quotes[s]) for s, n in shares.items() if s in quotes)
    return spec.account_value - invested - result.total_cost_base
