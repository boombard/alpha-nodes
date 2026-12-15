"""Tests for the risk kernels; TA-Lib is the oracle for volatility (tests only)."""

import numpy as np
import pytest
import talib
from alpha_nodes.kernels import (
    drawdown,
    drawdown_extent,
    log_returns,
    max_drawdown,
    max_drawdown_at,
    realised_volatility,
    rolling_beta,
    rolling_beta_at,
    rolling_volatility,
    sharpe_ratio,
)


def test_realised_volatility_hand_value() -> None:
    r = np.array([0.01, -0.02, 0.03])
    mean = r.mean()
    var = ((r - mean) ** 2).sum() / 2
    assert realised_volatility(r) == pytest.approx(np.sqrt(var) * np.sqrt(252))


def test_realised_volatility_nan_when_too_few() -> None:
    assert np.isnan(realised_volatility(np.array([0.01])))
    assert np.isnan(realised_volatility(np.array([])))


def test_max_drawdown_hand_value() -> None:
    assert max_drawdown(np.array([1.0, 2.0, 1.0, 3.0, 1.5])) == pytest.approx(-0.5)


def test_max_drawdown_nan_when_empty() -> None:
    assert np.isnan(max_drawdown(np.array([])))


def test_drawdown_extent_earliest_trough_on_tie() -> None:
    assert drawdown_extent(np.array([1.0, 2.0, 1.0, 1.0])) == (1, 2)


def test_drawdown_extent_no_drawdown_uses_last_running_max() -> None:
    assert drawdown_extent(np.array([1.0, 2.0, 3.0])) == (2, 2)
    assert drawdown_extent(np.array([1.0, 1.0])) == (1, 1)


def test_drawdown_extent_rejects_empty() -> None:
    with pytest.raises(ValueError, match="x"):
        drawdown_extent(np.array([]))


def test_drawdown_extent_matches_max_drawdown(random_walk) -> None:
    x = random_walk(300, 4)
    peak, trough = drawdown_extent(x)
    assert x[trough] / x[peak] - 1 == pytest.approx(max_drawdown(x))


@pytest.mark.parametrize("seed", range(4))
def test_max_drawdown_scale_invariant(random_walk, seed: int) -> None:
    x = random_walk(300, seed)
    assert max_drawdown(x * 37.5) == pytest.approx(max_drawdown(x), rel=1e-12)


@pytest.mark.parametrize("seed", range(4))
def test_drawdown_never_positive(random_walk, seed: int) -> None:
    assert (drawdown(random_walk(300, seed)) <= 0).all()


def test_monotone_series_has_zero_drawdown() -> None:
    x = np.cumsum(np.ones(20)) + 1
    assert max_drawdown(x) == 0.0
    assert (drawdown(x) == 0.0).all()


def test_constant_growth_has_zero_volatility() -> None:
    assert realised_volatility(np.full(50, 0.001)) == pytest.approx(0.0, abs=1e-12)


def test_realised_volatility_matches_talib_rescaled(random_walk) -> None:
    x = random_walk(500, 5)
    n = 252
    returns = np.diff(np.log(x))[-n:]
    # TA-Lib STDDEV is the population std; rescale to ddof=1, then annualise.
    pop = talib.STDDEV(returns, timeperiod=n, nbdev=1)[-1]
    expected = pop * np.sqrt(n / (n - 1)) * np.sqrt(252)
    np.testing.assert_allclose(realised_volatility(returns), expected, rtol=1e-10)


def test_rolling_volatility_matches_volatility_node_maths() -> None:
    x = 100.0 * np.exp(np.cumsum(np.random.default_rng(2).normal(0, 0.01, 80)))
    out = rolling_volatility(x, 20, 252)
    assert np.isnan(out[:20]).all()
    for t in (20, 45, 79):
        expected = realised_volatility(log_returns(x[t - 20 : t + 1]), 252)
        assert out[t] == pytest.approx(expected)


def test_rolling_volatility_short_and_non_finite() -> None:
    assert np.isnan(rolling_volatility(np.arange(1.0, 6.0), 5)).all()
    with pytest.raises(ValueError, match="finite"):
        rolling_volatility(np.array([1.0, np.nan, 2.0]), 2)


def test_max_drawdown_at_matches_max_drawdown() -> None:
    x = np.array([1.0, 2.0, 1.0, 3.0, 1.5, 2.0, 0.5, 4.0])
    at = np.array([1, 3, 4, 6, 7])
    out = max_drawdown_at(x, 4, at)
    assert np.isnan(out[:1]).all()  # at=1 < window-1
    for value, i in zip(out[1:], at[1:], strict=True):
        assert value == pytest.approx(max_drawdown(x[i - 3 : i + 1]))
    assert out[2] == pytest.approx(-0.5)


