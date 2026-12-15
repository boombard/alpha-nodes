"""Tests for the returns kernels, plus the input-validation rules shared by every kernel."""

from collections.abc import Callable

import numpy as np
import pytest
from alpha_nodes.kernels import (
    compound_nav,
    drawdown,
    drawdown_extent,
    equal_weight_index,
    linreg_slope,
    log_returns,
    long_term_reversal,
    max_drawdown,
    per_period_rate,
    realised_volatility,
    residual_momentum,
    rolling_residual_momentum,
    rolling_skip_return,
    rolling_std,
    seasonal_return,
    sharpe_ratio,
    simple_returns,
    skip_return,
    sma,
    total_return_index,
)

# Every kernel as a one-array callable, for the cross-kernel validation tests below.
ALL_KERNELS: dict[str, Callable[[np.ndarray], object]] = {
    "simple_returns": simple_returns,
    "log_returns": log_returns,
    "total_return_index": lambda x: total_return_index(x, np.zeros_like(x)),
    "skip_return": lambda x: skip_return(x, 5, 2),
    "sma": lambda x: sma(x, 3),
    "rolling_std": lambda x: rolling_std(x, 3),
    "linreg_slope": lambda x: linreg_slope(x, 3),
    "realised_volatility": realised_volatility,
    "sharpe_ratio": sharpe_ratio,
    "compound_nav": compound_nav,
    "drawdown": drawdown,
    "max_drawdown": max_drawdown,
    "drawdown_extent": drawdown_extent,
}
# Kernels that take returns (any sign), so non-positive values are legal for them.
SIGNED_INPUT = {"realised_volatility", "sharpe_ratio", "compound_nav", "sma", "rolling_std", "linreg_slope"}


def test_total_return_index_hand_value() -> None:
    tr = total_return_index(np.array([100.0, 101.0, 99.0]), np.array([0.0, 0.0, 2.0]))
    np.testing.assert_allclose(tr, [1.0, 1.01, 1.01])


def test_skip_return_hand_value() -> None:
    x = np.arange(1, 300.0)
    assert skip_return(x) == pytest.approx(x[-22] / x[-253] - 1)


def test_simple_returns_hand_value() -> None:
    np.testing.assert_allclose(simple_returns(np.array([100.0, 110.0, 99.0])), [0.1, -0.1])


def test_skip_return_nan_when_short() -> None:
    assert np.isnan(skip_return(np.arange(1, 253.0)))


def test_skip_return_rejects_bad_skip() -> None:
    with pytest.raises(ValueError, match="skip"):
        skip_return(np.arange(1, 300.0), lookback=10, skip=10)


def test_total_return_index_rejects_length_mismatch() -> None:
    with pytest.raises(ValueError, match="dividends"):
        total_return_index(np.array([1.0, 2.0]), np.array([0.0]))


def test_total_return_index_rejects_negative_dividends() -> None:
    with pytest.raises(ValueError, match="dividends"):
        total_return_index(np.array([1.0, 2.0]), np.array([0.0, -1.0]))


@pytest.mark.parametrize("seed", range(3))
def test_log_and_simple_returns_agree(random_walk, seed: int) -> None:
    x = random_walk(200, seed)
    np.testing.assert_allclose(np.exp(log_returns(x)) - 1, simple_returns(x), rtol=1e-9, atol=1e-14)


@pytest.mark.parametrize("name", list(ALL_KERNELS))
@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
def test_kernels_reject_non_finite(name: str, bad: float) -> None:
    x = np.array([1.0, 2.0, bad, 4.0, 5.0, 6.0, 7.0])
    with pytest.raises(ValueError, match="finite"):
        ALL_KERNELS[name](x)


@pytest.mark.parametrize("name", [n for n in ALL_KERNELS if n not in SIGNED_INPUT])
@pytest.mark.parametrize("bad", [0.0, -1.0])
def test_kernels_reject_non_positive_prices(name: str, bad: float) -> None:
    x = np.array([1.0, 2.0, bad, 4.0, 5.0, 6.0, 7.0])
    with pytest.raises(ValueError, match="positive"):
        ALL_KERNELS[name](x)


@pytest.mark.parametrize("name", list(ALL_KERNELS))
def test_kernels_reject_2d_input(name: str) -> None:
    with pytest.raises(ValueError, match="1-D"):
        ALL_KERNELS[name](np.ones((3, 3)))


