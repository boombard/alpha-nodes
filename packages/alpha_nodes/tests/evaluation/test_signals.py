"""Tests for the lab's signal definitions and sampling (`alpha_nodes.evaluation.signals`)."""

from typing import get_args

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.evaluation.models import PricePanel, SignalName
from alpha_nodes.evaluation.signals import (
    SIGNALS,
    compute_signal,
    market_levels,
    sample_levels,
    sample_positions,
)
from alpha_nodes.kernels import (
    long_term_reversal,
    rolling_beta,
    rolling_residual_momentum,
    seasonal_return,
    skip_return,
)

from .conftest import TOY_GAP_SYMBOL, TOY_LATE_SYMBOL

TOL = 7


def test_signal_table_complete() -> None:
    assert set(SIGNALS) == set(get_args(SignalName))
    assert all(SIGNALS[n].name == n for n in SIGNALS)


def test_sample_positions_tolerance() -> None:
    bars = pd.DatetimeIndex(["2021-01-01", "2021-01-05", "2021-01-20"])
    formation = pd.DatetimeIndex(
        ["2020-12-31", "2021-01-05", "2021-01-13", "2021-01-12", "2021-01-31"]
    )
    # before first bar; exact; 8 days after 01-05; exactly 7 days; 11 days after 01-20
    assert sample_positions(bars, formation, TOL).tolist() == [-1, 1, -1, 1, -1]
    assert sample_positions(pd.DatetimeIndex([]), formation, TOL).tolist() == [-1] * 5


def test_sample_levels_uses_same_rule(toy_panel: PricePanel) -> None:
    levels = sample_levels(toy_panel, TOL)
    assert list(levels.columns) == list(toy_panel.tr.columns)
    assert levels.index.equals(toy_panel.formation)
    gap_end = pd.Timestamp("2021-06-30")
    assert np.isnan(levels.loc[gap_end, TOY_GAP_SYMBOL])
    assert levels.loc[pd.Timestamp("2021-07-30"), TOY_GAP_SYMBOL] == pytest.approx(
        toy_panel.tr.loc["2021-07-30", TOY_GAP_SYMBOL]
    )
    assert np.isnan(levels.loc[pd.Timestamp("2021-01-29"), TOY_LATE_SYMBOL])
    assert levels.loc[pd.Timestamp("2021-03-31"), "A"] == pytest.approx(
        toy_panel.tr.loc["2021-03-31", "A"]
    )


def test_compute_signal_late_listing_absent_until_full_window(toy_panel: PricePanel) -> None:
    out = compute_signal("mom_6_1", toy_panel, TOL)
    need = SIGNALS["mom_6_1"].bars_needed
    bars = toy_panel.tr[TOY_LATE_SYMBOL].dropna()
    for date in toy_panel.formation:
        n_bars = int((bars.index <= date).sum())
        assert bool(np.isnan(out.loc[date, TOY_LATE_SYMBOL])) == (n_bars < need)
    assert bool(out[TOY_LATE_SYMBOL].notna().any())
    present = out.notna().to_numpy().sum(axis=0)
    columns = list(out.columns)
    assert present[columns.index("A")] > present[columns.index(TOY_LATE_SYMBOL)]


def test_compute_signal_gap_symbol_absent_in_gap(toy_panel: PricePanel) -> None:
    out = compute_signal("rev_1m", toy_panel, TOL)
    assert np.isnan(out.loc[pd.Timestamp("2021-06-30"), TOY_GAP_SYMBOL])
    assert out.loc[pd.Timestamp("2021-05-31"), TOY_GAP_SYMBOL] == pytest.approx(
        out.loc[pd.Timestamp("2021-05-31"), "B"]
    )
    assert out.index.equals(toy_panel.formation)


def test_compute_signal_mom_12_1_equals_momentum_node(toy_panel: PricePanel) -> None:
    out = compute_signal("mom_12_1", toy_panel, TOL)
    for symbol in ("A", "E"):
        for date in (pd.Timestamp("2022-06-30"), pd.Timestamp("2022-12-30")):
            tr = toy_panel.tr[symbol].dropna().loc[:date]
            window = tr.to_numpy()[-253:]  # what the Momentum node slices
            assert out.loc[date, symbol] == pytest.approx(skip_return(window, 252, 21))


LONG_WINDOW = {"ltrev_60_13", "season_2_5", "resid_mom_12_1"}  # need more history than the 3-year toy panel holds
BAR_SIGNALS = [n for n in get_args(SignalName) if SIGNALS[n].grid == "bars" and SIGNALS[n].input != "fundamentals"]


