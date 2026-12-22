"""Tests for the cross-section kernels (2-D, NaN = absent)."""

import time

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.kernels.cross_section import (
    banded_members,
    bucket_means,
    bucket_of,
    bucket_turnover,
    forward_returns,
    member_mean,
    member_turnover,
    peer_percentile,
    percentile_among,
    present_mean,
    quartile_of,
    rank_ic,
    rank_mean,
    top_share,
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


def test_forward_returns_skip_shifts_window():
    levels = np.array([[100.0], [110.0], [121.0], [133.1], [146.41]])
    out = forward_returns(levels, 1, skip=2)
    np.testing.assert_allclose(out[0, 0], levels[3, 0] / levels[2, 0] - 1)
    np.testing.assert_allclose(out[1, 0], levels[4, 0] / levels[3, 0] - 1)


def test_forward_returns_skip_zero_unchanged():
    levels = np.array([[100.0, 50.0], [110.0, NAN], [121.0, 60.0], [133.1, 66.0]])
    np.testing.assert_array_equal(forward_returns(levels, 2, skip=0), forward_returns(levels, 2), strict=False)


def test_forward_returns_skip_tail_nan():
    levels = np.arange(1.0, 9.0).reshape(8, 1)
    out = forward_returns(levels, 2, skip=3)
    assert np.isnan(out[-5:]).all() and not np.isnan(out[:-5]).any()


def test_forward_returns_negative_skip_raises():
    with pytest.raises(ValueError, match="skip"):
        forward_returns(np.ones((4, 2)), 1, skip=-1)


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


# --- holding band: banded_members, member_mean, member_turnover ---


def column(*values: float) -> np.ndarray:
    """A `(T, 1)` percentile panel for one name."""
    return np.array(values, dtype=float).reshape(-1, 1)


def test_banded_members_enters_at_top_bucket():
    pct = column(0.74, 0.75, 1.0)  # q=4: entry at 0.75
    out = banded_members(pct, 4, 0.5, 1)
    assert out[:, 0].tolist() == [False, True, True]


def test_banded_members_holds_above_exit():
    pct = column(0.8, 0.6, 0.5)  # enters, then stays while pct >= 0.5
    assert banded_members(pct, 4, 0.5, 1)[:, 0].tolist() == [True, True, True]


def test_banded_members_drops_below_exit():
    pct = column(0.8, 0.49, 0.6)  # dropped at t=1; 0.6 is below entry so it does not re-enter
    assert banded_members(pct, 4, 0.5, 1)[:, 0].tolist() == [True, False, False]


def test_banded_members_chains_are_independent():
    # step 3: row 3 looks at row 0 only. Rows 1 and 2 hold a top value that rows 4 and 5 must not see.
    pct = column(0.8, 0.9, 0.9, 0.6, 0.6, 0.6, 0.6, 0.6)
    out = banded_members(pct, 4, 0.5, 3)[:, 0]
    # chain 0: rows 0, 3, 6 -> member, held, held. chain 1: rows 1, 4, 7 -> member, held, held.
    assert out.tolist() == [True, True, True, True, True, True, True, True]
    pct2 = column(0.1, 0.9, 0.1, 0.6, 0.6, 0.6, 0.6, 0.6)
    out2 = banded_members(pct2, 4, 0.5, 3)[:, 0]
    # chain 0 never enters (0.1, 0.6, 0.6): 0.6 is below entry. chain 1 enters at row 1 and holds.
    assert out2.tolist() == [False, True, False, False, True, False, False, True]


def test_banded_members_absent_is_not_member():
    pct = column(0.9, NAN, 0.9)
    out = banded_members(pct, 4, 0.5, 1)[:, 0]
    assert out.tolist() == [True, False, True]  # the gap breaks the hold chain too


def test_banded_members_shape_and_dtype():
    out = banded_members(random_panel(0, (12, 30)), 4, 0.5, 2)
    assert out.shape == (12, 30) and out.dtype == bool


@pytest.mark.parametrize("exit_pct", [0.0, -0.1, 0.75, 0.9, NAN])
def test_banded_members_rejects_bad_exit(exit_pct):
    with pytest.raises(ValueError, match="exit_pct"):
        banded_members(column(0.5), 4, exit_pct, 1)


@pytest.mark.parametrize("step", [0, -1, 1.5])
def test_banded_members_rejects_bad_step(step):
    with pytest.raises(ValueError, match="step"):
        banded_members(column(0.5), 4, 0.5, step)


def test_banded_members_rejects_bad_quantiles():
    with pytest.raises(ValueError, match="quantiles"):
        banded_members(column(0.5), 1, 0.5, 1)


def test_member_mean_hand_values():
    members = np.array([[True, True, False, False]])
    fwd = np.array([[0.10, 0.30, -0.5, NAN]])
    np.testing.assert_allclose(member_mean(members, fwd, min_n=3), [0.2])


def test_member_mean_min_n():
    members = np.array([[True, False, False], [True, False, False], [False, False, False]])
    fwd = np.array([[0.1, 0.2, 0.3], [0.1, 0.2, NAN], [0.1, 0.2, 0.3]])
    out = member_mean(members, fwd, min_n=3)
    np.testing.assert_allclose(out, [0.1, NAN, NAN], equal_nan=True)  # row 1: 2 names; row 2: no members


def test_member_mean_ignores_members_without_a_return():
    members = np.array([[True, True, False]])
    fwd = np.array([[NAN, 0.2, 0.0]])
    np.testing.assert_allclose(member_mean(members, fwd, min_n=2), [0.2])


def test_member_turnover_buys_and_sells():
    members = np.array(
        [
            [True, True, False, False],  # t=0: no lag-1 history
            [True, False, True, False],  # sold b (1 of 2 held), bought c (1 of 2 now)
            [False, False, False, False],  # empty: sold all, buys undefined
            [True, False, False, False],  # nothing held before: sells undefined, all bought
        ]
    )
    buys, sells = member_turnover(members, 1)
    np.testing.assert_allclose(buys, [NAN, 0.5, NAN, 1.0], equal_nan=True)
    np.testing.assert_allclose(sells, [NAN, 0.5, 1.0, NAN], equal_nan=True)


def test_member_turnover_uses_the_lag():
    members = np.array([[True], [False], [True], [True]])
    buys, sells = member_turnover(members, 2)
    np.testing.assert_allclose(buys, [NAN, NAN, 0.0, 1.0], equal_nan=True)
    np.testing.assert_allclose(sells, [NAN, NAN, 0.0, NAN], equal_nan=True)


def test_member_turnover_lag_longer_than_data():
    buys, sells = member_turnover(np.ones((2, 3), dtype=bool), 5)
    assert np.isnan(buys).all() and np.isnan(sells).all()


def test_member_turnover_rejects_bad_lag():
    with pytest.raises(ValueError, match="lag"):
        member_turnover(np.ones((2, 3), dtype=bool), 0)


def test_band_exit_at_entry_equals_top_bucket():
    pct = peer_percentile(random_panel(3, (40, 60), 0.1))
    exit_pct = np.nextafter(0.75, 0.0)  # just under entry: the hold rule adds nothing new
    for step in (1, 3):
        members = banded_members(pct, 4, exit_pct, step)
        top = bucket_of(pct, 4) == 3
        np.testing.assert_array_equal(members, top)
        buys, sells = member_turnover(members, step)
        np.testing.assert_allclose(buys, bucket_turnover(pct, 4, 3, step), equal_nan=True)
        assert sells.shape == buys.shape


@pytest.mark.parametrize("seed", range(5))
def test_percentile_among_matches_peer_percentile(seed):
    rng = np.random.default_rng(seed)
    peers = rng.integers(0, 6, size=int(rng.integers(1, 12))).astype(float)  # integers: plenty of ties
    value = float(rng.integers(0, 6))
    expected = peer_percentile(np.array([[*peers, value]]))[0, -1]
    assert percentile_among(value, peers) == pytest.approx(expected)


def test_percentile_among_edges():
    assert percentile_among(3.0, np.array([])) == 0.5
    assert percentile_among(2.0, np.array([2.0, 2.0, 2.0])) == pytest.approx(0.5)  # all tied
    assert percentile_among(1.0, np.array([0.0, 2.0])) == 0.5
    assert percentile_among(9.0, np.array([0.0, 2.0])) == 1.0
    for bad_value, bad_peers in [(NAN, [1.0]), (np.inf, [1.0]), (1.0, [NAN, 2.0]), (1.0, [-np.inf])]:
        with pytest.raises(ValueError):
            percentile_among(bad_value, np.array(bad_peers))
    with pytest.raises(ValueError):
        percentile_among(1.0, np.ones((2, 2)))


@pytest.mark.parametrize(
    ("pct", "quartile"),
    [(0.0, 1), (0.2499, 1), (0.25, 2), (0.4999, 2), (0.5, 3), (0.75, 4), (1.0, 4)],
)
def test_quartile_of_boundaries(pct, quartile):
    assert quartile_of(pct) == quartile
    assert quartile == int(bucket_of(np.array([[pct]]), 4)[0, 0]) + 1


def test_top_share_keeps_values_in_top_half_of_filter():
    values = np.array([[10.0, 20.0, 30.0, 40.0]])
    flt = np.array([[1.0, 2.0, 3.0, 4.0]])  # percentiles 0, 1/3, 2/3, 1
    out = top_share(values, flt, None, 1)
    np.testing.assert_allclose(out, [[NAN, NAN, 30.0, 40.0]], equal_nan=True)


def test_top_share_threshold_is_inclusive_and_ties_average():
    # Three names: percentiles 0, 0.5, 1; the middle one sits exactly on min_pct and stays.
    out = top_share(np.array([[1.0, 2.0, 3.0]]), np.array([[1.0, 2.0, 3.0]]), None, 1)
    np.testing.assert_allclose(out, [[NAN, 2.0, 3.0]], equal_nan=True)
    # Tied filter values share the average percentile 0.5 -> all kept.
    tied = top_share(np.array([[1.0, 2.0, 3.0]]), np.array([[5.0, 5.0, 5.0]]), None, 1)
    np.testing.assert_allclose(tied, [[1.0, 2.0, 3.0]])
    # min_pct is configurable.
    high = top_share(np.array([[1.0, 2.0, 3.0]]), np.array([[1.0, 2.0, 3.0]]), None, 1, min_pct=1.0)
    np.testing.assert_allclose(high, [[NAN, NAN, 3.0]], equal_nan=True)


def test_top_share_sector_median_differs_from_market_median():
    # Sector 0 has low filter levels, sector 1 high ones.
    values = np.arange(1.0, 9.0)[None, :]
    flt = np.array([[1.0, 2.0, 3.0, 4.0, 11.0, 12.0, 13.0, 14.0]])
    groups = np.array([0, 0, 0, 0, 1, 1, 1, 1])
    market = top_share(values, flt, None, 1)
    sector = top_share(values, flt, groups, 1)
    np.testing.assert_allclose(market, [[NAN, NAN, NAN, NAN, 5.0, 6.0, 7.0, 8.0]], equal_nan=True)
    np.testing.assert_allclose(sector, [[NAN, NAN, 3.0, 4.0, NAN, NAN, 7.0, 8.0]], equal_nan=True)


def test_top_share_ranks_only_names_holding_both_and_handles_nan():
    values = np.array([[1.0, NAN, 3.0, 4.0, 5.0]])
    flt = np.array([[9.0, 8.0, 1.0, 2.0, NAN]])  # name 1 has no value, name 4 no filter
    out = top_share(values, flt, None, 1)
    # Holding both: names 0, 2, 3 with filter 9, 1, 2 -> percentiles 1, 0, 0.5.
    np.testing.assert_allclose(out, [[1.0, NAN, NAN, 4.0, NAN]], equal_nan=True)


def test_top_share_small_groups_are_absent():
    values = np.arange(1.0, 6.0)[None, :]
    groups = np.array([0, 0, 1, 1, 1])
    out = top_share(values, values, groups, min_group=3)
    np.testing.assert_allclose(out, [[NAN, NAN, NAN, 4.0, 5.0]], equal_nan=True)


def test_rank_mean_is_mean_of_peer_percentiles_over_names_holding_both():
    a = np.array([[1.0, 2.0, 3.0, NAN, 5.0]])
    b = np.array([[3.0, 2.0, 1.0, 9.0, NAN]])
    out = rank_mean(a, b, None, 1)
    # Holding both: names 0, 1, 2. a pct 0, .5, 1; b pct 1, .5, 0 -> mean .5 each.
    np.testing.assert_allclose(out, [[0.5, 0.5, 0.5, NAN, NAN]], equal_nan=True)


def test_rank_mean_within_groups_and_min_group():
    a = np.array([[1.0, 2.0, 3.0, 4.0, 5.0]])
    b = np.array([[1.0, 2.0, 4.0, 3.0, 5.0]])
    groups = np.array([0, 0, 1, 1, 1])
    out = rank_mean(a, b, groups, min_group=3)
    # Group 0 has two names (< 3): absent. Group 1: a pct 0, .5, 1; b pct .5, 0, 1.
    np.testing.assert_allclose(out, [[NAN, NAN, 0.25, 0.25, 1.0]], equal_nan=True)