def test_rolling_skip_return_matches_scalar() -> None:
    x = 100.0 * 1.01 ** np.arange(40) + np.sin(np.arange(40))
    out = rolling_skip_return(x, 10, 3)
    assert out.shape == x.shape
    assert np.isnan(out[:10]).all()
    for t in range(10, 40):
        assert out[t] == pytest.approx(skip_return(x[: t + 1], 10, 3))


def test_rolling_skip_return_skip_zero() -> None:
    x = np.array([1.0, 2.0, 4.0, 8.0])
    np.testing.assert_allclose(
        rolling_skip_return(x, 2, 0), [np.nan, np.nan, 3.0, 3.0], equal_nan=True
    )


def test_rolling_skip_return_too_short_and_invalid() -> None:
    assert np.isnan(rolling_skip_return(np.arange(1.0, 6.0), 5, 1)).all()
    assert rolling_skip_return(np.array([]), 5, 1).size == 0
    with pytest.raises(ValueError, match="skip"):
        rolling_skip_return(np.arange(1.0, 20.0), 5, 5)
    with pytest.raises(ValueError, match="finite"):
        rolling_skip_return(np.array([1.0, np.nan, 3.0]), 1, 0)


def test_long_term_reversal_hand_value_and_sign() -> None:
    x = np.array([100.0, 80.0, 90.0, 120.0, 150.0, 60.0])
    out = long_term_reversal(x, 4, 1)
    assert np.isnan(out[:4]).all()
    assert out[4] == pytest.approx(1 - 120.0 / 100.0)  # past loser-ish (rose 20 %): negative
    assert out[5] == pytest.approx(1 - 150.0 / 80.0)
    assert out[5] < out[4]  # the more it rose over the window, the lower the value
    falling = np.array([100.0, 90.0, 80.0, 70.0, 60.0])
    assert long_term_reversal(falling, 4, 1)[4] > 0  # a past loser is the predicted winner
    np.testing.assert_allclose(out[4:], -rolling_skip_return(x, 4, 1)[4:])


def _month_levels(n: int) -> np.ndarray:
    """Month-end levels with level[j] = j + 1, so R[j] = (j + 1) / j - 1 = 1 / j."""
    return np.arange(1.0, n + 1.0)


def test_seasonal_return_one_year_hand_value() -> None:
    levels = _month_levels(30)
    out = seasonal_return(levels, (1,))
    assert np.isnan(out[:12]).all()  # needs levels[m-12]: first valid row is 12
    m = 12
    # R[m-11] = R[1] = levels[1] / levels[0] - 1 = 1.0
    assert out[m] == pytest.approx(1.0)
    m = 20  # R[9] = levels[9] / levels[8] - 1
    assert out[m] == pytest.approx(10.0 / 9.0 - 1.0)


def test_seasonal_return_years_two_to_five_is_mean_of_four_lags() -> None:
    levels = _month_levels(80)
    out = seasonal_return(levels, (2, 3, 4, 5))
    assert np.isnan(out[:60]).all()  # needs levels[m-60]
    m = 61
    expected = np.mean([(levels[m + 1 - 12 * k] / levels[m - 12 * k]) - 1 for k in (2, 3, 4, 5)])
    assert out[m] == pytest.approx(expected)
    assert out[m] == pytest.approx(np.mean([1 / (m - 12 * k + 1) for k in (2, 3, 4, 5)]))


def test_seasonal_return_absent_level_makes_value_absent() -> None:
    levels = _month_levels(80)
    levels[40] = np.nan  # L[40] feeds R[40] and R[41]
    one = seasonal_return(levels, (1,))
    assert np.isnan(one[40 + 11]) and np.isnan(one[41 + 11])  # m - 11 = 40 or 41
    assert np.isfinite(one[42 + 11]) and np.isfinite(one[39 + 11])
    many = seasonal_return(levels, (2, 3, 4, 5))
    # R[41] is the k = 2 term at m + 1 - 24 = 41, so m = 64: one of four lags absent, whole value absent
    assert np.isnan(many[64])
    assert np.isfinite(many[65])


