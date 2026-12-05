"""Tests for the valuation adapter (`alpha_nodes.valuation`); values are hand-computed."""

from collections.abc import Callable
from datetime import date

import pandas as pd
import pytest
from alpha_nodes.valuation import valuation_on

Rows = Callable[..., pd.DataFrame]
DAY = date(2022, 4, 1)  # prices_on() ends 2021-12-31 (a 2020 year-end is 12 months old); 2021 rows are known by now
OK = {"net_income": 10.0, "depreciation_amortization": 4.0, "capex": 3.0, "shares_outstanding": 5.0}
# owner earnings: 10 + 4 - max(3, 4) = 10 (capex below D&A adds nothing)


def prices_on(close: float = 20.0, currency: str = "USD", year: int = 2021) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "date": pd.to_datetime([f"{year}-12-28", f"{year}-12-31"]),
            "close": [close - 1, close],
            "currency": currency,
        }
    )


def fx_rows(*rows: tuple[str, str, float]) -> pd.DataFrame:
    """`fx` frame from (entity, date, usd_per_unit) triples."""
    return pd.DataFrame(
        {
            "entity": [r[0] for r in rows],
            "date": pd.to_datetime([r[1] for r in rows]),
            "usd_per_unit": [r[2] for r in rows],
        }
    )


@pytest.fixture
def fundamentals(fundamentals_rows: Rows) -> Callable[..., pd.DataFrame]:
    """Factory: rows are the year-ends of 2020 + i, in USD unless overridden."""

    def make(*rows: dict) -> pd.DataFrame:
        return fundamentals_rows(
            *({"period_end": f"{2020 + i}-12-31", "currency": "USD", **r} for i, r in enumerate(rows))
        )

    return make


def test_same_currency_hand_values(fundamentals: Callable[..., pd.DataFrame]) -> None:
    out = valuation_on(prices_on(20.0), fundamentals(OK), fx_rows(), DAY)
    assert (out.price_date, out.close, out.trading_currency, out.fx_rate) == (date(2021, 12, 31), 20.0, "USD", 1.0)
    assert out.currency == "USD"
    assert out.market_cap == pytest.approx(100.0)  # 20 * 5
    assert out.earnings_yield == pytest.approx(0.1)
    assert out.pe == pytest.approx(10.0)
    assert out.owner_earnings_yield == pytest.approx(0.1)
    assert out.value_low == pytest.approx(10 / 0.10)
    assert out.value_high == pytest.approx(10 / 0.06)
    assert out.price_to_value == pytest.approx(100 / ((10 / 0.10 + 10 / 0.06) / 2))
    assert out.field_periods == {}


def test_hurdles_are_parameters(fundamentals: Callable[..., pd.DataFrame]) -> None:
    out = valuation_on(prices_on(), fundamentals(OK), fx_rows(), DAY, hurdle_low=0.05, hurdle_high=0.10)
    assert (out.value_low, out.value_high) == (pytest.approx(100.0), pytest.approx(200.0))


def test_cross_currency_uses_fx(fundamentals: Callable[..., pd.DataFrame]) -> None:
    fx = fx_rows(("GBP", "2021-12-31", 1.25))
    out = valuation_on(prices_on(20.0, "GBP"), fundamentals(OK), fx, DAY)
    assert out.fx_rate == pytest.approx(1.25)  # USD per GBP; reporting currency is USD
    assert out.market_cap == pytest.approx(125.0)  # 20 GBP * 5 shares * 1.25
    assert out.pe == pytest.approx(12.5)


def test_missing_fx_rate_gives_none_not_one(fundamentals: Callable[..., pd.DataFrame]) -> None:
    out = valuation_on(prices_on(20.0, "GBP"), fundamentals(OK), fx_rows(), DAY)
    assert out.fx_rate is None
    for name in ("market_cap", "earnings_yield", "pe", "owner_earnings_yield", "price_to_value"):
        assert getattr(out, name) is None
    assert out.close == 20.0 and out.price_date == date(2021, 12, 31)
    assert out.value_low == pytest.approx(10 / 0.10)  # reporting-currency only: needs no fx


