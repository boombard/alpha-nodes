"""Tests of the signal-lab metric assembly on synthetic panels with known answers."""

from datetime import date

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.evaluation.metrics import evaluate_signal, sector_codes, tstats
from alpha_nodes.evaluation.models import LabSpec, MarketSpec
from alpha_nodes.kernels.inference import naive_t, newey_west_t, nw_lag


def make_spec(
    *, horizons: tuple[int, ...] = (1,), rankings: tuple[str, ...] = ("market",),
    periods: tuple[dict, ...] = (),
    buy_bps: float = 5, sell_bps: float = 5, quantiles: int = 4, min_group: int = 5,
    min_names: int = 4,
) -> tuple[LabSpec, MarketSpec]:  # fmt: skip
    """A lab spec and its only market (symbols are placeholders; metrics never read them)."""
    spec = LabSpec.model_validate(
        {
            "markets": [
                {
                    "name": "T",
                    "calendar_mic": "XNYS",
                    "symbols": ["X"],
                    "cost": {"buy_bps": buy_bps, "sell_bps": sell_bps},
                }
            ],
            "signals": ["mom_12_1"],
            "horizons": list(horizons),
            "rankings": list(rankings),
            "periods": list(periods),
            "quantiles": quantiles,
            "min_group": min_group,
            "min_names": min_names,
            "history_start": date(2000, 1, 1),
            "formation_start": date(2000, 1, 1),
        }
    )
    return spec, spec.markets[0]


def panel_from_returns(fwd: np.ndarray, index: pd.DatetimeIndex) -> pd.DataFrame:
    """Levels whose one-step forward return on row t is `fwd[t]` (last row of fwd is unused)."""
    levels = np.vstack([np.full(fwd.shape[1], 100.0), 100.0 * np.cumprod(1 + fwd[:-1], axis=0)])
    return pd.DataFrame(levels, index=index, columns=[f"s{i}" for i in range(fwd.shape[1])])


def index_of(n: int) -> pd.DatetimeIndex:
    return pd.date_range("2000-01-31", periods=n, freq="ME")


def test_tstats_matches_kernels() -> None:
    x = np.array([0.1, -0.2, 0.3, 0.05, 0.12, -0.04, 0.2, 0.0])
    got = tstats(pd.Series(x).where(lambda s: s != 0.0), 3)  # one NaN is dropped
    kept = x[x != 0.0]
    lag = nw_lag(kept.size, 3)
    assert got.n == kept.size and got.nw_lag == lag
    assert got.mean == pytest.approx(kept.mean())
    assert got.t_naive == pytest.approx(naive_t(kept))
    assert got.t_nw == pytest.approx(newey_west_t(kept, lag, small_sample=True))


@pytest.mark.parametrize("values", [[], [0.5], [np.nan, 0.5, np.nan]])
def test_tstats_too_short_is_none(values: list[float]) -> None:
    got = tstats(pd.Series(values, dtype=float), 1)
    assert (got.mean, got.t_naive, got.t_nw, got.nw_lag) == (None, None, None, None)
    assert got.n == len(values) - sum(np.isnan(values))


def test_sector_codes_none_is_minus_one() -> None:
    cols = pd.Index(["a", "b", "c", "d"])
    codes = sector_codes(cols, {"a": "Energy", "b": None, "c": "Energy", "d": "Banks"})
    assert codes.tolist() == [1, -1, 1, 0] and codes.dtype.kind == "i"
    assert sector_codes(pd.Index(["z"]), {}).tolist() == [-1]  # unknown symbol


def test_perfect_signal() -> None:
    rng = np.random.default_rng(0)
    idx = index_of(24)
    signal = np.array([rng.permutation(30) for _ in idx], dtype=float)
    levels = panel_from_returns(0.001 * (1 + signal), idx)
    spec, market = make_spec(min_names=20)
    (row,) = evaluate_signal(
        pd.DataFrame(signal, index=idx, columns=levels.columns), levels, {},
        spec=spec, market=market, name="mom_12_1",
    )  # fmt: skip
    assert row.ic.n == 23 and row.ic.mean == pytest.approx(1.0)
    assert row.spread.mean is not None and row.spread.mean > 0
    assert row.top_excess.mean is not None and row.top_excess.mean > 0
    assert row.names_median == 30


def test_random_signal_ic_near_zero() -> None:
    rng = np.random.default_rng(42)
    idx = index_of(120)
    levels = panel_from_returns(rng.normal(0.01, 0.05, (120, 200)), idx)
    signal = pd.DataFrame(rng.normal(size=(120, 200)), index=idx, columns=levels.columns)
    spec, market = make_spec(min_names=20)
    (row,) = evaluate_signal(signal, levels, {}, spec=spec, market=market, name="mom_12_1")
    assert row.ic.mean is not None and abs(row.ic.mean) < 0.03