def test_seasonal_return_short_series_and_validation() -> None:
    assert np.isnan(seasonal_return(_month_levels(12), (1,))).all()
    assert seasonal_return(np.array([]), (1,)).size == 0
    with pytest.raises(ValueError, match="years"):
        seasonal_return(_month_levels(30), ())
    with pytest.raises(ValueError, match="years"):
        seasonal_return(_month_levels(30), (1, 1))
    with pytest.raises(ValueError, match="positive"):
        seasonal_return(np.array([1.0, -1.0]), (1,))
    with pytest.raises(ValueError, match="positive"):
        seasonal_return(np.array([1.0, np.inf]), (1,))
    with pytest.raises(ValueError, match="1-D"):
        seasonal_return(np.ones((3, 3)), (1,))


def test_equal_weight_index_chains_mean_returns() -> None:
    levels = np.array([[100.0, np.nan], [110.0, np.nan], [121.0, 50.0], [133.1, 55.0]])
    out = equal_weight_index(levels)
    # day 1: only A (+10%); day 2: A (+10%), B has no previous bar; day 3: mean(+10%, +10%)
    np.testing.assert_allclose(out, [1.0, 1.1, 1.21, 1.331])


def test_equal_weight_index_averages_members_and_skips_empty_days() -> None:
    levels = np.array([[100.0, 100.0], [110.0, 90.0], [np.nan, np.nan], [121.0, 99.0]])
    out = equal_weight_index(levels)
    assert out[0] == 1.0
    assert out[1] == pytest.approx(1.0)  # mean(+10%, -10%) = 0
    assert np.isnan(out[2]) and np.isnan(out[3])  # no member has a bar on day 3 and day 2


def test_equal_weight_index_edge_cases() -> None:
    assert equal_weight_index(np.empty((0, 3))).size == 0
    np.testing.assert_array_equal(equal_weight_index(np.array([[5.0, np.nan]])), [1.0])
    with pytest.raises(ValueError):
        equal_weight_index(np.array([1.0, 2.0]))


def _monthly_levels(n: int, seed: int, drift: np.ndarray | None = None, beta: float = 1.0):
    """Month-end `(asset, market)` levels: asset log return = beta x market + noise (+ drift per month)."""
    rng = np.random.default_rng(seed)
    m_ret = rng.normal(0.006, 0.04, n - 1)
    a_ret = beta * m_ret + rng.normal(0.0, 0.02, n - 1)
    if drift is not None:
        a_ret = a_ret + drift
    levels = lambda r: 100.0 * np.exp(np.concatenate(([0.0], np.cumsum(r))))
    return levels(a_ret), levels(m_ret)


def _reference_residual_momentum(x, m, reg=36, lookback=12, skip=1) -> float:
    """Independent implementation with `lstsq`: the spec of the kernel written out in plain numpy."""
    end = len(x) - skip  # levels x[:end]; the skipped months' returns are left out
    ry = np.diff(np.log(x[end - reg - 1 : end]))
    rm = np.diff(np.log(m[end - reg - 1 : end]))
    design = np.column_stack([np.ones(reg), rm])
    coef = np.linalg.lstsq(design, ry, rcond=None)[0]
    resid = ry - design @ coef
    return float(resid[-(lookback - skip) :].sum() / resid.std(ddof=1))


@pytest.mark.parametrize("n", [38, 50, 90])
def test_residual_momentum_matches_independent_regression(n: int) -> None:
    x, m = _monthly_levels(n, seed=n, beta=1.2)
    assert residual_momentum(x, m) == pytest.approx(_reference_residual_momentum(x, m), rel=1e-9)


def test_residual_momentum_zero_for_pure_market_asset() -> None:
    """An asset equal to the market has no residual: the kernel returns nan, not a ratio of rounding noise."""
    _, m = _monthly_levels(60, seed=1)
    assert np.isnan(residual_momentum(m.copy(), m))
    assert np.isnan(residual_momentum(m * 2.5, m))  # a scaled copy has the same returns


def test_residual_momentum_sign_follows_idiosyncratic_drift() -> None:
    n = 60
    window = np.zeros(n - 1)
    window[-11 - 1 : -1] = 0.02  # the 11 signal months: returns of months m-11..m-1 (the last return is skipped)
    up, m = _monthly_levels(n, seed=2, drift=window)
    down, _ = _monthly_levels(n, seed=2, drift=-window)
    flat, _ = _monthly_levels(n, seed=2)
    assert residual_momentum(up, m) > 1.0
    assert residual_momentum(down, m) < -1.0
    assert residual_momentum(up, m) > residual_momentum(flat, m) > residual_momentum(down, m)


