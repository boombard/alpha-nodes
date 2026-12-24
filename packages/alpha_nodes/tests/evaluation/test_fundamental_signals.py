"""Tests of the lab's fundamental value signals (`alpha_nodes.evaluation.signals`, TASK-292), on small synthetic panels.

Parity with the production `valuation_on` is the guard of the step-series implementation; the other tests pin the
point-in-time rule, staleness and the absent cases with hand values.
"""

from collections.abc import Callable
from datetime import date
from typing import Any, cast

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.evaluation.models import PanelCoverage, PricePanel, SignalName
from alpha_nodes.evaluation.signals import compute_signal
from alpha_nodes.valuation import valuation_on
from lensgraph.node import NodeContext
from lensgraph.types import CandidateRef

TOL = 7
Rows = Callable[..., pd.DataFrame]
Build = Callable[..., PricePanel]
FUND_SIGNALS: list[SignalName] = [
    "earnings_yield", "owner_earnings_yield", "ebit_ev_yield", "book_to_market", "cf_yield", "earnings_yield_5y",
]  # fmt: skip
OE = {"depreciation_amortization": 4.0, "capex": 3.0}  # owner earnings = net_income + 4 - max(3, 4) = net_income
ASSETS = {"shares_outstanding": 5.0, "net_income": 10.0, "common_equity": 50.0, "operating_cash_flow": 20.0,
          "operating_income": 15.0, "total_debt": 30.0, "cash": 10.0, **OE}  # fmt: skip


def _fx(*rows: tuple[str, float]) -> pd.DataFrame:
    days = pd.bdate_range("2018-12-01", "2023-12-31")
    return pd.DataFrame(
        [{"entity": c, "date": d, "usd_per_unit": r} for c, r in rows for d in days]
    ).astype({"usd_per_unit": float})


def _empty_fx() -> pd.DataFrame:
    return pd.DataFrame({"entity": [], "date": pd.to_datetime([]), "usd_per_unit": []})


@pytest.fixture
def build() -> Build:
    """Factory: a panel of one-column-per-symbol constant-price names (close 20) with fundamentals, business days
    2019-01-01..2023-12-29 and month-end formation dates."""

    def make(
        fundamentals: dict[str, pd.DataFrame],
        *,
        currency: str = "GBP",
        sectors: dict[str, str | None] | None = None,
        fx: pd.DataFrame | None = None,
        close: float = 20.0,
    ) -> PricePanel:
        index = pd.bdate_range("2019-01-01", "2023-12-29")
        frame = pd.DataFrame({s: np.full(len(index), close) for s in fundamentals}, index=index)
        formation = pd.DatetimeIndex(frame.groupby([index.year, index.month]).tail(1).index)
        return PricePanel(
            market="FUND", tr=frame, close=frame.copy(), sectors=sectors or {s: "Energy" for s in fundamentals},
            formation=formation,
            coverage=PanelCoverage(market="FUND", members=len(fundamentals), with_prices=len(fundamentals),
                                   exclusions=[], late_start=[], suspect_bars=0),
            fundamentals=fundamentals, trading_currency={s: currency for s in fundamentals},
            fx=_empty_fx() if fx is None else fx,
        )  # fmt: skip

    return make


def _years(rows: Rows, n: int, first: int = 2019, filed: bool = False, **cols: float | str) -> pd.DataFrame:
    """`n` annual GBP periods ending 31 December from `first`; `filed` gives them a filing date 75 days later."""
    return rows(
        *(
            {"period_end": f"{y}-12-31", "filed_at": f"{y + 1}-03-16" if filed else None, **ASSETS, **cols}
            for y in range(first, first + n)
        )
    )


def _at(panel: PricePanel, name: SignalName, day: str, symbol: str = "A") -> float:
    return float(compute_signal(name, panel, TOL).loc[pd.Timestamp(day), symbol])


def test_signal_absent_before_known_and_present_at_first_formation_on_or_after(build: Build, fundamentals_rows: Rows) -> None:
    panel = build({"A": _years(fundamentals_rows, 1, 2020, filed=True)})  # FY2020 filed 2021-03-16
    out = compute_signal("earnings_yield", panel, TOL)["A"]
    assert out.loc[:"2021-02-28"].isna().all()
    assert out.loc["2021-03-31"] == pytest.approx(10 / (20 * 5))  # first month-end on or after the filing
    assert out.loc["2021-06-30"] == pytest.approx(0.1)


