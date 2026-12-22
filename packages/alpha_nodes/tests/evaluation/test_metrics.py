"""Tests of the signal-lab metric assembly on synthetic panels with known answers."""

from datetime import date

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.evaluation.metrics import (
    arm_frames,
    evaluate_difference,
    evaluate_profile,
    evaluate_signal,
    sector_codes,
    tstats,
)
from alpha_nodes.evaluation.models import ArmSpec, LabSpec, MarketSpec
from alpha_nodes.kernels.cross_section import forward_returns, rank_ic
from alpha_nodes.kernels.inference import (
    ewc_dof,
    ewc_p,
    ewc_t,
    llsw_nw_lag,
    naive_t,
    newey_west_t,
    nw_fixed_b_crit,
    nw_fixed_b_p,
)


def make_spec(
    *, horizons: tuple[int, ...] = (1,), rankings: tuple[str, ...] = ("market",),
    periods: tuple[dict, ...] = (),
    buy_bps: float = 5, sell_bps: float = 5, quantiles: int = 4, min_group: int = 5,
    min_names: int = 4, band: dict | None = None, profile_months: int = 12,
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
            "band": band,
            "profile_months": profile_months,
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


def _ar1(n: int, phi: float = 0.6, seed: int = 3) -> np.ndarray:
    rng = np.random.default_rng(seed)
    e = rng.normal(size=n)
    x = np.empty(n)
    x[0] = e[0]
    for i in range(1, n):
        x[i] = phi * x[i - 1] + e[i]
    return x + 0.2


def test_tstats_fields() -> None:
    x = _ar1(60)
    h, n = 3, x.size
    got = tstats(pd.Series(x), h)
    nu, lag = ewc_dof(n), llsw_nw_lag(n, h)
    t_ewc, t_nw = ewc_t(x, nu), newey_west_t(x, lag, small_sample=False)
    assert got.n == n and got.ewc_dof == nu and got.nw_lag == lag
    assert got.mean == pytest.approx(x.mean())
    assert got.t_naive == pytest.approx(naive_t(x))
    assert got.t_ewc == pytest.approx(t_ewc) and got.p_ewc == pytest.approx(ewc_p(t_ewc, nu))
    assert got.t_nw == pytest.approx(t_nw)
    assert got.p_nw == pytest.approx(nw_fixed_b_p(t_nw, n, lag))
    assert got.nw_crit == pytest.approx(nw_fixed_b_crit(n, lag))


def test_tstats_drops_nan_dates() -> None:
    x = _ar1(40)
    series = pd.Series(x)
    series.iloc[5] = np.nan
    got = tstats(series, 1)
    assert got.n == 39 and got.t_ewc == pytest.approx(ewc_t(np.delete(x, 5), ewc_dof(39)))


@pytest.mark.parametrize("values", [[], [0.5], [np.nan, 0.5, np.nan]])
def test_tstats_short_series_all_none(values: list[float]) -> None:
    got = tstats(pd.Series(values, dtype=float), 1)
    assert got.model_dump(exclude={"n"}) == dict.fromkeys(got.model_dump(exclude={"n"}))
    assert got.n == len(values) - sum(np.isnan(values))


def test_tstats_too_short_for_ewc() -> None:
    got = tstats(pd.Series([0.1, 0.3, -0.2]), 1)
    assert (got.t_ewc, got.p_ewc, got.ewc_dof) == (None, None, None)
    assert got.mean is not None and got.t_nw is not None and got.p_nw is not None and got.nw_lag == 2


def test_tstats_constant_series_has_no_t() -> None:
    got = tstats(pd.Series([0.1] * 30), 1)
    assert got.mean == pytest.approx(0.1)
    assert (got.t_ewc, got.p_ewc, got.t_nw, got.p_nw, got.t_naive) == (None,) * 5


def test_null_rejection_near_nominal() -> None:
    """Check 2 of documentation/research/signal-lab-inference.md, section 3: size under a null signal.

    150 names (as in the note), 156 formation rows, h = 12 so n = 144, an AR(1) (phi 0.9) signal with no
    predictive power over iid normal monthly returns (6 % vol), 300 replications.
    """
    rng = np.random.default_rng(20_261_209)
    names, rows, h, reps = 150, 156, 12, 300
    p_ewc, p_nw = [], []
    for _ in range(reps):
        levels = np.vstack([np.ones(names), np.cumprod(1 + rng.normal(0.005, 0.06, (rows, names)), axis=0)])[:rows]
        signal = np.empty((rows, names))
        signal[0] = rng.normal(size=names)
        eps = rng.normal(size=(rows, names)) * np.sqrt(1 - 0.9**2)
        for t in range(1, rows):
            signal[t] = 0.9 * signal[t - 1] + eps[t]
        ic = pd.Series(rank_ic(signal, forward_returns(levels, h)))
        stats = tstats(ic, h)
        assert stats.n == rows - h and stats.p_ewc is not None and stats.p_nw is not None
        p_ewc.append(stats.p_ewc)
        p_nw.append(stats.p_nw)
    rate_ewc, rate_nw = np.mean(np.array(p_ewc) < 0.05), np.mean(np.array(p_nw) < 0.05)
    print(f"null rejection rates: EWC {rate_ewc:.3f}, NW fixed-b {rate_nw:.3f}")
    assert 0.02 <= rate_ewc <= 0.09
    assert 0.02 <= rate_nw <= 0.11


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


def test_band_none_leaves_rows_unchanged() -> None:
    idx = index_of(12)
    levels = panel_from_returns(np.random.default_rng(1).normal(0.01, 0.05, (12, 6)), idx)
    signal = pd.DataFrame(np.random.default_rng(2).normal(size=(12, 6)), index=idx, columns=levels.columns)
    spec, market = make_spec(quantiles=2)
    (row,) = evaluate_signal(signal, levels, {}, spec=spec, market=market, name="mom_12_1")
    assert row.banded_excess is None and row.banded_buy_turnover is None and row.banded_excess_net is None


def _band_case(buy_bps: float, sell_bps: float):
    """Flip-flopping ranking with exit 0.25: from t=1 the portfolio is {s0, s1, s2} for good.

    Even rows rank s0 > s1 > s2 > s3, odd rows s0 > s2 > s1 > s3 (percentiles 1, 2/3, 1/3, 0 and
    q=2 enters at >= 0.5). s2 enters on row 1 (1 of 3 members is a buy, no sells); s1 is held at
    1/3 >= 0.25 instead of being sold. After that nothing trades, so mean buys over the 18 dates
    with a forward return and a lag is (1/3) / 18 and mean sells is 0.
    """
    idx = index_of(20)
    levels = panel_from_returns(np.random.default_rng(5).normal(0.01, 0.05, (20, 4)), idx)
    even, odd = [4.0, 3.0, 2.0, 1.0], [4.0, 2.0, 3.0, 1.0]
    flip = pd.DataFrame([even if i % 2 == 0 else odd for i in range(20)], index=idx, columns=levels.columns)
    spec, market = make_spec(quantiles=2, buy_bps=buy_bps, sell_bps=sell_bps, band={"exit_pct": 0.25})
    (row,) = evaluate_signal(flip, levels, {}, spec=spec, market=market, name="mom_12_1")
    return row


def test_banded_net_charges_buys_and_sells_separately() -> None:
    buy_only = _band_case(buy_bps=60, sell_bps=0)
    sell_only = _band_case(buy_bps=0, sell_bps=60)
    assert buy_only.banded_excess is not None and buy_only.banded_excess.mean is not None
    gross = buy_only.banded_excess.mean
    assert buy_only.banded_buy_turnover == pytest.approx(1 / 54)
    assert buy_only.banded_excess_net == pytest.approx(gross - (1 / 54) * 60 / 1e4)
    assert sell_only.banded_excess_net == pytest.approx(gross)  # no sells: sell cost is free
    both = _band_case(buy_bps=60, sell_bps=10)
    assert both.banded_excess_net == pytest.approx(gross - (1 / 54) * 60 / 1e4)


def test_banded_turnover_below_top_bucket_turnover() -> None:
    row = _band_case(buy_bps=60, sell_bps=10)
    assert row.top_turnover is not None and row.banded_buy_turnover is not None
    assert row.banded_buy_turnover < row.top_turnover  # the band holds what the top bucket churns


def test_banded_excess_is_member_mean_less_cross_section_mean() -> None:
    idx = index_of(6)
    fwd = np.tile([0.10, 0.04, 0.02, 0.0], (6, 1))  # cross-section mean 0.04
    levels = panel_from_returns(fwd, idx)
    steady = pd.DataFrame(np.tile([4.0, 3.0, 2.0, 1.0], (6, 1)), index=idx, columns=levels.columns)
    spec, market = make_spec(quantiles=2, band={"exit_pct": 0.25})
    (row,) = evaluate_signal(steady, levels, {}, spec=spec, market=market, name="mom_12_1")
    # Members: top two names (pct 1 and 2/3): mean 0.07, excess 0.03; nothing trades after the start.
    assert row.banded_excess is not None and row.banded_excess.mean == pytest.approx(0.03)
    assert row.banded_buy_turnover == 0 and row.banded_excess_net == pytest.approx(0.03)


def test_banded_turnover_skips_dates_without_banded_excess() -> None:
    """Row 5 has 6 forward returns but only 3 names with a signal: below min_names, so no excess, no turnover."""
    idx = index_of(20)
    levels = panel_from_returns(np.random.default_rng(9).normal(0.01, 0.05, (20, 6)), idx)
    values = np.tile([6.0, 5.0, 4.0, 3.0, 2.0, 1.0], (20, 1))
    values[5, :3] = np.nan  # the remaining three names would all trade on this row
    signal = pd.DataFrame(values, index=idx, columns=levels.columns)
    spec, market = make_spec(quantiles=2, band={"exit_pct": 0.25}, min_names=4)
    (row,) = evaluate_signal(signal, levels, {}, spec=spec, market=market, name="mom_12_1")
    assert row.banded_excess is not None and row.banded_excess.n == 18  # rows 0-18 less row 5
    # Row 5 (buys 1.0) is skipped; row 6 holds s3 and re-buys s0-s2 (3 of 4); 16 dates trade nothing.
    assert row.banded_buy_turnover == pytest.approx(0.75 / 17)


def _random_inputs(rows: int, names: int = 30, seed: int = 5) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    idx = index_of(rows)
    levels = panel_from_returns(rng.normal(0.01, 0.05, (rows, names)), idx)
    signal = pd.DataFrame(rng.normal(size=(rows, names)), index=idx, columns=levels.columns)
    return signal, levels


def test_profile_k1_matches_h1_ic_row() -> None:
    signal, levels = _random_inputs(60)
    spec, market = make_spec(horizons=(1,), profile_months=6)
    (row,) = evaluate_signal(signal, levels, {}, spec=spec, market=market, name="mom_12_1")
    (profile,) = evaluate_profile(signal, levels, {}, spec=spec, market=market, name="mom_12_1")
    assert [p.k for p in profile.points] == [1, 2, 3, 4, 5, 6]
    assert profile.points[0].ic == row.ic
    assert (profile.market, profile.signal, profile.ranking, profile.period) == ("T", "mom_12_1", "market", "all")


def test_profile_cum_ic_running_sum() -> None:
    signal, levels = _random_inputs(60)
    spec, market = make_spec(profile_months=5)
    (profile,) = evaluate_profile(signal, levels, {}, spec=spec, market=market, name="mom_12_1")
    means = [p.ic.mean for p in profile.points]
    assert all(m is not None for m in means)
    expected = np.cumsum([m for m in means if m is not None])
    assert [p.cum_ic for p in profile.points] == pytest.approx(expected)


def test_profile_cum_ic_none_after_gap() -> None:
    signal, levels = _random_inputs(6)  # k = 5 and 6 have no dates left
    spec, market = make_spec(profile_months=8)
    (profile,) = evaluate_profile(signal, levels, {}, spec=spec, market=market, name="mom_12_1")
    first_none = next(p.k for p in profile.points if p.ic.mean is None)
    assert 1 < first_none <= 6
    for p in profile.points:
        assert (p.cum_ic is None) == (p.k >= first_none)


def test_profile_periods_sliced() -> None:
    signal, levels = _random_inputs(40, names=12)
    periods = (
        {"name": "first", "start": date(2000, 1, 31), "end": date(2001, 8, 31)},
        {"name": "second", "start": date(2001, 9, 30), "end": date(2003, 4, 30)},
    )
    spec, market = make_spec(rankings=("market", "sector"), periods=periods, min_group=2, profile_months=3)
    sectors = {c: f"S{i % 2}" for i, c in enumerate(levels.columns)}
    rows = evaluate_profile(signal, levels, sectors, spec=spec, market=market, name="mom_12_1")
    assert [(r.ranking, r.period) for r in rows] == [
        (rk, p) for rk in ("market", "sector") for p in ("all", "first", "second")
    ]
    first, second, whole = rows[1], rows[2], rows[0]
    for k in range(3):
        assert first.points[k].ic.n + second.points[k].ic.n == whole.points[k].ic.n


def test_profile_disabled_when_zero() -> None:
    signal, levels = _random_inputs(30)
    spec, market = make_spec(profile_months=0)
    assert evaluate_profile(signal, levels, {}, spec=spec, market=market, name="mom_12_1") == []


def test_profile_detects_planted_lag() -> None:
    rng = np.random.default_rng(11)
    rows, names, lag = 120, 40, 3
    idx = index_of(rows)
    signal = rng.normal(size=(rows, names))
    # Return of month m (levels[m] -> levels[m + 1]) follows the signal formed `lag` months earlier.
    fwd = rng.normal(0.0, 0.02, (rows, names))
    fwd[lag - 1 :] += 0.03 * signal[: rows - lag + 1]
    levels = panel_from_returns(fwd, idx)
    spec, market = make_spec(profile_months=8)
    frame = pd.DataFrame(signal, index=idx, columns=levels.columns)
    (profile,) = evaluate_profile(frame, levels, {}, spec=spec, market=market, name="mom_12_1")
    peak = max(profile.points, key=lambda p: abs(p.ic.mean or 0.0))
    assert peak.k == lag
    assert peak.ic.t_ewc is not None and peak.ic.t_ewc > 3


def test_tstats_se_is_mean_over_t() -> None:
    got = tstats(pd.Series(_ar1(60)), 3)
    assert got.mean is not None and got.t_ewc is not None
    assert got.se_ewc == pytest.approx(abs(got.mean / got.t_ewc))
    assert tstats(pd.Series([1.0, 1.0, 1.0]), 1).se_ewc is None  # no t, no se


def test_row_carries_survivor_means_of_the_grid() -> None:
    rng = np.random.default_rng(0)
    idx = index_of(24)
    signal = np.array([rng.permutation(30) for _ in idx], dtype=float)
    levels = panel_from_returns(0.001 * (1 + signal), idx)
    spec, market = make_spec(min_names=20)
    (row,) = evaluate_signal(
        pd.DataFrame(signal, index=idx, columns=levels.columns), levels, {},
        spec=spec, market=market, name="mom_12_1",
    )  # fmt: skip
    assert row.bottom_mean is not None and row.top_mean is not None and row.universe_mean is not None
    assert row.bottom_mean < row.universe_mean < row.top_mean
    assert row.spread.mean == pytest.approx(row.top_mean - row.bottom_mean)
    assert row.top_excess.mean == pytest.approx(row.top_mean - row.universe_mean)


def _arm_spec(kind: str) -> ArmSpec:
    return ArmSpec(name="arm", kind=kind, value="earnings_yield", profitability="mom_12_1")  # type: ignore[arg-type]


def _two_sector_inputs() -> tuple[pd.DataFrame, pd.DataFrame, dict[str, str]]:
    """Value and profitability frames over two sectors of 10 names; sector B's profitability is far higher."""
    idx = index_of(3)
    cols = [f"s{i}" for i in range(20)]
    prof = np.tile(np.r_[np.arange(10.0), 100.0 + np.arange(10.0)], (3, 1))
    value = np.tile(np.arange(20.0), (3, 1))
    sectors = {c: "A" if i < 10 else "B" for i, c in enumerate(cols)}
    return (
        pd.DataFrame(value, index=idx, columns=cols),
        pd.DataFrame(prof, index=idx, columns=cols),
        sectors,
    )


def test_conditional_arm_uses_each_rankings_peers() -> None:
    value, prof, sectors = _two_sector_inputs()
    spec, _ = make_spec(rankings=("market", "sector"), min_group=5)
    frames = arm_frames(_arm_spec("conditional"), value, prof, sectors, spec=spec)
    kept = {r: set(f.columns[f.iloc[0].notna()]) for r, f in frames.items()}
    assert kept["market"] == {f"s{i}" for i in range(10, 20)}  # sector B's names are all above the market median
    assert kept["sector"] == {f"s{i}" for i in (5, 6, 7, 8, 9, 15, 16, 17, 18, 19)}  # top half of each sector
    assert frames["sector"].loc[:, "s5"].iloc[0] == 5.0  # the value is kept, not re-ranked


def test_restricted_and_rank_sum_arms() -> None:
    value, prof, sectors = _two_sector_inputs()
    prof.iloc[:, 0] = np.nan
    spec, _ = make_spec(rankings=("market", "sector"), min_group=5)
    restricted = arm_frames(_arm_spec("restricted"), value, prof, sectors, spec=spec)
    for frame in restricted.values():
        assert np.isnan(frame["s0"]).all() and frame["s1"].iloc[0] == 1.0
    rank_sum = arm_frames(_arm_spec("rank_sum"), value, prof, sectors, spec=spec)
    # Value and profitability are co-monotone within a sector, so each name's mean percentile is its rank.
    assert rank_sum["sector"]["s19"].iloc[0] == 1.0 and rank_sum["sector"]["s10"].iloc[0] == 0.0
    assert np.isnan(rank_sum["sector"]["s0"]).all()


def test_evaluate_signal_takes_a_frame_per_ranking() -> None:
    signal, levels = _random_inputs(40)
    sectors = {c: f"S{i % 3}" for i, c in enumerate(signal.columns)}
    other = signal.iloc[::-1].set_axis(signal.index)
    spec, market = make_spec(rankings=("market", "sector"), min_names=20)
    single = evaluate_signal(signal, levels, sectors, spec=spec, market=market, name="a1")
    mapped = evaluate_signal({"market": signal, "sector": other}, levels, sectors, spec=spec, market=market, name="a1")
    assert mapped[0] == single[0]  # market ranking uses the same frame
    assert mapped[1].ic != single[1].ic  # sector ranking uses the other one
    assert mapped[0].signal == "a1"
    assert len(evaluate_profile({"market": signal, "sector": other}, levels, sectors, spec=spec, market=market, name="a1")) == 2


def test_difference_matches_hand_computed_series() -> None:
    rng = np.random.default_rng(11)
    idx = index_of(40)
    levels = panel_from_returns(rng.normal(0.01, 0.05, (40, 30)), idx)
    cols = levels.columns
    a = pd.DataFrame(rng.normal(size=(40, 30)), index=idx, columns=cols)
    b = pd.DataFrame(rng.normal(size=(40, 30)), index=idx, columns=cols)
    spec, market = make_spec(min_names=20, buy_bps=0, sell_bps=0)
    (row,) = evaluate_difference(a, b, levels, {}, spec=spec, market=market, a_name="a", b_name="b")
    fwd = forward_returns(levels.to_numpy(), 1)
    hand = pd.Series(rank_ic(a.to_numpy(), fwd, None, 1, 20) - rank_ic(b.to_numpy(), fwd, None, 1, 20))
    assert row.ic == tstats(hand, 1)
    assert (row.a, row.b, row.ranking, row.horizon, row.period) == ("a", "b", "market", 1, "all")
    ra = evaluate_signal(a, levels, {}, spec=spec, market=market, name="a")[0]
    rb = evaluate_signal(b, levels, {}, spec=spec, market=market, name="b")[0]
    assert row.spread_net == pytest.approx(ra.spread_net - rb.spread_net)  # type: ignore[operator]
    assert row.top_excess_net == pytest.approx(ra.top_excess_net - rb.top_excess_net)  # type: ignore[operator]


def test_difference_of_a_signal_with_itself_is_zero_without_a_t() -> None:
    signal, levels = _random_inputs(40)
    spec, market = make_spec(min_names=20)
    (row,) = evaluate_difference(signal, signal, levels, {}, spec=spec, market=market, a_name="x", b_name="x")
    for stats in (row.ic, row.spread, row.top_excess):
        assert stats.mean == 0.0 and stats.t_ewc is None and stats.p_ewc is None and stats.n > 0
    assert row.spread_net == 0.0


def test_difference_uses_only_dates_where_both_are_defined() -> None:
    signal, levels = _random_inputs(40)
    gappy = signal.copy()
    gappy.iloc[:10] = np.nan
    spec, market = make_spec(min_names=20)
    (row,) = evaluate_difference(signal, gappy, levels, {}, spec=spec, market=market, a_name="x", b_name="y")
    assert row.ic.n == 29  # 39 dates with a forward return, less the 10 where b is absent
