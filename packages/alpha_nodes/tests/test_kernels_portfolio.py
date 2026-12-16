"""Tests for the portfolio kernels; scikit-learn's LedoitWolf is the oracle (tests only)."""

import numpy as np
import pytest
from alpha_nodes.kernels import (
    blend_coefficients,
    composite,
    ledoit_wolf,
    ledoit_wolf_single_index,
    pca_covariance,
    pool_ic,
    return_dispersion,
    ridge_coefficients,
    to_base_returns,
    trailing_mean,
    unit_score,
)
from sklearn.covariance import LedoitWolf


def _blend(ic, admitted=None, is_prior=None, **kw):
    ic = np.asarray(ic, dtype=float)
    defaults = {"weighting": "ic", "shrink_to_equal": 0.0, "max_prior_weight": 1.0}
    return blend_coefficients(
        ic,
        np.ones(ic.size, dtype=bool) if admitted is None else np.asarray(admitted, dtype=bool),
        np.zeros(ic.size, dtype=bool) if is_prior is None else np.asarray(is_prior, dtype=bool),
        **{**defaults, **kw},
    )


def test_unit_score_uniform_has_unit_variance() -> None:
    pct = (np.arange(10_000) + 0.5) / 10_000
    z = unit_score(pct)
    assert z.mean() == pytest.approx(0.0, abs=1e-12)
    assert z.var() == pytest.approx(1.0, abs=1e-3)


def test_unit_score_nan_is_zero_and_sign_flips() -> None:
    pct = np.array([0.0, 0.25, np.nan, 1.0])
    z = unit_score(pct)
    assert z[2] == 0.0
    assert z[3] == pytest.approx(np.sqrt(12) / 2)
    np.testing.assert_allclose(unit_score(pct, sign=-1), -z)


def test_blend_ic_proportional() -> None:
    np.testing.assert_allclose(_blend([0.02, 0.06]), [0.02, 0.06])
    np.testing.assert_allclose(_blend([0.02, 0.06], weighting="equal"), [1.0, 1.0])


def test_blend_shrink_to_equal_endpoints() -> None:
    ic = [0.02, 0.06, 0.1]
    np.testing.assert_allclose(_blend(ic, shrink_to_equal=0.0), ic)
    np.testing.assert_allclose(_blend(ic, shrink_to_equal=1.0), [0.06] * 3)
    np.testing.assert_allclose(_blend(ic, shrink_to_equal=0.5), [0.04, 0.06, 0.08])


def test_blend_prior_cap_binds_and_keeps_share() -> None:
    b = _blend([0.1, 0.1, 0.2], is_prior=[False, False, True], max_prior_weight=0.25)
    assert b[2] / b.sum() == pytest.approx(0.25)
    np.testing.assert_allclose(b[:2], [0.1, 0.1])
    loose = _blend([0.1, 0.1, 0.2], is_prior=[False, False, True], max_prior_weight=0.9)
    np.testing.assert_allclose(loose, [0.1, 0.1, 0.2])


def test_blend_excludes_nonpositive_ic_and_unadmitted() -> None:
    b = _blend([0.05, -0.02, 0.0, 0.07, np.nan], admitted=[1, 1, 1, 0, 1])
    np.testing.assert_allclose(b, [0.05, 0.0, 0.0, 0.0, 0.0])
    np.testing.assert_allclose(_blend([-0.1, 0.0], shrink_to_equal=0.5), [0.0, 0.0])


def test_blend_rejects_bad_arguments() -> None:
    with pytest.raises(ValueError, match="weighting"):
        _blend([0.1], weighting="bogus")
    with pytest.raises(ValueError, match="shrink_to_equal"):
        _blend([0.1], shrink_to_equal=1.5)
    with pytest.raises(ValueError, match="max_prior_weight"):
        _blend([0.1], max_prior_weight=-0.1)


def test_composite_all_missing_row_nan() -> None:
    z = np.array([[1.0, 2.0], [np.nan, np.nan], [np.nan, 1.0]])
    out = composite(z, np.array([0.5, 0.25]))
    assert out[0] == pytest.approx(1.0)
    assert np.isnan(out[1])
    assert out[2] == pytest.approx(0.25)


