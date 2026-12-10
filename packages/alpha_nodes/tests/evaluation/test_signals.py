"""Tests for the lab's signal definitions and sampling (`alpha_nodes.evaluation.signals`)."""

from typing import get_args

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.evaluation.models import PricePanel, SignalName
from alpha_nodes.evaluation.signals import (
    SIGNALS,
    compute_signal,
    sample_levels,
    sample_positions,
)
from alpha_nodes.kernels import long_term_reversal, seasonal_return, skip_return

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


LONG_WINDOW = {"ltrev_60_13", "season_2_5"}  # need more history than the 3-year toy panel holds
BAR_SIGNALS = [n for n in get_args(SignalName) if SIGNALS[n].grid == "bars"]


@pytest.mark.parametrize("name", [n for n in get_args(SignalName) if n not in LONG_WINDOW])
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
