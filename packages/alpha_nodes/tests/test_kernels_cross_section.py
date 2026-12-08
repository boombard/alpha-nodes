"""Tests for the cross-section kernels (2-D, NaN = absent)."""

import time

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.kernels.cross_section import (
    bucket_means,
    bucket_of,
    bucket_turnover,
    forward_returns,
    peer_percentile,
    present_mean,
    rank_ic,
)
from scipy import stats

NAN = np.nan


def random_panel(seed: int, shape: tuple[int, int], nan_share: float = 0.2) -> np.ndarray:
    rng = np.random.default_rng(seed)
    x = rng.normal(size=shape)
    x[rng.random(shape) < nan_share] = NAN
    return x


def test_peer_percentile_hand_values():
    x = np.array([[3.0, 1.0, 3.0, NAN, 2.0], [NAN, NAN, 5.0, 1.0, 9.0]])
    out = peer_percentile(x)
    # Row 0: present 1, 2, 3, 3 -> ranks 1, 2, 3.5, 3.5 -> (r-1)/3.
    np.testing.assert_allclose(out[0], [2.5 / 3, 0.0, 2.5 / 3, NAN, 1 / 3], equal_nan=True)
    np.testing.assert_allclose(out[1], [NAN, NAN, 0.5, 0.0, 1.0], equal_nan=True)


def test_peer_percentile_groups_and_min_group():
    x = np.array([[1.0, 2.0, 3.0, 10.0, 20.0, 5.0]])
    groups = np.array([0, 0, 0, 1, 1, -1])
    out = peer_percentile(x, groups)
    np.testing.assert_allclose(out[0], [0, 0.5, 1, 0, 1, NAN], equal_nan=True)
    out = peer_percentile(x, groups, min_group=3)
    np.testing.assert_allclose(out[0], [0, 0.5, 1, NAN, NAN, NAN], equal_nan=True)


def test_peer_percentile_lone_member_half():
    out = peer_percentile(np.array([[NAN, 4.0, NAN]]))
    np.testing.assert_allclose(out, [[NAN, 0.5, NAN]], equal_nan=True)


def test_peer_percentile_rejects_inf():
    with pytest.raises(ValueError, match="inf"):
        peer_percentile(np.array([[1.0, np.inf]]))


def test_forward_returns_hand_values_and_tail_nan():
    levels = np.array([[100.0, 50.0], [110.0, NAN], [121.0, 60.0], [133.1, 66.0]])
    out = forward_returns(levels, 2)
    np.testing.assert_allclose(out[0], [0.21, 0.2])
    np.testing.assert_allclose(out[1], [133.1 / 110 - 1, NAN], equal_nan=True)
    assert np.isnan(out[2:]).all()


def test_rank_ic_matches_spearmanr():
    sig, fwd = random_panel(1, (40, 60)), random_panel(2, (40, 60))
    ic = rank_ic(sig, fwd)
    for t in range(40):
        both = ~np.isnan(sig[t]) & ~np.isnan(fwd[t])
        expected = stats.spearmanr(sig[t, both], fwd[t, both])[0]
        assert ic[t] == pytest.approx(expected, abs=1e-12)


def test_rank_ic_grouped_is_within_group_spearman():
    sig = np.array([[1.0, 2.0, 3.0, 100.0, 200.0, 300.0]])
    fwd = np.array([[3.0, 2.0, 1.0, 0.1, 0.2, 0.3]])
    groups = np.array([0, 0, 0, 1, 1, 1])
    # Group 0 is perfectly reversed, group 1 perfectly ranked; flip group 0 to rank-match.
    fwd[0, :3] = [0.1, 0.2, 0.3]
    assert rank_ic(sig, fwd, groups, min_n=2)[0] == pytest.approx(1.0)
    # Ungrouped percentiles over all six names do not make the signal rank-match the return.
    assert rank_ic(sig, fwd, min_n=2)[0] < 1.0


def test_rank_ic_below_min_n_is_nan():
    sig, fwd = random_panel(3, (3, 10), 0.0), random_panel(4, (3, 10), 0.0)
    assert np.isnan(rank_ic(sig, fwd, min_n=11)).all()
    assert not np.isnan(rank_ic(sig, fwd, min_n=10)).any()
    flat = np.ones((1, 30))
    assert np.isnan(rank_ic(flat, random_panel(5, (1, 30), 0.0))).all()


def test_bucket_of_edges():
    pct = np.array([[0.0, 0.25, 0.7499, 0.75, 1.0, NAN]])
    np.testing.assert_array_equal(bucket_of(pct, 4), [[0, 1, 2, 3, 3, NAN]])


def test_bucket_means_matches_qcut_loop():
    # Continuous values and 40 names per row (divisible by 4) give equal-size buckets, where
    # the pct-floor rule and qcut agree; ties at a boundary may differ between the two.
    rng = np.random.default_rng(7)
    sig, fwd = rng.normal(size=(15, 40)), rng.normal(size=(15, 40))
    out = bucket_means(peer_percentile(sig), fwd, 4, min_n=20)
    for t in range(15):
        buckets = pd.qcut(pd.Series(sig[t]).rank(method="first"), 4, labels=False)
        expected = np.asarray(pd.Series(fwd[t]).groupby(buckets).mean(), dtype=float)
        np.testing.assert_allclose(out[t], expected, atol=1e-12)


def test_present_mean():
    pct = np.array([[0.0, 0.5, 1.0, NAN], [0.0, 0.5, 1.0, 0.2]])
    fwd = np.array([[1.0, NAN, 3.0, 9.0], [1.0, 2.0, 3.0, 4.0]])
    np.testing.assert_allclose(present_mean(pct, fwd, min_n=2), [2.0, 2.5])
    assert np.isnan(present_mean(pct, fwd, min_n=3)[0])


def test_bucket_turnover_hand_values():
    pct = np.array([[0.0, 0.1, 0.9, 1.0], [0.0, 0.9, 0.1, 1.0], [0.9, 1.0, 0.0, NAN], [NAN] * 4])
    out = bucket_turnover(pct, 2, 1, 1)
    # Row 1: top = {1, 3}; at t-1 top = {2, 3} -> half new. Row 2: top = {0, 1}; was {1, 3}.
    np.testing.assert_allclose(out, [NAN, 0.5, 0.5, NAN], equal_nan=True)
    assert np.isnan(bucket_turnover(pct, 2, 1, 2)[:2]).all()


def test_cross_section_kernels_vectorised():
    rng = np.random.default_rng(0)
    sig, fwd = rng.normal(size=(400, 3000)), rng.normal(size=(400, 3000))
    sig[rng.random(sig.shape) < 0.1] = NAN
    groups = rng.integers(0, 11, size=3000)
    start = time.perf_counter()
    pct = peer_percentile(sig, groups)
    rank_ic(sig, fwd, groups)
    bucket_means(pct, fwd, 5)
    assert time.perf_counter() - start < 5


def test_bucket_turnover_rejects_bad_bucket():
    pct = np.array([[0.0, 0.5, 1.0], [0.0, 0.5, 1.0]])
    for bad in (4, -1):
        with pytest.raises(ValueError, match="bucket"):
            bucket_turnover(pct, 4, bad, 1)