def test_return_dispersion_known_values() -> None:
    # Two windows of length 2 over 5 levels: [0..2] and [2..4]; 3 names.
    levels = np.array(
        [
            [1.0, 1.0, 1.0],
            [1.0, 1.0, 1.0],
            [1.1, 1.0, 0.9],
            [1.1, 1.0, 0.9],
            [1.1 * 1.2, 1.0, 0.9 * 0.8],
        ]
    )
    d1 = np.std([0.1, 0.0, -0.1], ddof=1)
    d2 = np.std([0.2, 0.0, -0.2], ddof=1)
    assert return_dispersion(levels, 2, 2) == pytest.approx((d1 + d2) / 2)
    assert return_dispersion(levels, 2, 1) == pytest.approx(d2)


def test_return_dispersion_skips_partial_windows() -> None:
    levels = np.array(
        [
            [np.nan, 1.0, 1.0, 1.0],
            [1.0, 1.0, 1.0, 1.0],
            [1.5, 1.1, 1.0, 0.9],
        ]
    )
    # Window 2 -> 0 starts with no bar for name 0, so only names 1-3 enter.
    assert return_dispersion(levels, 2, 1) == pytest.approx(np.std([0.1, 0.0, -0.1], ddof=1))
    # Two 1-row windows: the latest has all four names, the earlier one excludes name 0.
    latest = np.std([0.5, 0.1, 0.0, -0.1], ddof=1)
    assert return_dispersion(levels, 1, 2) == pytest.approx((latest + 0.0) / 2)
    # More windows than history: absent windows are skipped rather than counted as zero.
    assert return_dispersion(levels, 1, 5) == pytest.approx((latest + 0.0) / 2)


def test_return_dispersion_all_absent_is_nan() -> None:
    assert np.isnan(return_dispersion(np.full((4, 3), np.nan), 1, 2))


@pytest.mark.parametrize("shape", [(50, 5), (200, 30), (10, 40), (3, 8), (2, 3), (30, 1)])
def test_ledoit_wolf_matches_sklearn(shape: tuple[int, int]) -> None:
    rng = np.random.default_rng(sum(shape))
    returns = rng.standard_normal(shape) * rng.uniform(0.5, 2.0, shape[1]) + 0.1
    cov, shrinkage = ledoit_wolf(returns)
    oracle = LedoitWolf().fit(returns)
    np.testing.assert_allclose(cov, oracle.covariance_, rtol=0, atol=1e-12)
    assert shrinkage == pytest.approx(oracle.shrinkage_, abs=1e-12)


def test_ledoit_wolf_rejects_nan() -> None:
    bad = np.ones((5, 3))
    bad[2, 1] = np.nan
    with pytest.raises(ValueError, match="NaN"):
        ledoit_wolf(bad)
    with pytest.raises(ValueError, match="T >= 2"):
        ledoit_wolf(np.ones((1, 3)))


def test_to_base_returns_compounds() -> None:
    out = to_base_returns(np.array([0.10, -0.05, 0.0]), np.array([0.02, 0.0, -0.10]))
    np.testing.assert_allclose(out, [1.1 * 1.02 - 1, -0.05, -0.10])


def test_scale_invariance_hint() -> None:
    """mu = D * s: scaling every window return by c scales D, hence mu, by c."""
    rng = np.random.default_rng(0)
    levels = 1 + rng.normal(0, 0.1, (2, 20))
    levels[0] = 1.0
    s = unit_score(rng.uniform(size=20))
    c = 3.0
    scaled_levels = 1 + c * (levels - 1)
    mu = return_dispersion(levels, 1, 1) * s
    mu_c = return_dispersion(scaled_levels, 1, 1) * s
    np.testing.assert_allclose(mu_c, c * mu)


def test_pool_ic_zero_pool_is_identity():
    ic = np.array([0.007, 0.025, 0.03])
    assert pool_ic(ic, np.array([True, True, True]), 0.0) == pytest.approx(ic)


