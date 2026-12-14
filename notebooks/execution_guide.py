"""A short guide to the execution model: marketable Day limit orders and the order ticket.

A marimo notebook for a human reader. Every figure is computed with the execution code itself
(`alpha_nodes.kernels.execution`, `alpha_nodes.portfolio.orders`) on a few hand-built, seeded
synthetic quotes and bars; no network, no store. An explainer, not research: nothing here measures
fills or slippage.

Open it:   uv run --group notebooks marimo edit notebooks/execution_guide.py
Read only: uv run --group notebooks marimo run notebooks/execution_guide.py

Design: documentation/design/finance/portfolio.md (Orders).
"""
# pyright: reportInvalidTypeForm=false, reportUnusedExpression=false
# (marimo passes imports between cells as parameters, and a cell shows its last expression.)

import marimo

__generated_with = "0.26.0"
app = marimo.App(width="medium", app_title="execution guide")


@app.cell
def _():
    import marimo as mo

    return (mo,)


@app.cell
def _():
    from datetime import date

    import altair as alt
    import numpy as np
    import pandas as pd
    from alpha_nodes.kernels.execution import limit_level, limit_offset, mean_daily_range
    from alpha_nodes.portfolio.models import (
        CostModel,
        ExecutionSpec,
        Holding,
        PortfolioSpec,
        Quote,
        TargetWeights,
    )
    from alpha_nodes.portfolio.orders import order_ticket
    from alpha_nodes.portfolio.trades import trade_list

    _ = alt.data_transformers.disable_max_rows()
    return (
        CostModel,
        ExecutionSpec,
        Holding,
        PortfolioSpec,
        Quote,
        TargetWeights,
        alt,
        date,
        limit_level,
        limit_offset,
        mean_daily_range,
        np,
        order_ticket,
        pd,
        trade_list,
    )


@app.cell
def _(ExecutionSpec, mo):
    mo.md(
        rf"""
        # The execution model

        You place each month's orders by hand on IG UK share dealing. This guide shows what the
        order ticket tells you to type, and why. It is an explainer: the rules are the ones in
        `documentation/design/finance/portfolio.md` (Orders), computed by the real code on made-up numbers.

        ## 1. Why a marketable Day limit

        One order type: a **limit order, expiry Day**, with the limit set a little *through* the last close:
        a buy limit above it, a sell limit below it.

        - In a normal session it fills like a market order, because the limit is already past the price.
        - It protects against an opening gap or a bad quote: you never pay more (or receive less) than the limit.
        - An unfilled order lapses at the end of the day instead of resting on the book.

        No stops (a stop-loss is a trading rule, not execution) and no resting limits.
        **Backtest (M13) assumption:** a marketable limit fills at the execution-day close plus cost; there is
        no model of non-fills. Defaults: `{ExecutionSpec().model_dump()}`.
        """
    )
    return


@app.cell
def _(date, np, pd):
    """One synthetic name's recent daily bars: 20 sessions of a random walk with a ~2 % daily range."""
    _rng = np.random.default_rng(7)
    _close = 100 * np.cumprod(1 + _rng.normal(0, 0.01, 20))
    _width = _rng.uniform(0.012, 0.03, 20)
    DEMO_BARS = pd.DataFrame(
        {
            "date": pd.bdate_range(end=date(2026, 11, 30), periods=20),
            "high": _close * (1 + _width / 2),
            "low": _close * (1 - _width / 2),
            "close": _close,
        }
    )
    return (DEMO_BARS,)


@app.cell
def _(DEMO_BARS, ExecutionSpec, alt, limit_level, limit_offset, mean_daily_range, mo):
    _spec = ExecutionSpec()
    _rng = mean_daily_range(
        DEMO_BARS["high"].to_numpy(),
        DEMO_BARS["low"].to_numpy(),
        DEMO_BARS["close"].to_numpy(),
        _spec.range_window,
    )
    _raw = _spec.range_mult * _rng
    _off = limit_offset(_rng, _spec.range_mult, _spec.min_offset_bps, _spec.max_offset_bps)
    _close = float(DEMO_BARS["close"].iloc[-1])
    _buy = limit_level(_close, _off, "buy", 2)
    _sell = limit_level(_close, _off, "sell", 2)
    _chart = (
        alt.Chart(DEMO_BARS)
        .mark_rule()
        .encode(
            x=alt.X("date:T", title=None),
            y=alt.Y("low:Q", scale=alt.Scale(zero=False), title="price"),
            y2="high:Q",
        )
        + alt.Chart(DEMO_BARS).mark_point(color="#2a7ab0").encode(x="date:T", y="close:Q")
        + alt.Chart({"values": [{"y": _buy}]}).mark_rule(color="#c0392b").encode(y="y:Q")
        + alt.Chart({"values": [{"y": _sell}]}).mark_rule(color="#2e8b57").encode(y="y:Q")
    ).properties(
        height=240,
        width=520,
        title="Last 20 sessions: range bars, close dots, buy limit (red) and sell limit (green)",
    )
    mo.vstack(
        [
            mo.md(
                rf"""
        ## 2. The limit offset

        The offset says how far through the close the limit sits. It scales with how much the name usually moves:

        1. **Daily range** = (high − low) / close, averaged over the last `range_window` = {_spec.range_window} sessions
           (`mean_daily_range`; bars with a missing or suspect value are ignored). Here: **{_rng:.2%}**.
        2. **Offset** = `range_mult` × mean range, clipped to [{_spec.min_offset_bps:g}, {_spec.max_offset_bps:g}] bps
           (`limit_offset`). Here: {_spec.range_mult} × {_rng:.2%} = {_raw * 1e4:.0f} bps, so **{_off * 1e4:.0f} bps**.
        3. **Level** (`limit_level`): buy = close × (1 + offset) rounded **up**, sell = close × (1 − offset) rounded **down**,
           to 2 decimals, so rounding never works against you. Close {_close:.2f} gives
           **buy {_buy:.2f}** and **sell {_sell:.2f}**.

        With fewer than `range_window // 2` usable bars the range is unknown, so the order gets the
        **maximum offset** ({_spec.max_offset_bps:g} bps) and the flag `no range`: the widest protection.
        """
            ),
            mo.ui.altair_chart(_chart),
        ]
    )
    return