def test_restatement_changes_value_only_from_its_filing_date(build: Build, fundamentals_rows: Rows) -> None:
    rows = fundamentals_rows(
        {"period_end": "2020-12-31", "filed_at": "2021-03-16", **ASSETS},
        {"period_end": "2020-12-31", "filed_at": "2021-09-10", **ASSETS, "net_income": 20.0},
    )
    panel = build({"A": rows})
    assert _at(panel, "earnings_yield", "2021-08-31") == pytest.approx(0.1)
    assert _at(panel, "earnings_yield", "2021-09-30") == pytest.approx(0.2)


def test_unfiled_row_is_known_after_the_filing_lag(build: Build, fundamentals_rows: Rows) -> None:
    panel = build({"A": _years(fundamentals_rows, 1, 2020)})  # filed_at null: known 2020-12-31 + 90 days = 2021-03-31
    assert np.isnan(_at(panel, "earnings_yield", "2021-02-26"))
    assert _at(panel, "earnings_yield", "2021-03-31") == pytest.approx(0.1)


@pytest.mark.parametrize("name", ["earnings_yield", "owner_earnings_yield"])
def test_production_parity_on_sampled_days(build: Build, fundamentals_rows: Rows, name: SignalName) -> None:
    """The lab measures the production fields: same value as `valuation_on` on every formation date."""
    rows = fundamentals_rows(
        *(
            {"period_end": f"{y}-12-31", "filed_at": f"{y + 1}-0{3 + y % 3}-10", **ASSETS,
             "net_income": 10.0 + 3 * (y % 4), "depreciation_amortization": 4.0 + y % 2, "capex": 2.0 + y % 5,
             "shares_outstanding": 5.0 + (y - 2019)}
            for y in range(2019, 2022)  # nothing after FY2021: late 2023 dates are stale, early ones unknown
        )
    )  # fmt: skip
    panel = build({"A": rows}, currency="GBP")
    prices = pd.DataFrame({"date": panel.close.index, "close": panel.close["A"].to_numpy(), "currency": "GBP"})
    lab = compute_signal(name, panel, TOL)["A"]
    field = {"earnings_yield": "earnings_yield", "owner_earnings_yield": "owner_earnings_yield"}[name]
    checked = 0
    for day, value in zip(panel.formation.date, lab.to_numpy(float), strict=True):
        expected = getattr(valuation_on(prices, rows, _empty_fx(), day), field)
        if expected is None:
            assert np.isnan(value), day
        else:
            assert value == pytest.approx(expected), day
            checked += 1
    assert checked >= 20  # the parity covers many present days, not just the absent ones


def test_production_parity_across_currencies(build: Build, fundamentals_rows: Rows) -> None:
    rows = _years(fundamentals_rows, 3, 2019, currency="USD")
    fx = _fx(("GBP", 1.25), ("USD", 1.0))
    panel = build({"A": rows}, currency="GBP", fx=fx)
    prices = pd.DataFrame({"date": panel.close.index, "close": panel.close["A"].to_numpy(), "currency": "GBP"})
    for day in ("2021-06-30", "2022-02-28"):
        expected = valuation_on(prices, rows, fx, date.fromisoformat(day)).earnings_yield
        assert expected is not None
        assert _at(panel, "earnings_yield", day) == pytest.approx(expected)
    assert _at(panel, "earnings_yield", "2021-06-30") == pytest.approx(10 / (20 * 5 * 1.25))


def test_pence_quoted_name_with_pound_statements_uses_unit_fx(build: Build, fundamentals_rows: Rows) -> None:
    """A GBp series arrives as GBP (major units): GBP statements need no conversion, and a rate is not read."""
    panel = build({"A": _years(fundamentals_rows, 1, 2020)}, currency="GBP", fx=_empty_fx())
    assert _at(panel, "earnings_yield", "2021-06-30") == pytest.approx(0.1)  # not 100x or NaN


def test_missing_fx_gives_absent_never_one(build: Build, fundamentals_rows: Rows) -> None:
    panel = build({"A": _years(fundamentals_rows, 1, 2020, currency="USD")}, currency="GBP", fx=_empty_fx())
    assert bool(compute_signal("earnings_yield", panel, TOL)["A"].isna().all())


