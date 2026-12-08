"""Tests for the inference kernels (1-D finite)."""

import numpy as np
import pytest
import statsmodels.api as sm
from alpha_nodes.kernels.inference import naive_t, newey_west_t, nw_lag


def ar1(n: int = 500, phi: float = 0.5, seed: int = 11) -> np.ndarray:
    rng = np.random.default_rng(seed)
    e = rng.normal(size=n)
    x = np.empty(n)
    x[0] = e[0]
    for i in range(1, n):
        x[i] = phi * x[i - 1] + e[i]
    return x + 0.1


@pytest.mark.parametrize(
    ("n", "h", "expected"), [(168, 1, 4), (168, 3, 4), (168, 12, 11), (6, 12, 3), (1, 1, 1)]
)
def test_nw_lag_rule(n, h, expected):
    assert nw_lag(n, h) == expected


def test_naive_t_hand_value():
    x = np.array([1.0, 2.0, 3.0, 4.0])
    assert naive_t(x) == pytest.approx(2.5 / (np.std(x, ddof=1) / 2))


def test_newey_west_matches_statsmodels():
    x = ar1()
    expected = sm.OLS(x, np.ones(len(x))).fit(cov_type="HAC", cov_kwds={"maxlags": 5}).tvalues[0]
    assert newey_west_t(x, 5, small_sample=False) == pytest.approx(expected, abs=1e-10)


def test_newey_west_small_sample_factor():
    x = ar1(60)
    n = len(x)
    assert newey_west_t(x, 3) == pytest.approx(
        newey_west_t(x, 3, small_sample=False) * np.sqrt((n - 1) / n), abs=1e-12
    )


def test_newey_west_lag0_equals_naive_up_to_ddof():
    x = ar1(80)
    assert newey_west_t(x, 0) == pytest.approx(naive_t(x), abs=1e-12)
    n = len(x)
    assert newey_west_t(x, 0, small_sample=False) == pytest.approx(
        naive_t(x) * np.sqrt(n / (n - 1)), abs=1e-12
    )


def test_constant_series_nan():
    x = np.full(10, 0.3)
    assert np.isnan(naive_t(x))
    assert np.isnan(newey_west_t(x, 2))
    assert np.isnan(naive_t(np.array([1.0])))
    assert np.isnan(newey_west_t(np.array([1.0]), 1))


def test_inference_rejects_nonfinite():
    for bad in (np.nan, np.inf):
        with pytest.raises(ValueError, match="finite"):
            naive_t(np.array([1.0, bad]))
        with pytest.raises(ValueError, match="finite"):
            newey_west_t(np.array([1.0, bad]), 1)


def test_nw_lag_rejects_bad_arguments():
    with pytest.raises(ValueError, match=r"^n must be"):
        nw_lag(-1)
    with pytest.raises(ValueError, match=r"^horizon must be"):
        nw_lag(100, 0)


def test_newey_west_rejects_bad_lags():
    x = ar1(30)
    for bad in (-1, 1.5):
        with pytest.raises(ValueError, match="lags"):
            newey_west_t(x, bad)  # type: ignore[arg-type]
