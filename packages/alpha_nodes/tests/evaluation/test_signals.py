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
