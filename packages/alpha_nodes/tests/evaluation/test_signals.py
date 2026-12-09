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
from alpha_nodes.kernels import skip_return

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


@pytest.mark.parametrize("name", list(get_args(SignalName)))
def test_every_signal_computes_on_toy_panel(toy_panel: PricePanel, name: SignalName) -> None:
    out = compute_signal(name, toy_panel, TOL)
    assert out.shape == (len(toy_panel.formation), toy_panel.tr.shape[1])
    assert out.iloc[-1].notna().sum() >= 4


@pytest.mark.parametrize("name", list(get_args(SignalName)))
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