def test_fx_older_than_a_week_is_absent(build: Build, fundamentals_rows: Rows) -> None:
    fx = _fx(("GBP", 1.25), ("USD", 1.0))
    fx = fx[fx["date"] < "2021-06-01"]
    panel = build({"A": _years(fundamentals_rows, 1, 2020, currency="USD")}, currency="GBP", fx=fx)
    assert not np.isnan(_at(panel, "earnings_yield", "2021-05-31"))
    assert np.isnan(_at(panel, "earnings_yield", "2021-06-30"))


def test_stale_period_is_absent_after_fifteen_months(build: Build, fundamentals_rows: Rows) -> None:
    panel = build({"A": _years(fundamentals_rows, 1, 2020)})  # latest period ends 2020-12-31; limit 2022-03-31
    assert _at(panel, "earnings_yield", "2022-03-31") == pytest.approx(0.1)
    for name in FUND_SIGNALS[:2]:
        assert np.isnan(_at(panel, name, "2022-04-29")), name


def test_ebit_ev_yield_hand_value_and_ev_not_positive(build: Build, fundamentals_rows: Rows) -> None:
    panel = build({
        "A": _years(fundamentals_rows, 1, 2020),
        "B": _years(fundamentals_rows, 1, 2020, cash=500.0),  # EV = 100 + 30 - 500 < 0
        "C": _years(fundamentals_rows, 1, 2020, total_debt=float("nan")),  # an input is missing
    })  # fmt: skip
    out = compute_signal("ebit_ev_yield", panel, TOL).loc["2021-06-30"]
    assert out["A"] == pytest.approx(15 / (100 + 30 - 10))
    assert np.isnan(out["B"]) and np.isnan(out["C"])


def test_ebit_ev_yield_absent_for_financials_only(build: Build, fundamentals_rows: Rows) -> None:
    rows = _years(fundamentals_rows, 1, 2020)
    panel = build({"A": rows, "B": rows}, sectors={"A": "Financials", "B": "Energy"})
    ev = compute_signal("ebit_ev_yield", panel, TOL).loc["2021-06-30"]
    assert np.isnan(ev["A"]) and not np.isnan(ev["B"])
    assert _at(panel, "earnings_yield", "2021-06-30", "A") == pytest.approx(0.1)  # other signals keep Financials


def test_book_to_market_keeps_negative_book(build: Build, fundamentals_rows: Rows) -> None:
    panel = build({"A": _years(fundamentals_rows, 1, 2020), "B": _years(fundamentals_rows, 1, 2020, common_equity=-30.0)})
    out = compute_signal("book_to_market", panel, TOL).loc["2021-06-30"]
    assert out["A"] == pytest.approx(50 / 100)
    assert out["B"] == pytest.approx(-30 / 100)


def test_cf_yield_hand_value(build: Build, fundamentals_rows: Rows) -> None:
    assert _at(build({"A": _years(fundamentals_rows, 1, 2020)}), "cf_yield", "2021-06-30") == pytest.approx(0.2)


def test_earnings_yield_5y_is_the_mean_of_five_consecutive_years(build: Build, fundamentals_rows: Rows) -> None:
    rows = fundamentals_rows(
        *({"period_end": f"{y}-12-31", **ASSETS, "net_income": ni} for y, ni in zip(range(2014, 2020), [100.0, 10.0, 20.0, 30.0, 40.0, 50.0], strict=True))
    )
    panel = build({"A": rows})
    assert _at(panel, "earnings_yield_5y", "2020-06-30") == pytest.approx(30 / 100)  # 2015-2019 mean, not 2014
    assert np.isnan(_at(panel, "earnings_yield_5y", "2019-02-28"))  # FY2018 not yet known: 2014-2017 is only 4 years


def test_earnings_yield_5y_absent_with_fewer_or_non_consecutive_years(build: Build, fundamentals_rows: Rows) -> None:
    four = _years(fundamentals_rows, 4, 2016)
    gap = fundamentals_rows(
        *({"period_end": f"{y}-12-31", **ASSETS} for y in (2014, 2016, 2017, 2018, 2019))  # 2015 missing
    )
    hole = _years(fundamentals_rows, 5, 2015)
    hole.loc[2, "net_income"] = float("nan")  # a year without net income is no partial mean either
    panel = build({"A": four, "B": gap, "C": hole})
    assert compute_signal("earnings_yield_5y", panel, TOL).loc["2020-06-30"].isna().all()