@app.cell
def _(
    DEMO_BARS,
    CostModel,
    ExecutionSpec,
    Holding,
    PortfolioSpec,
    Quote,
    TargetWeights,
    date,
    order_ticket,
    pd,
    trade_list,
):
    """A small synthetic account: sell one US name, buy a US name and a GB name (whole shares everywhere)."""
    AS_OF = date(2026, 11, 30)
    _cost = CostModel(
        buy_bps={"GB": 50.0, "US": 10.0},
        sell_bps={"GB": 10.0, "US": 10.0},
        flat_fee={"GB": 5.0, "US": 5.0},
        fractional={},
        fx_bps=50.0,
        source="synthetic demo",
    )
    SPEC = PortfolioSpec(account_value=10_000.0, min_trade_value=100.0, cost=_cost)
    QUOTES = {
        "USA": Quote(
            symbol="USA",
            price=50.0,
            currency="USD",
            fx_to_base=0.8,
            listing_country="US",
            as_of=AS_OF,
        ),
        "USB": Quote(
            symbol="USB",
            price=40.0,
            currency="USD",
            fx_to_base=0.8,
            listing_country="US",
            as_of=AS_OF,
        ),
        "GBA.L": Quote(
            symbol="GBA.L",
            price=30.0,
            currency="GBP",
            fx_to_base=1.0,
            listing_country="GB",
            as_of=AS_OF,
        ),
    }
    HOLDINGS = [Holding(symbol="USB", shares=100.0)]
    _target = TargetWeights(
        formation_date=AS_OF, policy="demo", weights={"USA": 0.3, "GBA.L": 0.3}, cash=0.4,
        solver_status=None, ex_ante_vol=None, binding=[],
    )  # fmt: skip
    TRADES = trade_list(_target, HOLDINGS, QUOTES, SPEC)
    _bars = {s: DEMO_BARS[["high", "low", "close"]] * (q.price / 100) for s, q in QUOTES.items()}
    _bars.pop("USB")  # no bars for the name being sold: it gets the maximum offset
    TICKET = order_ticket(TRADES, QUOTES, _bars, SPEC, ExecutionSpec(), AS_OF, holdings=HOLDINGS)
    ORDER_TABLE = pd.DataFrame(
        [
            {
                "symbol": o.symbol,
                "side": o.side,
                "shares": o.shares,
                "close": o.close,
                "offset (bps)": round(o.offset_bps),
                "type in the ticket": f"{o.level_display:g} {o.display_unit}",
                "flags": ", ".join(o.flags),
            }
            for o in TICKET.orders
        ]
    )
    return ORDER_TABLE, TICKET


@app.cell
def _(ORDER_TABLE, TICKET, mo):
    mo.vstack(
        [
            mo.md(
                rf"""
        ## 3. The order ticket

        `order_ticket` turns the trade list into orders. Synthetic account: sell all of `USB`, buy `USA` (US) and
        `GBA.L` (GB). Orders are whole shares (IG UK takes whole shares only; `CostModel.fractional` exists for brokers that allow fractions).

        - **Sells first**, then buys, in trade-list order. Place the sells and wait for their fills before the
          buys, because the sale proceeds fund them: *"{TICKET.notes[0]}"*
        - **GB listings are typed in pence** (`GBp`): a close of 30.00 GBP is entered as 3000 GBp, and the level
          is shown in that unit. Other listings use their own currency. (Assumption: checked against the real IG ticket in TASK-221.)
        - `USB` has no bars here, so it shows the `no range` flag and the maximum offset.
        """
            ),
            mo.ui.table(ORDER_TABLE, selection=None),
        ]
    )
    return


@app.cell
def _(TICKET, mo):
    _short = [n for n in TICKET.notes if "short" in n]
    mo.md(
        rf"""
        ### Cash left and worst-case cash

        - **Cash left** = cash after the trades at their sizing prices (closes): **{TICKET.cash_left_base:,.2f}**.
        - **Worst-case cash** = cash if every sell fills at its (lower) limit and every buy at its (higher) limit,
          costs included: **{TICKET.worst_case_cash_base:,.2f}**.
        - The gap ({TICKET.cash_left_base - TICKET.worst_case_cash_base:,.2f}) is the most the limits can cost you.
          If worst-case cash is negative the ticket adds a **shortfall note** naming it (nothing is trimmed automatically):
          {"*" + _short[0] + "*" if _short else "here it is positive, so there is no note."}
        """
    )
    return


@app.cell
def _(mo):
    mo.md(
        r"""
        ## 4. What this does not do yet

        - **No fill modelling or slippage research.** The offset rule is a sensible default, not an estimate; the
          evidence pass on limit versus market cost is still to do (TASK-223).
        - **Sizing is at the last close.** Re-sizing at the trading day's closes comes with the
          `alpha-nodes orders` command (TASK-221), which also fetches the quotes and bars this guide makes up.
        - **No stops, resting limits, IOC or GTC,** and no exchange tick-size tables (levels use 2 decimals).
        """
    )
    return


if __name__ == "__main__":
    app.run()