def test_max_drawdown_at_short_empty_and_invalid() -> None:
    assert np.isnan(max_drawdown_at(np.array([1.0, 2.0]), 5, np.array([0, 1]))).all()
    assert max_drawdown_at(np.array([1.0, 2.0]), 1, np.array([], dtype=int)).size == 0
    with pytest.raises(ValueError, match="at"):
        max_drawdown_at(np.array([1.0, 2.0]), 1, np.array([2]))
    with pytest.raises(ValueError, match="finite"):
        max_drawdown_at(np.array([1.0, np.nan]), 1, np.array([0]))


def _market_and_asset(beta: float, n: int = 400, noise: float = 0.002, seed: int = 0):
    """Market levels and an asset whose daily log return is `beta` x the market's plus noise."""
    rng = np.random.default_rng(seed)
    m_ret = rng.normal(0.0004, 0.01, n - 1)
    a_ret = beta * m_ret + rng.normal(0.0, noise, n - 1)
    levels = lambda r: 100.0 * np.exp(np.concatenate(([0.0], np.cumsum(r))))
    return levels(a_ret), levels(m_ret)


def test_rolling_beta_recovers_known_slope() -> None:
    asset, market = _market_and_asset(1.3)
    assert rolling_beta(asset, market) == pytest.approx(1.3, abs=0.02)


def test_rolling_beta_uses_only_the_last_window_returns() -> None:
    asset, market = _market_and_asset(1.3, n=300)
    # Prepend a regime with another beta: the last 252 returns still give 1.3.
    old_asset, old_market = _market_and_asset(-0.5, n=100, seed=1)
    a = np.concatenate((old_asset, old_asset[-1] * asset[1:] / asset[0]))
    m = np.concatenate((old_market, old_market[-1] * market[1:] / market[0]))
    assert rolling_beta(a, m) == pytest.approx(1.3, abs=0.03)


def test_rolling_beta_nan_when_short() -> None:
    asset, market = _market_and_asset(1.0, n=252)  # 251 returns: one short of a full window
    assert np.isnan(rolling_beta(asset, market))
    asset, market = _market_and_asset(1.0, n=253)
    assert np.isfinite(rolling_beta(asset, market))


def test_rolling_beta_nan_for_a_flat_market() -> None:
    asset, _ = _market_and_asset(1.0, n=300)
    assert np.isnan(rolling_beta(asset, np.full(300, 100.0)))


def test_rolling_beta_validates_inputs() -> None:
    asset, market = _market_and_asset(1.0, n=300)
    with pytest.raises(ValueError, match="same length"):
        rolling_beta(asset, market[:-1])
    with pytest.raises(ValueError, match="window"):
        rolling_beta(asset, market, window=1)
    with pytest.raises(ValueError, match="positive"):
        rolling_beta(asset, -market)


def test_rolling_beta_at_matches_scalar_at_each_index() -> None:
    asset, market = _market_and_asset(0.8, n=400, seed=3)
    at = np.array([10, 251, 252, 300, 399])
    out = rolling_beta_at(asset, market, 252, at)
    expected = [rolling_beta(asset[: i + 1], market[: i + 1]) for i in at]
    np.testing.assert_allclose(out, expected, equal_nan=True)
    assert np.isnan(out[:2]).all()  # 252 returns need index 252


def test_sharpe_ratio_hand_value() -> None:
    r = np.array([0.02, 0.01, 0.03])  # mean 0.02, sample std 0.01
    assert sharpe_ratio(r, 12) == pytest.approx(0.02 * 12 / (0.01 * np.sqrt(12)))
    assert sharpe_ratio(r, 12, 0.005) == pytest.approx(0.015 * 12 / (0.01 * np.sqrt(12)))


def test_sharpe_ratio_default_periods_is_trading_year() -> None:
    r = np.array([0.001, -0.002, 0.003, 0.0])
    assert sharpe_ratio(r) == pytest.approx(r.mean() * 252 / (r.std(ddof=1) * np.sqrt(252)))


def test_sharpe_ratio_nan_when_short_or_constant() -> None:
    assert np.isnan(sharpe_ratio(np.array([0.01]), 12))
    assert np.isnan(sharpe_ratio(np.array([]), 12))
    assert np.isnan(sharpe_ratio(np.full(12, 0.01), 12))  # constant: std is float noise


def test_sharpe_ratio_rejects_bad_arguments() -> None:
    with pytest.raises(ValueError, match="periods_per_year"):
        sharpe_ratio(np.array([0.01, 0.02]), 0)
    with pytest.raises(ValueError, match="risk_free"):
        sharpe_ratio(np.array([0.01, 0.02]), 12, float("nan"))