@pytest.mark.parametrize("name", [n for n in get_args(SignalName) if n not in LONG_WINDOW and SIGNALS[n].input != "fundamentals"])
def test_every_signal_computes_on_toy_panel(toy_panel: PricePanel, name: SignalName) -> None:
    out = compute_signal(name, toy_panel, TOL)
    assert out.shape == (len(toy_panel.formation), toy_panel.tr.shape[1])
    assert out.iloc[-1].notna().sum() >= 4


@pytest.mark.parametrize("name", BAR_SIGNALS)
def test_signal_needs_exactly_bars_needed_bars(toy_panel: PricePanel, name: SignalName) -> None:
    """With `bars_needed - 1` bars a symbol is absent; with `bars_needed` it is present."""
    need = SIGNALS[name].bars_needed
    n = need + 5
    index = pd.bdate_range("2019-01-01", periods=n)
    walk = 100.0 * np.exp(np.cumsum(np.random.default_rng(0).normal(0.0, 0.01, n)))
    short = pd.Series(walk, index=index).iloc[n - (need - 1) :]
    full = pd.Series(walk, index=index).iloc[n - need :]
    frame = pd.DataFrame({"short": short, "full": full}, index=index)
    panel = toy_panel.model_copy(
        update={"tr": frame, "close": frame, "formation": pd.DatetimeIndex([index[-1]])}
    )
    out = compute_signal(name, panel, TOL).iloc[-1]
    assert np.isnan(out["short"])
    assert np.isfinite(out["full"])


TREND_PAIRS = [
    ("pct_above_ma_200", "pct_above_ma_200_tr"),
    ("ma_slope_200_20", "ma_slope_200_20_tr"),
]