def test_negative_earnings_pe_none_yield_negative(fundamentals: Callable[..., pd.DataFrame]) -> None:
    row = {**OK, "net_income": -5.0}  # owner earnings: -5 + 4 - 4 = -5
    out = valuation_on(prices_on(20.0), fundamentals(row), fx_rows(), DAY)
    assert out.pe is None
    assert out.earnings_yield == pytest.approx(-0.05)


def test_negative_owner_earnings_band_none(fundamentals: Callable[..., pd.DataFrame]) -> None:
    row = {**OK, "net_income": -5.0}
    out = valuation_on(prices_on(20.0), fundamentals(row), fx_rows(), DAY)
    assert (out.value_low, out.value_high, out.price_to_value) == (None, None, None)
    assert out.owner_earnings_yield == pytest.approx(-0.05)


def test_no_known_periods_gives_zero_period_result(fundamentals: Callable[..., pd.DataFrame]) -> None:
    out = valuation_on(prices_on(20.0), fundamentals(), fx_rows(), DAY)
    assert out.periods == 0 and out.currency is None
    assert out.market_cap is None and out.pe is None and out.value_low is None
    assert out.close == 20.0  # the price side is still reported


def test_no_price_gives_none_price_fields(fundamentals: Callable[..., pd.DataFrame]) -> None:
    out = valuation_on(prices_on().iloc[0:0], fundamentals(OK), fx_rows(), DAY)
    assert out.price_date is None and out.close is None and out.market_cap is None
    assert out.value_low == pytest.approx(10 / 0.10)


def test_valuation_records_stale_shares_in_field_periods(fundamentals: Callable[..., pd.DataFrame]) -> None:
    latest = {k: v for k, v in OK.items() if k != "shares_outstanding"}
    out = valuation_on(prices_on(20.0), fundamentals(OK, latest), fx_rows(), DAY)
    assert out.last_period_end == date(2021, 12, 31)
    stale = date(2020, 12, 31)  # every field built on the shares count carries the caveat
    assert out.field_periods == dict.fromkeys(
        ("market_cap", "earnings_yield", "pe", "owner_earnings_yield", "price_to_value"), stale
    )
    assert out.market_cap == pytest.approx(100.0)
    assert out.pe == pytest.approx(10.0)  # net income from the latest period, shares from the year before


def test_pe_none_with_reason_for_near_zero_net_income(fundamentals: Callable[..., pd.DataFrame]) -> None:
    row = {**OK, "net_income": 1.0, "revenue": 1000.0}  # 0.1% of revenue: P/E of 100/1 is noise
    out = valuation_on(prices_on(20.0), fundamentals(row), fx_rows(), DAY)
    assert out.pe is None
    assert "net_income" in out.field_notes["pe"]
    assert out.earnings_yield == pytest.approx(0.01)  # the yield stays meaningful


def test_pe_none_with_reason_for_negative_net_income(fundamentals: Callable[..., pd.DataFrame]) -> None:
    out = valuation_on(prices_on(), fundamentals({**OK, "net_income": -5.0}), fx_rows(), DAY)
    assert out.pe is None and "pe" in out.field_notes


def test_rejected_latest_period_is_skipped_and_recorded(fundamentals: Callable[..., pd.DataFrame]) -> None:
    rejected = {**OK, "net_income": 999.0, "quality": "rejected", "quality_reasons": ["sparse_period"]}
    out = valuation_on(prices_on(), fundamentals(OK, rejected), fx_rows(), DAY)
    assert out.last_period_end == date(2020, 12, 31)  # the rejected 2021 row is not a period
    assert [(s.period_end, s.reason) for s in out.skipped_periods] == [
        (date(2021, 12, 31), "rejected: sparse_period")
    ]


