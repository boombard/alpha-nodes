"""Tests for the limit-offset kernels (design/finance/portfolio.md, Orders)."""

import numpy as np
import pytest
from alpha_nodes.kernels.execution import limit_level, limit_offset, mean_daily_range


def test_mean_daily_range_ignores_nan_rows() -> None:
    high = np.array([11.0, np.nan, 12.0, 10.5])
    low = np.array([9.0, 9.0, 10.0, 9.5])
    close = np.array([10.0, 10.0, 10.0, 10.0])
    # ranges: 0.2, (nan row dropped), 0.2, 0.1
    assert mean_daily_range(high, low, close, window=4) == pytest.approx((0.2 + 0.2 + 0.1) / 3)


def test_mean_daily_range_uses_last_window_rows() -> None:
    high = np.array([20.0, 10.2, 10.2])
    low = np.array([5.0, 10.0, 10.0])
    close = np.array([10.0, 10.0, 10.0])
    assert mean_daily_range(high, low, close, window=2) == pytest.approx(0.02)


def test_mean_daily_range_nan_when_too_few_rows() -> None:
    nan = np.nan
    high = np.array([11.0, nan, nan, nan])
    low = np.array([9.0, nan, nan, nan])
    close = np.array([10.0, nan, nan, nan])
    assert np.isnan(mean_daily_range(high, low, close, window=4))  # 1 valid < 4 // 2


def test_limit_offset_clipped_to_bounds() -> None:
    assert limit_offset(0.001, 0.5, 20, 200) == pytest.approx(0.0020)  # 5 bps -> min 20
    assert limit_offset(0.05, 0.5, 20, 200) == pytest.approx(0.0200)  # 250 bps -> max 200
    assert limit_offset(0.02, 0.5, 20, 200) == pytest.approx(0.0100)  # inside the band


def test_limit_offset_nan_range_gives_max() -> None:
    assert limit_offset(float("nan"), 0.5, 20, 200) == pytest.approx(0.02)


def test_limit_level_buy_rounds_up_sell_rounds_down() -> None:
    assert limit_level(10.0, 0.0123, "buy", 2) == 10.13  # 10.123 up
    assert limit_level(10.0, 0.0123, "sell", 2) == 9.87  # 9.877 down


def test_limit_level_exact_value_not_bumped() -> None:
    assert limit_level(0.3, 0.1, "buy", 2) == 0.33  # 0.3 * 1.1 = 0.33000000000000007
    assert limit_level(0.3, 0.1, "sell", 2) == 0.27