def test_symbol_without_fundamentals_or_bars_is_absent(build: Build, fundamentals_rows: Rows) -> None:
    panel = build({"A": _years(fundamentals_rows, 1, 2020)})
    bare = panel.model_copy(update={"fundamentals": {}})
    for name in FUND_SIGNALS:
        assert compute_signal(name, bare, TOL).isna().all().all(), name


def test_panel_without_loaded_fundamentals_raises(build: Build, fundamentals_rows: Rows) -> None:
    panel = build({"A": _years(fundamentals_rows, 1, 2020)}).model_copy(update={"fundamentals": None})
    with pytest.raises(ValueError, match="fundamentals"):
        compute_signal("earnings_yield", panel, TOL)


def test_repeated_calls_give_the_same_frame(build: Build, fundamentals_rows: Rows) -> None:
    """The six signals come from one memoised pass; a second call returns equal values."""
    panel = build({"A": _years(fundamentals_rows, 2, 2019)})
    first = compute_signal("earnings_yield", panel, TOL)
    pd.testing.assert_frame_equal(compute_signal("earnings_yield", panel, TOL), first)
    assert not compute_signal("cf_yield", panel, TOL).equals(first)


def _messy_filings(rows: Rows) -> pd.DataFrame:
    """EDGAR-like frame: each year is filed in its own 10-K and re-filed as a comparative in the next two, with
    restated values, omitted fields, a 2-for-1 split visible from the 2021 filings, an unfiled row, a rejected row
    and a missing year."""
    rng = np.random.default_rng(7)
    items = ("net_income", "depreciation_amortization", "capex", "shares_outstanding", "shares_diluted", "operating_income",
             "total_debt", "cash", "common_equity", "operating_cash_flow")  # fmt: skip
    out: list[dict] = []
    for year in (2014, 2015, 2016, 2017, 2019, 2020):  # no 2018
        for lag in range(3):
            filed = f"{year + 1 + lag}-03-{10 + lag}"
            split = 2.0 if year + 1 + lag >= 2021 else 1.0  # filings from 2021 restate the share counts for a split
            row = {c: float(rng.uniform(5, 50)) * (1 + 0.05 * lag) for c in items}
            row["shares_outstanding"] = row["shares_diluted"] = 10.0 * split
            if lag == 2:
                row["net_income"] = float("nan")  # a later filing omitting a field does not erase it
            # the newest periods lack one input each, so the multi-column `latest_complete` must reach back
            for gap_year, column in ((2020, "total_debt"), (2020, "operating_cash_flow"), (2019, "common_equity"), (2017, "cash")):
                if year == gap_year:
                    row[column] = float("nan")
            out.append({"period_end": f"{year}-12-31", "filed_at": filed, **row})
    out.append({"period_end": "2021-12-31", "filed_at": None, **{c: 10.0 for c in items}})  # unfiled, known 2022-03-31
    out.append({"period_end": "2020-12-31", "filed_at": "2021-04-01", "quality": "rejected", **{c: 999.0 for c in items}})
    return rows(*out)