def test_stale_latest_period_nulls_earnings_based_fields(fundamentals: Callable[..., pd.DataFrame]) -> None:
    later = date(2023, 1, 1)  # price 2022-12-31; latest year-end 2020-12-31 is 24 months back
    out = valuation_on(prices_on(year=2022), fundamentals(OK), fx_rows(), later)
    assert out.market_cap == pytest.approx(100.0)  # the price side is current
    for name in ("owner_earnings_yield", "value_low", "value_high", "price_to_value", "pe", "earnings_yield"):
        assert getattr(out, name) is None
        assert "2020-12-31" in out.field_notes[name]


def test_stale_limit_is_a_parameter_and_boundary_is_inclusive(fundamentals: Callable[..., pd.DataFrame]) -> None:
    rows = fundamentals(OK)  # latest period 2020-12-31, price 2021-12-31: exactly 12 months
    at_limit = valuation_on(prices_on(), rows, fx_rows(), DAY, max_period_age_months=12)
    assert at_limit.value_low is not None and "market_cap" not in at_limit.field_notes
    assert all("months" not in note for note in at_limit.field_notes.values())
    beyond = valuation_on(prices_on(), rows, fx_rows(), DAY, max_period_age_months=11)
    assert beyond.value_low is None and "value_low" in beyond.field_notes


def test_default_stale_limit_is_fifteen_months(fundamentals: Callable[..., pd.DataFrame]) -> None:
    ok = valuation_on(prices_on(), fundamentals(OK), fx_rows(), DAY)  # 12 months
    assert ok.value_low is not None
    # price 2022-03-31 is 15 months after 2020-12-31 (allowed); 2022-04-01 is 15 months and a day (not)
    at = pd.DataFrame({"date": pd.to_datetime(["2022-03-31"]), "close": 20.0, "currency": "USD"})
    over = pd.DataFrame({"date": pd.to_datetime(["2022-04-01"]), "close": 20.0, "currency": "USD"})
    assert valuation_on(at, fundamentals(OK), fx_rows(), date(2022, 4, 2)).value_low is not None
    assert valuation_on(over, fundamentals(OK), fx_rows(), date(2022, 4, 2)).value_low is None


def test_owner_earnings_is_the_median_of_the_last_three_years(fundamentals: Callable[..., pd.DataFrame]) -> None:
    def year(net_income: float) -> dict:
        return {**OK, "net_income": net_income, "capex": 4.0}  # capex == D&A: owner earnings = net income

    rows = fundamentals(year(900.0), year(30.0), year(10.0), year(20.0))  # 2020..2023, the last three count
    later = pd.DataFrame({"date": pd.to_datetime(["2023-12-31"]), "close": 20.0, "currency": "USD"})
    out = valuation_on(later, rows, fx_rows(), date(2024, 4, 1))
    assert out.value_low == pytest.approx(20 / 0.10)  # median(30, 10, 20), not the 900 outlier or last year
    assert out.owner_earnings_yield == pytest.approx(20 / 100)
    assert out.field_notes["value_low"] == "owner earnings: median of 3 years, 2021-12-31 to 2023-12-31"
    assert set(out.field_notes) == {"owner_earnings_yield", "value_low", "value_high", "price_to_value"}


def test_single_year_owner_earnings_is_noted(fundamentals: Callable[..., pd.DataFrame]) -> None:
    out = valuation_on(prices_on(), fundamentals(OK), fx_rows(), DAY)
    for name in ("owner_earnings_yield", "value_low", "value_high", "price_to_value"):
        assert "latest year only" in out.field_notes[name]


def test_capex_above_da_lowers_the_band(fundamentals: Callable[..., pd.DataFrame]) -> None:
    out = valuation_on(prices_on(), fundamentals({**OK, "capex": 6.0}), fx_rows(), DAY)  # 10 + 4 - 6
    assert out.value_low == pytest.approx(8 / 0.10)
