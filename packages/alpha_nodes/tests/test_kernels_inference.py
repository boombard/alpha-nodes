"""Tests for the inference kernels (1-D finite)."""

import numpy as np
import pytest
import statsmodels.api as sm
from alpha_nodes.kernels import inference
from alpha_nodes.kernels.inference import (
    FIXED_B_REPS,
    ewc_dof,
    ewc_p,
    ewc_t,
    llsw_nw_lag,
    naive_t,
    newey_west_t,
    nw_fixed_b_crit,
    nw_fixed_b_null,
    nw_fixed_b_p,
    nw_lag,
)
from scipy import stats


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


@pytest.mark.parametrize(("n", "nu"), [(144, 10), (288, 17), (4, 1), (3, 0), (1, 0)])
def test_ewc_dof_rule(n, nu):
    assert ewc_dof(n) == nu


def test_ewc_t_hand_value():
    x = np.array([0.3, -0.1, 0.5, 0.2, -0.4, 0.6])
    n, nu = x.size, 2
    e = x - x.mean()
    lam = []
    for j in range(1, nu + 1):
        total = 0.0
        for t in range(1, n + 1):
            total += np.cos(np.pi * j * (t - 0.5) / n) * e[t - 1]
        lam.append(np.sqrt(2 / n) * total)
    omega = sum(v * v for v in lam) / nu
    assert ewc_t(x, nu) == pytest.approx(x.mean() / np.sqrt(omega / n))


@pytest.mark.parametrize(
    ("x", "nu"),
    [(np.array([1.0]), 1), (np.ones(10), 2), (np.arange(10.0), 0), (np.arange(10.0), 10)],
)
def test_ewc_t_nan_cases(x, nu):
    assert np.isnan(ewc_t(x, nu))


def test_ewc_t_is_t_nu_under_iid_normal():
    rng = np.random.default_rng(5)
    nu = ewc_dof(60)
    ps = [ewc_p(ewc_t(rng.normal(size=60), nu), nu) for _ in range(5000)]
    assert 0.04 <= np.mean(np.array(ps) < 0.05) <= 0.06


def test_ewc_p_matches_scipy():
    assert ewc_p(-2.1, 7) == pytest.approx(2 * stats.t.sf(2.1, 7))
    assert np.isnan(ewc_p(float("nan"), 7))
    assert np.isnan(ewc_p(1.0, 0))


@pytest.mark.parametrize(
    ("n", "h", "lags"), [(144, 1, 15), (288, 1, 22), (144, 12, 15), (16, 12, 11), (1, 1, 1)]
)
def test_llsw_nw_lag_rule(n, h, lags):
    assert llsw_nw_lag(n, h) == lags


def test_fixed_b_rows_match_newey_west_t():
    rows = np.random.default_rng(3).normal(size=(20, 80))
    got = inference._nw_t_rows(rows, 7)
    want = [newey_west_t(r, 7, small_sample=False) for r in rows]
    np.testing.assert_allclose(got, want, rtol=0, atol=1e-12)


def test_nw_fixed_b_crit_matches_note():
    assert nw_fixed_b_crit(144, 15) == pytest.approx(2.26, abs=0.04)
    assert nw_fixed_b_crit(288, 22) == pytest.approx(2.19, abs=0.04)


def test_nw_fixed_b_crit_near_normal_with_no_lags():
    assert 1.93 <= nw_fixed_b_crit(500, 0) <= 2.01


def test_nw_fixed_b_p_bounds_and_monotone():
    ps = [nw_fixed_b_p(t, 144, 15) for t in (0.0, 1.0, 2.0, 3.0, 8.0)]
    assert all(0 < p <= 1 for p in ps)
    assert ps == sorted(ps, reverse=True)
    assert nw_fixed_b_p(-2.0, 144, 15) == nw_fixed_b_p(2.0, 144, 15)
    assert np.isnan(nw_fixed_b_p(float("nan"), 144, 15))


def test_nw_fixed_b_null_cached_and_read_only():
    a = nw_fixed_b_null(144, 15)
    assert nw_fixed_b_null(144, 15) is a
    assert a.size == FIXED_B_REPS
    with pytest.raises(ValueError):
        a[0] = 0.0