def test_sector_ranking_ignores_sector_level_differences() -> None:
    rng = np.random.default_rng(1)
    idx = index_of(30)
    n_sectors, per = 3, 10
    sector_of = np.repeat(np.arange(n_sectors), per)
    # Signal: sector offset (higher for later sectors) plus noise; returns: sector constant that
    # falls as the sector's signal rises, plus a tiny within-sector monotone term.
    signal = np.array([10.0 * sector_of + rng.normal(size=sector_of.size) for _ in idx])
    within = np.array(
        [np.concatenate([np.argsort(np.argsort(row[sector_of == k])) for k in range(n_sectors)])
         for row in signal]
    )  # fmt: skip
    fwd = 0.03 - 0.01 * sector_of + 0.0001 * within
    levels = panel_from_returns(fwd, idx)
    frame = pd.DataFrame(signal, index=idx, columns=levels.columns)
    sectors = {c: f"S{k}" for c, k in zip(levels.columns, sector_of, strict=True)}
    spec, market = make_spec(rankings=("market", "sector"), min_group=5, min_names=20)
    rows = evaluate_signal(frame, levels, sectors, spec=spec, market=market, name="mom_12_1")
    by_ranking = {r.ranking: r for r in rows}
    assert [r.ranking for r in rows] == ["market", "sector"]
    assert by_ranking["sector"].ic.mean == pytest.approx(1.0)
    assert by_ranking["market"].ic.mean is not None and by_ranking["market"].ic.mean < 0.0


def test_periods_slice_formation_dates() -> None:
    rng = np.random.default_rng(3)
    idx = index_of(40)
    levels = panel_from_returns(rng.normal(0.01, 0.05, (40, 12)), idx)
    signal = pd.DataFrame(rng.normal(size=(40, 12)), index=idx, columns=levels.columns)
    periods = [
        {"name": "first", "start": date(2000, 1, 31), "end": date(2001, 8, 31)},
        {"name": "second", "start": date(2001, 9, 30), "end": date(2003, 4, 30)},
    ]
    spec, market = make_spec(periods=tuple(periods))
    rows = evaluate_signal(signal, levels, {}, spec=spec, market=market, name="mom_12_1")
    assert [r.period for r in rows] == ["all", "first", "second"]
    assert rows[1].ic.n + rows[2].ic.n == rows[0].ic.n == 39


def test_net_uses_turnover_and_round_trip() -> None:
    rng = np.random.default_rng(5)
    idx = index_of(20)
    fwd = rng.normal(0.01, 0.05, (20, 4))
    levels = panel_from_returns(fwd, idx)
    cols = levels.columns
    spec, market = make_spec(quantiles=2, buy_bps=30, sell_bps=30, min_names=4)

    # Constant ranking: top bucket never changes, so turnover is 0 and net equals gross.
    steady = pd.DataFrame(np.tile([4.0, 3.0, 2.0, 1.0], (20, 1)), index=idx, columns=cols)
    (row,) = evaluate_signal(steady, levels, {}, spec=spec, market=market, name="mom_12_1")
    assert row.top_turnover == 0
    assert row.spread_net == row.spread.mean and row.top_excess_net == row.top_excess.mean

    # Alternating: top {s0,s1} then {s0,s2}: one of two names is new each date, both ends.
    even, odd = [4.0, 3.0, 2.0, 1.0], [4.0, 2.0, 3.0, 1.0]
    flip = pd.DataFrame([even if i % 2 == 0 else odd for i in range(20)], index=idx, columns=cols)
    (row,) = evaluate_signal(flip, levels, {}, spec=spec, market=market, name="mom_12_1")
    assert row.top_turnover == pytest.approx(0.5)
    assert row.spread.mean is not None and row.top_excess.mean is not None
    assert row.spread_net == pytest.approx(row.spread.mean - 0.006)
    assert row.top_excess_net == pytest.approx(row.top_excess.mean - 0.003)


def test_overlapping_horizon_lag() -> None:
    rng = np.random.default_rng(7)
    idx = index_of(30)
    levels = panel_from_returns(rng.normal(0.01, 0.05, (30, 10)), idx)
    signal = pd.DataFrame(rng.normal(size=(30, 10)), index=idx, columns=levels.columns)
    spec, market = make_spec(horizons=(1, 3))
    rows = evaluate_signal(signal, levels, {}, spec=spec, market=market, name="mom_12_1")
    h1, h3 = rows
    assert (h1.horizon, h3.horizon) == (1, 3)
    assert h3.ic.nw_lag is not None and h3.ic.nw_lag >= 2
    assert h3.ic.n == 27