def test_residual_momentum_removes_the_market_move() -> None:
    """Two assets with the same idiosyncratic path but betas 0.5 and 1.8 score alike; raw momentum would not."""
    n = 60
    rng = np.random.default_rng(5)
    m_ret = rng.normal(0.006, 0.04, n - 1)
    idio = rng.normal(0.0, 0.02, n - 1)
    path = lambda beta: 100.0 * np.exp(np.concatenate(([0.0], np.cumsum(beta * m_ret + idio))))
    market = 100.0 * np.exp(np.concatenate(([0.0], np.cumsum(m_ret))))
    assert residual_momentum(path(0.5), market) == pytest.approx(residual_momentum(path(1.8), market), rel=1e-6)


def test_residual_momentum_ignores_the_skipped_month() -> None:
    x, m = _monthly_levels(60, seed=3)
    bumped = x.copy()
    bumped[-1] *= 1.5  # the formation month's own return is skipped
    assert residual_momentum(bumped, m) == pytest.approx(residual_momentum(x, m))


def test_residual_momentum_nan_when_short() -> None:
    x, m = _monthly_levels(38, seed=4)  # 36 regression returns + 1 skipped month need 38 levels
    assert np.isfinite(residual_momentum(x, m))
    assert np.isnan(residual_momentum(x[1:], m[1:]))


def test_residual_momentum_validates_inputs() -> None:
    x, m = _monthly_levels(60, seed=6)
    with pytest.raises(ValueError, match="same length"):
        residual_momentum(x, m[:-1])
    with pytest.raises(ValueError, match="skip_months"):
        residual_momentum(x, m, lookback_months=12, skip_months=12)
    with pytest.raises(ValueError, match="reg_months"):
        residual_momentum(x, m, reg_months=5, lookback_months=12)
    with pytest.raises(ValueError, match="positive"):
        residual_momentum(-x, m)


def test_rolling_residual_momentum_matches_scalar_and_propagates_absence() -> None:
    x, m = _monthly_levels(70, seed=7, beta=0.9)
    x_gap = x.copy()
    x_gap[40] = np.nan  # an absent month-end level
    out = rolling_residual_momentum(x_gap, m)
    assert out.shape == x.shape
    assert np.isnan(out[:37]).all()  # rows 0..36 lack 38 levels
    for row in (37, 39):
        assert out[row] == pytest.approx(residual_momentum(x_gap[: row + 1], m[: row + 1]))
    assert np.isfinite(out[40])  # level 40 is the skipped month of row 40: no window holds its return yet
    assert np.isnan(out[41:]).all()  # the gap's two returns sit in every window of rows 41 to 77
    clean = rolling_residual_momentum(x, m)
    assert clean[69] == pytest.approx(residual_momentum(x, m))


def test_compound_nav_hand_value() -> None:
    np.testing.assert_allclose(compound_nav(np.array([0.10, -0.10, 0.05])), [1.0, 1.1, 0.99, 1.0395])
    np.testing.assert_allclose(compound_nav(np.array([])), [1.0])


def test_compound_nav_inverts_simple_returns() -> None:
    levels = np.array([100.0, 110.0, 99.0, 120.0])
    np.testing.assert_allclose(compound_nav(simple_returns(levels)), levels / levels[0])


@pytest.mark.parametrize("bad", [-1.0, -1.5])
def test_compound_nav_rejects_total_loss(bad: float) -> None:
    with pytest.raises(ValueError, match="greater than -1"):
        compound_nav(np.array([0.01, bad]))


def test_per_period_rate_hand_value() -> None:
    assert per_period_rate(0.0, 12) == 0.0
    assert per_period_rate(1.0, 12) == pytest.approx(2 ** (1 / 12) - 1)
    assert (1 + per_period_rate(0.06, 12)) ** 12 == pytest.approx(1.06)


@pytest.mark.parametrize("annual", [-1.0, np.nan, np.inf])
def test_per_period_rate_rejects_bad_rate(annual: float) -> None:
    with pytest.raises(ValueError, match="annual_rate"):
        per_period_rate(annual, 12)