def test_multi_filing_restated_and_split_frame_matches_production_adapters(build: Build, fundamentals_rows: Rows) -> None:
    """The numpy knowledge states reproduce `annual_periods` and the production fields on a messy EDGAR-like history."""
    from alpha_nodes.statements import annual_periods, latest_complete

    frame = _messy_filings(fundamentals_rows)
    panel = build({"A": frame})
    prices = pd.DataFrame({"date": panel.close.index, "close": panel.close["A"].to_numpy(), "currency": "GBP"})
    got: dict[str, np.ndarray] = {n: compute_signal(n, panel, TOL)["A"].to_numpy(float) for n in FUND_SIGNALS}
    seen: dict[str, int] = dict.fromkeys(FUND_SIGNALS, 0)
    for i, day in enumerate(panel.formation.date):
        val = valuation_on(prices, frame, _empty_fx(), day)
        annual = annual_periods(frame, day)

        def expect(column: str, annual: pd.DataFrame = annual, day: date = day, cap: float | None = val.market_cap) -> float:
            row = latest_complete(annual, column)
            if row.empty or cap is None or row["period_end"].iloc[0] + pd.DateOffset(months=15) < pd.Timestamp(day):
                return float("nan")
            return float(row[column].iloc[0]) / cap

        ev = latest_complete(annual, "operating_income", "total_debt", "cash")
        ev_want = float("nan")
        if not ev.empty and val.market_cap is not None and ev["period_end"].iloc[0] + pd.DateOffset(months=15) >= pd.Timestamp(day):
            enterprise = val.market_cap + float(ev["total_debt"].iloc[0]) - float(ev["cash"].iloc[0])
            ev_want = float(ev["operating_income"].iloc[0]) / enterprise if enterprise > 0 else float("nan")
        ref = {
            "ebit_ev_yield": ev_want,
            "earnings_yield": val.earnings_yield, "owner_earnings_yield": val.owner_earnings_yield,
            "book_to_market": expect("common_equity"), "cf_yield": expect("operating_cash_flow"),
        }  # fmt: skip
        for name, want in ref.items():
            want = float("nan") if want is None else want
            assert got[name][i] == pytest.approx(want, nan_ok=True), (name, day)
            seen[name] += not np.isnan(want)
        last = annual.tail(5)  # the 5-year mean: five periods ending within 4 years + slack of the newest, all with net income
        want5 = float("nan")
        if (
            val.market_cap is not None and len(last) == 5 and bool(last["net_income"].notna().all())
            and (last["period_end"].iloc[-1] - last["period_end"].iloc[0]).days <= 4 * 366 + 183
            and last["period_end"].iloc[-1] + pd.DateOffset(months=15) >= pd.Timestamp(day)
        ):  # fmt: skip
            want5 = float(np.mean(last["net_income"].to_numpy(float))) / val.market_cap
        assert got["earnings_yield_5y"][i] == pytest.approx(want5, nan_ok=True), day
        seen["earnings_yield_5y"] += not np.isnan(want5)
    # the comparison is not vacuous: the parity covers present values of the fields the frame fills
    assert all(seen[n] > 5 for n in ("earnings_yield", "owner_earnings_yield", "book_to_market", "cf_yield", "ebit_ev_yield"))


# --- profitability signals (TASK-297): not divided by market cap --------------------------------------------------

PROFIT = {"gross_profit": 40.0, "total_assets": 200.0, "total_equity": 60.0, "revenue": 100.0}


def _pyears(rows: Rows, n: int, first: int = 2019, **cols: float) -> pd.DataFrame:
    """`_years` with the profitability line items (`PROFIT`); `cols` override any."""
    return _years(rows, n, first, **cast(dict[str, Any], {**PROFIT, **cols}))


def test_gross_profitability_hand_value_and_unchanged_by_price(build: Build, fundamentals_rows: Rows) -> None:
    rows = _pyears(fundamentals_rows, 1, 2020)
    cheap, dear = build({"A": rows}, close=20.0), build({"A": rows}, close=200.0)
    assert _at(cheap, "gross_profitability", "2021-06-30") == pytest.approx(0.2)
    assert _at(dear, "gross_profitability", "2021-06-30") == pytest.approx(0.2)


def test_gross_profitability_absent_cases(build: Build, fundamentals_rows: Rows) -> None:
    ok = _pyears(fundamentals_rows, 1, 2020)
    panel = build({
        "A": ok,
        "B": _years(fundamentals_rows, 1, 2020, total_assets=0.0),
        "C": _years(fundamentals_rows, 1, 2020, total_assets=-5.0),
        "D": _years(fundamentals_rows, 1, 2020, gross_profit=float("nan")),
        "E": ok,  # Financials
    }, sectors={s: "Financials" if s == "E" else "Energy" for s in "ABCDE"})  # fmt: skip
    out = compute_signal("gross_profitability", panel, TOL).loc["2021-06-30"]
    assert out["A"] == pytest.approx(0.2)
    assert out[["B", "C", "D", "E"]].isna().all()


def test_gross_profitability_needs_a_period_at_most_fifteen_months_old(build: Build, fundamentals_rows: Rows) -> None:
    panel = build({"A": _pyears(fundamentals_rows, 1, 2020)})  # period ends 2020-12-31; limit 2022-03-31
    assert _at(panel, "gross_profitability", "2022-03-31") == pytest.approx(0.2)
    assert np.isnan(_at(panel, "gross_profitability", "2022-04-29"))


