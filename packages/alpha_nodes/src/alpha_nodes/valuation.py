"""Valuation adapter: prices, fundamentals and fx combined at one day (middle calculation layer).

Thin pandas glue between the fetch frames and the `Valuation` / `ValuationChange` nodes in
`alpha_nodes.nodes.valuation_calcs`: pick the price and the periods known on a day, convert
market cap into the reporting currency through `fx`, and apply the kernels. All maths lives in
`alpha_nodes.kernels`. See documentation/design/finance/fundamentals.md, Fundamentals: pinned conventions
(Market cap, Valuation) and Currency.
"""

from datetime import date
from typing import Any, cast

import numpy as np
import pandas as pd

from alpha_nodes.kernels import capitalised_value, guarded_ratio
from alpha_nodes.metrics import ValuationResult
from alpha_nodes.money import fx_factor
from alpha_nodes.scalars import opt, ratio
from alpha_nodes.series import close_on
from alpha_nodes.statements import (
    OWNER_EARNINGS_COLUMNS,
    annual_periods,
    latest_complete,
    normalised_owner_earnings,
    period_window,
    skipped_periods,
)

DEFAULT_HURDLE_LOW = 0.06  # yield at the optimistic end of the band (value_high = OE / 6%)
DEFAULT_HURDLE_HIGH = 0.10  # yield at the pessimistic end (value_low = OE / 10%); fair price is at a 7.5% yield
MAX_PERIOD_AGE_MONTHS = 15  # earnings-based fields are None when the latest usable period ends this long before the price date
# result fields built on each latest-point input; a stale input is recorded against all of them
_DEPENDENTS = {
    "shares": ("market_cap", "earnings_yield", "pe", "owner_earnings_yield", "price_to_value"),
    "net_income": ("earnings_yield", "pe"),
    "owner_earnings": ("owner_earnings_yield", "value_low", "value_high", "price_to_value"),
}
_EARNINGS_FIELDS = ("net_income", "owner_earnings")  # the rows the staleness limit applies to