def test_pool_ic_full_pool_gives_the_admitted_mean():
    out = pool_ic(np.array([0.007, 0.025, 0.04]), np.array([True, True, True]), 1.0)
    assert out == pytest.approx([0.024] * 3)


def test_pool_ic_half_pool_shrinks_halfway_to_the_mean():
    out = pool_ic(np.array([0.01, 0.03]), np.array([True, True]), 0.5)
    assert out == pytest.approx([0.015, 0.025])


def test_pool_ic_leaves_non_admitted_untouched():
    ic = np.array([0.01, 0.03, -0.02, np.nan])
    out = pool_ic(ic, np.array([True, True, False, False]), 1.0)
    assert out[:2] == pytest.approx([0.02, 0.02])
    assert out[2] == -0.02 and np.isnan(out[3])


def test_pool_ic_ignores_non_positive_admitted_ic_and_no_admitted_returns_input():
    ic = np.array([0.01, -0.01])
    assert pool_ic(ic, np.array([True, True]), 1.0) == pytest.approx([0.01, -0.01])
    assert pool_ic(ic, np.array([False, False]), 1.0) == pytest.approx(ic)


@pytest.mark.parametrize("pool", [-0.1, 1.1])
def test_pool_ic_rejects_pool_outside_unit_interval(pool):
    with pytest.raises(ValueError, match="pool"):
        pool_ic(np.array([0.01]), np.array([True]), pool)


def test_trailing_mean_ignores_values_at_or_after_end() -> None:
    x = np.array([1.0, 3.0, 5.0, 1e9, -1e9])
    mean, se, n = trailing_mean(x, 3, None, 2)
    assert (mean, n) == (3.0, 3)
    assert se == pytest.approx(np.std([1.0, 3.0, 5.0], ddof=1) / np.sqrt(3))


def test_trailing_mean_rolling_window() -> None:
    x = np.array([100.0, np.nan, 1.0, 2.0, 3.0, 4.0])
    mean, _, n = trailing_mean(x, 6, 3, 2)  # the last 3 finite values: 2, 3, 4
    assert (mean, n) == (3.0, 3)


def test_trailing_mean_below_min_n_is_nan() -> None:
    mean, se, n = trailing_mean(np.array([1.0, np.nan, 2.0]), 3, None, 3)
    assert np.isnan(mean) and np.isnan(se) and n == 2


