"""Tests for the returns kernels, plus the input-validation rules shared by every kernel."""

from collections.abc import Callable

import numpy as np
import pytest
from alpha_nodes.kernels import (
    drawdown,
    drawdown_extent,
    equal_weight_index,
    linreg_slope,
    log_returns,
    long_term_reversal,
    max_drawdown,
    realised_volatility,
    rolling_skip_return,
    rolling_std,
    seasonal_return,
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
    "drawdown": drawdown,
    "max_drawdown": max_drawdown,
    "drawdown_extent": drawdown_extent,
}
# Kernels that take returns (any sign), so non-positive values are legal for them.
SIGNED_INPUT = {"realised_volatility", "sma", "rolling_std", "linreg_slope"}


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