def _dividend_panel(toy_panel: PricePanel, paying: bool) -> PricePanel:
    """Toy panel where `close` is flat-growth and `tr` additionally gains 1% a month (dividends).

    With `paying` False the TR index equals the close, as for a name without dividends.
    """
    index = toy_panel.close.index
    drip = np.exp(0.01 * (np.arange(len(index)) // 21)) if paying else 1.0
    tr = toy_panel.close.mul(drip, axis=0) if paying else toy_panel.close.copy()
    return toy_panel.model_copy(update={"tr": tr})


@pytest.mark.parametrize(("price", "tr"), TREND_PAIRS)
def test_trend_tr_signals_read_tr_index(price: str, tr: str) -> None:
    assert SIGNALS[tr].input == "tr_index"  # type: ignore[index]
    assert SIGNALS[tr].bars_needed == SIGNALS[price].bars_needed  # type: ignore[index]
    assert "total-return basis (Trend." in SIGNALS[tr].description  # type: ignore[index]  # matches the Trend node


@pytest.mark.parametrize(("price", "tr"), TREND_PAIRS)
def test_trend_price_signals_still_read_close(price: str, tr: str) -> None:
    assert SIGNALS[price].input == "close"  # type: ignore[index]
    assert "Trend." not in SIGNALS[price].description  # type: ignore[index]  # the node is on the TR basis now


def test_pct_above_ma_tr_differs_with_dividends(toy_panel: PricePanel) -> None:
    panel = _dividend_panel(toy_panel, paying=True)
    price = compute_signal("pct_above_ma_200", panel, TOL)
    total = compute_signal("pct_above_ma_200_tr", panel, TOL)
    last = panel.formation[-1]
    assert (total.loc[last, ["A", "C"]] > price.loc[last, ["A", "C"]]).all()
    # The price twin ignores the dividends entirely.
    plain = compute_signal("pct_above_ma_200", toy_panel, TOL)
    pd.testing.assert_frame_equal(price, plain)


@pytest.mark.parametrize(("price", "tr"), TREND_PAIRS)
def test_trend_tr_equals_price_without_dividends(toy_panel: PricePanel, price: str, tr: str) -> None:
    panel = _dividend_panel(toy_panel, paying=False)
    pd.testing.assert_frame_equal(
        compute_signal(price, panel, TOL),  # type: ignore[arg-type]
        compute_signal(tr, panel, TOL),  # type: ignore[arg-type]
    )


def test_rev_1m_neg_is_negated_rev_1m(toy_panel: PricePanel) -> None:
    """Same window and NaN pattern as `rev_1m`, sign flipped (high = predicted winner)."""
    pos = compute_signal("rev_1m", toy_panel, TOL)
    neg = compute_signal("rev_1m_neg", toy_panel, TOL)
    assert SIGNALS["rev_1m_neg"].bars_needed == SIGNALS["rev_1m"].bars_needed
    assert SIGNALS["rev_1m_neg"].input == SIGNALS["rev_1m"].input
    assert neg.notna().equals(pos.notna())
    pd.testing.assert_frame_equal(neg, -pos)


def _long_panel(toy_panel: PricePanel, years: int = 7) -> PricePanel:
    """Business-day panel of `years` years, two symbols growing at constant daily rates; formation at month-ends."""
    index = pd.bdate_range("2015-01-01", periods=years * 261)
    k = np.arange(len(index))
    frame = pd.DataFrame({"A": 100.0 * 1.0004**k, "B": 100.0 * 1.0001**k}, index=index)
    formation = pd.DatetimeIndex(frame.groupby([index.year, index.month]).tail(1).index)
    return toy_panel.model_copy(
        update={"tr": frame, "close": frame, "formation": formation, "sectors": {"A": "x", "B": "x"}}
    )


def _grid(panel: PricePanel, symbol: str) -> tuple[pd.DatetimeIndex, np.ndarray]:
    """Month-end dates (last bar of each calendar month) and the symbol's levels there."""
    index = pd.DatetimeIndex(panel.tr.index)
    ym = np.asarray(index.year * 12 + index.month)
    last = np.flatnonzero(np.append(ym[1:] != ym[:-1], True))
    return index[last], panel.tr[symbol].to_numpy()[last]


def test_ltrev_60_13_needs_1261_bars_and_is_negated_return(toy_panel: PricePanel) -> None:
    panel = _long_panel(toy_panel)
    out = compute_signal("ltrev_60_13", panel, TOL)
    tr = panel.tr["A"].to_numpy()
    first = out["A"].first_valid_index()
    assert first is not None
    n_bars = int(np.sum(np.asarray(panel.tr.index) <= pd.Timestamp(str(first)).to_datetime64()))
    assert n_bars >= SIGNALS["ltrev_60_13"].bars_needed
    t = n_bars - 1
    assert out.loc[first, "A"] == pytest.approx(1 - tr[t - 273] / tr[t - 1260])
    assert out.loc[first, "A"] == pytest.approx(long_term_reversal(tr[: t + 1], 1260, 273)[-1])
    assert out.loc[first, "A"] < 0  # a riser has a low value: past winners are not predicted to win


def test_season_1y_is_return_of_month_twelve_months_before_forecast_month(toy_panel: PricePanel) -> None:
    panel = _long_panel(toy_panel)
    out = compute_signal("season_1y", panel, TOL)
    ends, levels = _grid(panel, "A")  # month-end levels, row j = calendar month j
    date = panel.formation[40]  # the formation dates are the grid's month-ends
    assert panel.formation.equals(ends)
    m = 40
    assert out.loc[date, "A"] == pytest.approx(levels[m - 11] / levels[m - 12] - 1)
    assert out.loc[date, "A"] == pytest.approx(seasonal_return(levels, (1,))[m])
    # first valid formation month: needs L[m-12], so the 13th month of the panel's history
    assert out["A"].first_valid_index() == panel.formation[12]
    assert out.loc[date, "A"] > out.loc[date, "B"]  # higher growth, higher past monthly return


def test_season_2_5_needs_sixty_months_and_uses_four_lags(toy_panel: PricePanel) -> None:
    panel = _long_panel(toy_panel)
    out = compute_signal("season_2_5", panel, TOL)
    assert out["A"].first_valid_index() == panel.formation[60]
    _, levels = _grid(panel, "A")
    m = 70
    expected = np.mean([levels[m + 1 - 12 * k] / levels[m - 12 * k] - 1 for k in (2, 3, 4, 5)])
    assert out.loc[panel.formation[m], "A"] == pytest.approx(expected)


def test_season_signals_use_history_before_formation_start(toy_panel: PricePanel) -> None:
    """Formation starting late still sees the lags from the months before it."""
    panel = _long_panel(toy_panel)
    late = panel.model_copy(update={"formation": panel.formation[40:]})
    full = compute_signal("season_1y", panel, TOL)
    out = compute_signal("season_1y", late, TOL)
    assert bool(out["A"].notna().all())
    pd.testing.assert_frame_equal(out, full.loc[late.formation])


def test_season_requires_both_levels_of_each_pair_within_tolerance(toy_panel: PricePanel) -> None:
    """A symbol with no bar near L[m-12] (a gap over that month-end) is absent, as is one using L[m-11]."""
    panel = _long_panel(toy_panel)
    tr = panel.tr.copy()
    index = pd.DatetimeIndex(tr.index)
    hole = _grid(panel, "B")[0][20]  # month row 20 is absent for B: no bars from 15 days before to 15 days after
    gap = (index >= hole - pd.Timedelta(days=15)) & (index <= hole + pd.Timedelta(days=15))
    tr.loc[gap, "B"] = np.nan
    gapped = panel.model_copy(update={"tr": tr, "close": tr})
    out = compute_signal("season_1y", gapped, TOL)
    # L[20] feeds R[20] (needs L[19], L[20]) and R[21]: season_1y at m uses R[m-11], so m = 31, 32 are absent
    assert out["B"].iloc[31:33].isna().all()
    assert out["B"].iloc[30] == pytest.approx(compute_signal("season_1y", panel, TOL)["B"].iloc[30])
    assert out["B"].iloc[33] == pytest.approx(compute_signal("season_1y", panel, TOL)["B"].iloc[33])
    assert out["A"].notna().iloc[12:].all()
    # season_2_5 needs all eight levels: any of them absent drops the value
    two = compute_signal("season_2_5", gapped, TOL)["B"]
    # L[20] is a lag-pair level at m + 1 - 12k = 20 or m - 12k = 20: m in {67, 68} for k = 4 (others precede row 60)
    ok = compute_signal("season_2_5", panel, TOL)["B"]
    assert two.iloc[67:69].isna().all()
    assert two.iloc[66] == pytest.approx(ok.iloc[66]) and two.iloc[69] == pytest.approx(ok.iloc[69])


def test_low_risk_signals_are_registered_and_read_the_market() -> None:
    assert {"beta_252", "resid_mom_12_1"} <= set(get_args(SignalName))
    assert SIGNALS["beta_252"].market and SIGNALS["resid_mom_12_1"].market
    assert SIGNALS["beta_252"].bars_needed == 253  # 252 returns
    assert SIGNALS["resid_mom_12_1"].grid == "month_end"
    assert SIGNALS["resid_mom_12_1"].bars_needed == 38  # 36 regression returns + the skipped month + 1
    assert not any(d.market for n, d in SIGNALS.items() if n not in {"beta_252", "resid_mom_12_1"})


def test_market_levels_ignore_names_with_no_bar_on_a_day() -> None:
    """The market return of a day is the mean over names with a bar on that day and the day before."""
    index = pd.bdate_range("2021-01-04", periods=5)
    tr = pd.DataFrame(
        {
            "A": [100.0, 110.0, 121.0, 133.1, 146.41],  # +10% a day
            "B": [100.0, 100.0, 100.0, 100.0, 100.0],  # flat
            "C": [np.nan, 50.0, np.nan, 60.0, 66.0],  # bar on day 1, none on day 2, then back
        },
        index=index,
    )
    market = market_levels(tr)
    assert market.index.equals(tr.index)
    # day 1: A and B (C has no bar the day before); day 2: A and B (C has no bar); day 3: A and B
    # (C's previous day is missing); day 4: all three, C +10%: (10 + 0 + 10) / 3 %.
    growth = [1.0, 1.05, 1.05, 1.05, 1.0 + 0.2 / 3]
    np.testing.assert_allclose(market.to_numpy(), np.cumprod(growth), rtol=1e-12)


def test_market_levels_carry_forward_a_day_without_returns() -> None:
    index = pd.bdate_range("2021-01-04", periods=4)
    tr = pd.DataFrame({"A": [100.0, np.nan, 110.0, 121.0], "B": [100.0, np.nan, 100.0, 100.0]}, index=index)
    market = market_levels(tr)  # day 1 and day 2 have no pair of consecutive bars: level carried, never NaN
    assert not market.isna().any()
    np.testing.assert_allclose(market.to_numpy(), [1.0, 1.0, 1.0, 1.05])


def _factor_panel(toy_panel: PricePanel, betas: dict[str, float], drift: dict[str, float] | None = None,
                  years: int = 6, seed: int = 0) -> PricePanel:  # fmt: skip
    """Panel whose names have daily log return `beta x factor + noise (+ a drift in the last 300 bars)`."""
    index = pd.bdate_range("2015-01-01", periods=years * 261)
    rng = np.random.default_rng(seed)
    factor = rng.normal(0.0003, 0.01, len(index))
    cols = {}
    for name, beta in betas.items():
        r = beta * factor + rng.normal(0.0, 0.004, len(index))
        if drift and name in drift:
            r[-300:] += drift[name]
        cols[name] = 100.0 * np.exp(np.cumsum(r))
    frame = pd.DataFrame(cols, index=index)
    formation = pd.DatetimeIndex(frame.groupby([index.year, index.month]).tail(1).index)
    return toy_panel.model_copy(
        update={"tr": frame, "close": frame, "formation": formation, "sectors": dict.fromkeys(frame.columns, "x")}
    )


def test_beta_252_orders_names_by_their_known_beta(toy_panel: PricePanel) -> None:
    betas = {"L": 0.4, "M": 0.8, "N": 1.2, "O": 1.6, "P": 2.0}
    panel = _factor_panel(toy_panel, betas)
    out = compute_signal("beta_252", panel, TOL).iloc[-1]
    assert out.sort_values().index.tolist() == list(betas)  # same order as the true betas
    # Against the equal-weight market the slopes are the true betas over their mean (1.2).
    np.testing.assert_allclose(out.to_numpy(), np.array(list(betas.values())) / 1.2, atol=0.08)


def test_beta_252_equals_kernel_on_own_bars_and_equal_weight_market(toy_panel: PricePanel) -> None:
    panel = _factor_panel(toy_panel, {"A": 0.5, "B": 1.5, "C": 1.0})
    date = pd.Timestamp(str(panel.formation[-5]))
    t = int(np.searchsorted(panel.tr.index.to_numpy(), date.to_datetime64(), side="right"))
    market = market_levels(panel.tr).to_numpy()
    expected = rolling_beta(panel.tr["A"].to_numpy()[:t], market[:t])
    assert compute_signal("beta_252", panel, TOL).loc[date, "A"] == pytest.approx(expected)


def test_beta_252_aligns_the_market_to_a_names_own_bars(toy_panel: PricePanel) -> None:
    """A name with missing days is regressed on the market over its own bars: still finite, close to its beta."""
    panel = _factor_panel(toy_panel, {"A": 1.0, "B": 1.0, "C": 1.0, "D": 1.0})
    tr = panel.tr.copy()
    tr.iloc[::7, tr.columns.get_loc("A")] = np.nan  # no bar one day in seven
    gapped = panel.model_copy(update={"tr": tr, "close": tr})
    out = compute_signal("beta_252", gapped, TOL).iloc[-1]
    assert out.notna().all()
    assert out["A"] == pytest.approx(1.0, abs=0.15)  # all betas equal: any name's beta is 1 on an EW market


def test_resid_mom_12_1_equals_kernel_on_month_end_levels(toy_panel: PricePanel) -> None:
    panel = _factor_panel(toy_panel, {"A": 1.0, "B": 0.6, "C": 1.4, "D": 1.0})
    ends, levels = _grid(panel, "A")
    market = market_levels(panel.tr).loc[ends].to_numpy()
    expected = rolling_residual_momentum(levels, market)
    out = compute_signal("resid_mom_12_1", panel, TOL)
    assert panel.formation.equals(ends)
    assert out["A"].first_valid_index() == panel.formation[37]
    for m in (37, 50, len(ends) - 1):
        assert out.loc[panel.formation[m], "A"] == pytest.approx(expected[m])


def test_resid_mom_12_1_sign_follows_idiosyncratic_drift(toy_panel: PricePanel) -> None:
    betas = dict.fromkeys("ABCDEF", 1.0)
    drift = {"A": 0.002, "F": -0.002}
    panel = _factor_panel(toy_panel, betas, drift=drift, seed=3)
    last = compute_signal("resid_mom_12_1", panel, TOL).iloc[-1]
    assert last["A"] == last.max() and last["F"] == last.min()
    assert last["A"] > 0 > last["F"]


def test_resid_mom_12_1_needs_exactly_38_month_ends(toy_panel: PricePanel) -> None:
    ends = pd.date_range("2018-01-31", periods=38, freq="ME")
    rng = np.random.default_rng(0)
    walk = lambda n: 100.0 * np.exp(np.cumsum(rng.normal(0.005, 0.04, n)))
    frame = pd.DataFrame(
        {"full": walk(38), "other": walk(38), "short": np.append(np.nan, walk(37))}, index=ends
    )
    panel = toy_panel.model_copy(
        update={"tr": frame, "close": frame, "formation": ends[-1:], "sectors": dict.fromkeys(frame.columns, "x")}
    )
    out = compute_signal("resid_mom_12_1", panel, TOL).iloc[-1]
    assert np.isfinite(out["full"]) and np.isfinite(out["other"])
    assert np.isnan(out["short"])  # 37 month-ends: one short


def test_profitability_signals_are_fundamental_and_not_per_market_cap() -> None:
    from alpha_nodes.evaluation.signals import FUNDAMENTAL_SIGNALS

    profitability: tuple[SignalName, ...] = ("gross_profitability", "roic_pretax_mean")
    for name in profitability:
        assert SIGNALS[name].input == "fundamentals" and not SIGNALS[name].per_market_cap
        assert name in FUNDAMENTAL_SIGNALS
    assert SIGNALS["earnings_yield"].per_market_cap