def valuation_on(
    prices: pd.DataFrame,
    fundamentals: pd.DataFrame,
    fx: pd.DataFrame,
    day: date,
    hurdle_low: float = DEFAULT_HURDLE_LOW,
    hurdle_high: float = DEFAULT_HURDLE_HIGH,
    max_period_age_months: int = MAX_PERIOD_AGE_MONTHS,
) -> ValuationResult:
    """Valuation of one company on `day`, from the price and the periods known on that day.

    Shares outstanding, net income and owner earnings each come from the newest of the last
    `MAX_STALE_PERIODS + 1` known periods holding all their inputs (`latest_complete`); every
    result field built on an older one is listed in `field_periods`. Market cap is
    `close × shares × fx` (trading to reporting currency on the price date). A missing fx rate
    gives `fx_rate = None` and None for every field that needs market cap, never 1.0. The band
    is `owner earnings / hurdle_high` to `owner earnings / hurdle_low`, None for non-positive
    owner earnings; it needs no fx. Owner earnings are the median of the last three complete years
    (`normalised_owner_earnings`); with fewer, the latest year's, noted in `field_notes`. P/E is None for net income that is non-positive or below
    1% of revenue (`MIN_DENOMINATOR_SHARE`, defined in `alpha_nodes.kernels.fundamentals`) (the yield stays), with the reason in `field_notes`.
    Earnings-based fields (earnings yield, P/E, owner-earnings yield, band, price-to-value) are
    None, with the reason in `field_notes`, when the period they rest on ends more than
    `max_period_age_months` before the price date. Rejected periods are not periods; they are
    listed in `skipped_periods`. With no known period the result has `periods=0` and no money
    fields. See documentation/design/finance/fundamentals.md, Valuation.

    Args:
        hurdle_low: required yield at the optimistic end (gives `value_high`).
        hurdle_high: required yield at the pessimistic end (gives `value_low`).
        max_period_age_months: staleness limit between a period's end and the price date.
    """
    annual = annual_periods(fundamentals, day)
    price = close_on(prices, day)
    rows = {
        "shares": latest_complete(annual, "shares_outstanding"),
        "net_income": latest_complete(annual, "net_income"),
        "owner_earnings": latest_complete(annual, *OWNER_EARNINGS_COLUMNS),
    }
    window = period_window(annual)
    price_date, close, trading_currency = price if price is not None else (None, None, None)

    stale: dict[str, date] = {}
    if len(annual):
        used = [r["period_end"].iloc[0] for r in rows.values() if len(r)]
        window = period_window(
            cast(pd.DataFrame, annual[annual["period_end"] >= min(used, default=annual["period_end"].iloc[-1])])
        )
        for key, row in rows.items():
            if len(row) and row["period_end"].iloc[0] < annual["period_end"].iloc[-1]:
                for name in _DEPENDENTS[key]:
                    stale[name] = min(stale.get(name, date.max), row["period_end"].iloc[0].date())

    notes: dict[str, str] = {}
    too_old = set()
    if price is not None:
        for key in _EARNINGS_FIELDS:
            row = rows[key]
            ended = row["period_end"].iloc[0] if len(row) else None
            if ended is not None and ended + pd.DateOffset(months=max_period_age_months) < pd.Timestamp(price[0]):
                too_old.add(key)
                for name in _DEPENDENTS[key]:
                    notes[name] = (
                        f"latest usable period {ended.date()} ends more than {max_period_age_months} months "
                        f"before price date {price[0]}"
                    )

    fx_rate = None
    if price is not None and window.currency is not None:
        fx_rate = fx_factor(fx, price[2], window.currency, price[0])
    shares = float(rows["shares"]["shares_outstanding"].iloc[0]) if len(rows["shares"]) else None
    ni_rows = rows["net_income"]
    net_income = float(ni_rows["net_income"].iloc[0]) if len(ni_rows) and "net_income" not in too_old else None
    oe, _, oe_note = normalised_owner_earnings(annual)
    if "owner_earnings" in too_old:
        oe = None
    revenue = float(ni_rows["revenue"].iloc[0]) if len(ni_rows) and "revenue" in ni_rows else float("nan")
    scale = np.array([0.0 if np.isnan(revenue) else revenue])  # no revenue: only a positive denominator is required

    market_cap = None
    if price is not None and shares is not None and fx_rate is not None:
        market_cap = price[1] * shares * fx_rate
    low = None if oe is None else opt(capitalised_value(oe, hurdle_high))
    high = None if oe is None else opt(capitalised_value(oe, hurdle_low))
    fields: dict[str, Any] = {
        "market_cap": market_cap,
        "earnings_yield": ratio(net_income, market_cap),
        "pe": None
        if market_cap is None or net_income is None
        else opt(float(guarded_ratio(np.array([market_cap]), np.array([net_income]), scale)[0])),
        "owner_earnings_yield": ratio(oe, market_cap),
        "value_low": low,
        "value_high": high,
        "price_to_value": None if low is None or high is None else ratio(market_cap, (low + high) / 2),
    }
    if oe_note and oe is not None:
        for name in _DEPENDENTS["owner_earnings"]:
            if fields[name] is not None:
                notes[name] = oe_note
    if net_income is not None and market_cap is not None and fields["pe"] is None:
        notes["pe"] = f"net_income {net_income:g} is non-positive or below 1% of revenue: P/E is not meaningful"
    return ValuationResult(
        **window.model_dump(exclude={"field_periods", "field_notes", "skipped_periods"}),
        field_notes=notes,
        skipped_periods=skipped_periods(fundamentals, day),
        price_date=price_date,
        close=close,
        trading_currency=trading_currency,
        fx_rate=fx_rate,
        **fields,
        field_periods={n: d for n, d in stale.items() if fields[n] is not None},
    )
