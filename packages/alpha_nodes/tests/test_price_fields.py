"""Tests for the shared per-symbol price fields (`alpha_nodes.price_fields`) against the signal lab."""

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.evaluation.signals import compute_signal
from alpha_nodes.evaluation.synthetic import synthetic_panel
from alpha_nodes.peers import PEER_FIELDS
from alpha_nodes.price_fields import FIELD_BARS, field_value

TOLERANCE = 7


@pytest.fixture(scope="module")
def panel():
    return synthetic_panel(40, 8, seed=3, drift_dispersion=0.1, listing_spread=0.5)


def tr_frame(panel, symbol: str, end: pd.Timestamp) -> pd.DataFrame:
    """A symbol's own bars up to `end` as a TotalReturnSchema-shaped frame."""
    own = panel.tr[symbol].dropna()
    own = own[own.index <= end]
    return pd.DataFrame({"date": own.index, "tr_index": own.to_numpy()}).assign(close=1.0, dividends=0.0)


@pytest.mark.parametrize("field", PEER_FIELDS)
def test_field_value_matches_lab_signal(panel, field):
    lab = compute_signal(field, panel, TOLERANCE)
    compared = present = 0
    for date in panel.formation[::7]:
        for symbol in panel.tr.columns:
            if np.isnan(panel.tr.at[date, symbol]):
                continue  # no bar on the formation date: the caller would not rank this symbol
            got = field_value(field, tr_frame(panel, symbol, date), TOLERANCE)
            want = lab.at[date, symbol]
            compared += 1
            if np.isnan(want):
                assert got is None
            else:
                present += 1
                assert got == pytest.approx(want, rel=1e-12, abs=1e-12)
    assert compared > 50 and present > 20


@pytest.mark.parametrize("field", PEER_FIELDS)
def test_field_value_short_history_none(panel, field):
    symbol = panel.tr.columns[0]
    full = tr_frame(panel, symbol, panel.tr.index[-1])
    # One bar fewer than the window, for the month-end field: fewer than 13 months.
    frame = full.iloc[: 12 * 21] if field == "season_1y" else full.iloc[: FIELD_BARS[field] - 1]
    assert field_value(field, frame) is None
    assert field_value(field, full.iloc[:0]) is None


def test_field_bars_cover_every_field():
    assert set(FIELD_BARS) == set(PEER_FIELDS)
    assert FIELD_BARS["mom_12_1"] == 253 and FIELD_BARS["max_dd_756"] == 756 and FIELD_BARS["season_1y"] == 13


def test_season_1y_hand_value_and_gap():
    dates = pd.bdate_range("2020-01-01", "2021-03-31")
    level = pd.Series(np.linspace(1.0, 3.0, len(dates)), index=dates)
    frame = pd.DataFrame({"date": dates, "tr_index": level.to_numpy(), "close": 1.0, "dividends": 0.0})
    ends = level.groupby([dates.year, dates.month]).last()
    # Last bar in March 2021 (m = Mar 2021): L[Apr 2020] / L[Mar 2020] - 1.
    assert field_value("season_1y", frame) == pytest.approx(ends[(2020, 4)] / ends[(2020, 3)] - 1)
    april = (frame["date"] >= "2020-04-01") & (frame["date"] < "2020-05-01")
    gap = frame.loc[~april].reset_index(drop=True)  # April 2020 missing
    assert field_value("season_1y", gap) is None


def test_price_fields_does_not_import_the_lab():
    import ast
    from pathlib import Path

    import alpha_nodes.price_fields as pf

    assert pf.__file__ is not None
    imported = set()
    for node in ast.walk(ast.parse(Path(pf.__file__).read_text())):
        if isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
        elif isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
    assert not any(m.startswith("alpha_nodes.evaluation") for m in imported)