def test_profitability_signals_only_from_the_known_date_and_restate_from_filing(build: Build, fundamentals_rows: Rows) -> None:
    rows = fundamentals_rows(
        {"period_end": "2020-12-31", "filed_at": "2021-03-16", **ASSETS, **PROFIT},
        {"period_end": "2020-12-31", "filed_at": "2021-09-10", **ASSETS, **PROFIT, "gross_profit": 80.0, "operating_income": 30.0},
    )
    panel = build({"A": rows})
    names: list[tuple[SignalName, float, float]] = [("gross_profitability", 0.2, 0.4), ("roic_pretax_mean", 15 / 80, 30 / 80)]
    for name, before, after in names:
        assert np.isnan(_at(panel, name, "2021-02-26")), name
        assert _at(panel, name, "2021-03-31") == pytest.approx(before), name
        assert _at(panel, name, "2021-08-31") == pytest.approx(before), name
        assert _at(panel, name, "2021-09-30") == pytest.approx(after), name


def test_roic_pretax_mean_is_the_mean_over_all_known_periods_and_ignores_price(build: Build, fundamentals_rows: Rows) -> None:
    rows = fundamentals_rows(
        {"period_end": "2019-12-31", **ASSETS, **PROFIT, "operating_income": 8.0},
        {"period_end": "2020-12-31", **ASSETS, **PROFIT, "operating_income": 16.0, "total_debt": 100.0},
    )  # invested capital 30 + 60 - 10 = 80, then 100 + 60 - 10 = 150
    expected = np.mean([8 / 80, 16 / 150])
    assert _at(build({"A": rows}, close=20.0), "roic_pretax_mean", "2021-06-30") == pytest.approx(expected)
    assert _at(build({"A": rows}, close=500.0), "roic_pretax_mean", "2021-06-30") == pytest.approx(expected)


def test_roic_pretax_mean_absent_when_newest_period_is_stale(build: Build, fundamentals_rows: Rows) -> None:
    panel = build({"A": _pyears(fundamentals_rows, 1, 2020)})
    assert _at(panel, "roic_pretax_mean", "2022-03-31") == pytest.approx(15 / 80)
    assert np.isnan(_at(panel, "roic_pretax_mean", "2022-04-29"))


def test_roic_pretax_mean_absent_without_positive_capital_or_an_input(build: Build, fundamentals_rows: Rows) -> None:
    panel = build({
        "A": _pyears(fundamentals_rows, 1, 2020, cash=500.0),  # capital negative
        "B": _pyears(fundamentals_rows, 1, 2020, operating_income=float("nan")),
    })  # fmt: skip
    out = compute_signal("roic_pretax_mean", panel, TOL).loc["2021-06-30"]
    assert out.isna().all()


def test_roic_pretax_mean_matches_capital_returns_on_the_known_periods(build: Build, fundamentals_rows: Rows) -> None:
    """The lab ranks on what production computes: `CapitalReturns.run` over `annual_periods` known on the date."""
    from alpha_nodes.nodes.fundamental_calcs import CapitalReturns
    from alpha_nodes.statements import annual_periods

    frame = _messy_filings(fundamentals_rows)
    frame["total_equity"] = np.linspace(20.0, 90.0, len(frame))
    frame["revenue"] = np.linspace(80.0, 400.0, len(frame))
    frame.loc[frame.index % 7 == 0, "total_equity"] = float("nan")
    frame.loc[3, "total_equity"] = -50.0  # negative capital for its period
    panel = build({"A": frame})
    got = compute_signal("roic_pretax_mean", panel, TOL)["A"].to_numpy(float)
    present = 0
    for i, day in enumerate(panel.formation.date):
        annual = annual_periods(frame, day)
        mean = CapitalReturns().run(NodeContext(run_id="r", candidate=CandidateRef(id="A"), as_of=day), annual=annual).roic_pretax_mean
        used = annual.dropna(subset=["operating_income", "total_debt", "total_equity", "cash"])
        stale = used.empty or used["period_end"].iloc[-1] + pd.DateOffset(months=15) < pd.Timestamp(day)
        if mean is None or stale:
            assert np.isnan(got[i]), day
        else:
            assert got[i] == pytest.approx(mean), day
            present += 1
    assert present > 5