def _one_factor(t: int, n: int, seed: int = 0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Simulated one-factor returns `(T, N)`, the equal-weighted market series and the true covariance."""
    rng = np.random.default_rng(seed)
    beta = rng.uniform(0.5, 1.5, n)
    spec_sd = rng.uniform(0.01, 0.03, n)
    factor_sd = 0.02
    truth = factor_sd**2 * np.outer(beta, beta) + np.diag(spec_sd**2)
    returns = rng.standard_normal((t, 1)) * factor_sd * beta + rng.standard_normal((t, n)) * spec_sd
    return returns, returns.mean(axis=1), truth


def test_single_index_target_recovers_one_factor_structure() -> None:
    errs_shrunk, errs_sample = [], []
    for seed in range(5):
        returns, market, truth = _one_factor(t=60, n=40, seed=seed)
        cov, _ = ledoit_wolf_single_index(returns, market)
        xc = returns - returns.mean(axis=0)
        sample = xc.T @ xc / len(xc)
        errs_shrunk.append(np.linalg.norm(cov - truth, "fro"))
        errs_sample.append(np.linalg.norm(sample - truth, "fro"))
    assert np.mean(errs_shrunk) < np.mean(errs_sample)


@pytest.mark.parametrize("shape", [(60, 40), (200, 5), (30, 60)])
def test_single_index_shrinkage_in_unit_interval(shape: tuple[int, int]) -> None:
    returns, market, _ = _one_factor(*shape)
    cov, shrinkage = ledoit_wolf_single_index(returns, market)
    assert 0.0 <= shrinkage <= 1.0
    assert cov.shape == (shape[1], shape[1])
    np.testing.assert_allclose(cov, cov.T, atol=1e-15)


def test_single_index_rejects_bad_input() -> None:
    returns, market, _ = _one_factor(20, 4)
    with pytest.raises(ValueError, match="market"):
        ledoit_wolf_single_index(returns, market[:-1])
    with pytest.raises(ValueError, match="NaN"):
        ledoit_wolf_single_index(np.where(returns > 1e9, 0, np.nan), market)
    with pytest.raises(ValueError, match="T >= 2"):
        ledoit_wolf_single_index(returns[:1], market[:1])


@pytest.mark.parametrize("k", [1, 3, 8])
def test_pca_covariance_positive_definite(k: int) -> None:
    returns, _, _ = _one_factor(t=30, n=50)  # N > T: the sample is singular
    cov = pca_covariance(returns, k)
    np.testing.assert_allclose(cov, cov.T, atol=1e-15)
    assert np.linalg.eigvalsh(cov).min() > 0


def test_pca_covariance_k_equal_n_is_sample() -> None:
    returns, _, _ = _one_factor(t=100, n=6)
    xc = returns - returns.mean(axis=0)
    sample = xc.T @ xc / len(xc)
    cov = pca_covariance(returns, 6)
    np.testing.assert_allclose(cov, sample, atol=1e-12)


def test_pca_covariance_keeps_sample_variances_on_the_diagonal() -> None:
    returns, _, _ = _one_factor(t=80, n=12)
    sample_var = returns.var(axis=0)
    np.testing.assert_allclose(np.diag(pca_covariance(returns, 2)), sample_var, rtol=1e-9)


def test_pca_covariance_rejects_bad_k() -> None:
    returns, _, _ = _one_factor(t=30, n=5)
    for k in (0, 6):
        with pytest.raises(ValueError, match="k"):
            pca_covariance(returns, k)


# --- ridge_coefficients (TASK-265) ---

RIDGE_CORR = np.array([[1.0, 0.5, 0.0], [0.5, 1.0, 0.0], [0.0, 0.0, 1.0]])
RIDGE_IC = np.array([0.04, 0.02, 0.03])
ALL = np.array([True, True, True])


def test_ridge_large_lambda_tends_to_ic_proportional() -> None:
    b = ridge_coefficients(RIDGE_IC, RIDGE_CORR, 1e9, ALL)
    assert b / b.sum() == pytest.approx(RIDGE_IC / RIDGE_IC.sum(), rel=1e-6)


def test_ridge_zero_lambda_is_regression_blend() -> None:
    """With lambda 0 the coefficients solve `R b = IC` (the Fama-MacBeth slope on unit scores)."""
    ic = np.array([0.04, 0.03, 0.03])
    b = ridge_coefficients(ic, RIDGE_CORR, 0.0, ALL)
    assert RIDGE_CORR @ b == pytest.approx(ic)
    assert b == pytest.approx([0.1 / 3, 0.04 / 3, 0.03])


def test_ridge_never_flips_sign() -> None:
    """A highly correlated weak signal would get a negative regression coefficient; it is set to 0."""
    corr = np.array([[1.0, 0.9], [0.9, 1.0]])
    ic = np.array([0.04, 0.01])
    assert (np.linalg.solve(corr, ic) < 0).any()
    b = ridge_coefficients(ic, corr, 0.0, np.array([True, True]))
    assert b[1] == 0.0 and b[0] > 0
    assert (b * ic >= 0).all()


def test_ridge_zero_outside_admitted_and_validates_lambda() -> None:
    b = ridge_coefficients(RIDGE_IC, RIDGE_CORR, 1.0, np.array([True, False, True]))
    assert b[1] == 0.0 and b[0] > 0 and b[2] > 0
    assert not ridge_coefficients(RIDGE_IC, RIDGE_CORR, 1.0, np.zeros(3, dtype=bool)).any()
    with pytest.raises(ValueError):
        ridge_coefficients(RIDGE_IC, RIDGE_CORR, -1.0, ALL)
