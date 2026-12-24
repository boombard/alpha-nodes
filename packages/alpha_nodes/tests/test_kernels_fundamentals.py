"""Hand-computed tests for the fundamentals numpy kernels (no TA-Lib oracle exists)."""

import math

import numpy as np
import pytest
from alpha_nodes.kernels.fundamentals import (
    cagr,
    capitalised_value,
    coefficient_of_variation,
    ev_yield,
    growth,
    guarded_ratio,
    guarded_sum_ratio,
    incremental_return,
    invested_capital,
    mean_std,
    mean_tail,
    median_tail,
    owner_earnings,
    ratio_stats,
    revenue_scale,
    safe_ratio,
    sum_ratio,
)


def test_safe_ratio_values_and_nonpositive_denominator():
    out = safe_ratio(np.array([1.0, 2.0, 3.0, 4.0]), np.array([2.0, 0.0, -1.0, 8.0]))
    assert out[0] == 0.5
    assert math.isnan(out[1])
    assert math.isnan(out[2])
    assert out[3] == 0.5


def test_safe_ratio_length_mismatch_raises():
    with pytest.raises(ValueError):
        safe_ratio(np.array([1.0, 2.0]), np.array([1.0]))


def test_growth_hand_value():
    assert growth(100.0, 110.0) == pytest.approx(0.1)


def test_growth_from_negative_base():
    assert growth(-50.0, 25.0) == pytest.approx(1.5)


def test_growth_zero_base_is_nan():
    assert math.isnan(growth(0.0, 5.0))


def test_cagr_hand_value():
    assert cagr(100.0, 121.0, 2.0) == pytest.approx(0.10)


@pytest.mark.parametrize(
    "first,last,years",
    [(0.0, 1.0, 1.0), (-1.0, 1.0, 1.0), (1.0, 0.0, 1.0), (1.0, -2.0, 1.0), (1.0, 2.0, 0.0)],
)
def test_cagr_nan_for_nonpositive_ends(first, last, years):
    assert math.isnan(cagr(first, last, years))


def test_mean_std_ddof_1():
    mean, std = mean_std(np.array([1.0, 2.0, 3.0, 4.0]))
    assert mean == 2.5
    assert std == pytest.approx(math.sqrt(5.0 / 3.0))


def test_mean_std_short_gives_nan_std():
    mean, std = mean_std(np.array([1.0, 3.0]))
    assert mean == 2.0
    assert math.isnan(std)


def test_mean_std_empty():
    mean, std = mean_std(np.array([]))
    assert math.isnan(mean) and math.isnan(std)


def test_cv_hand_value():
    assert coefficient_of_variation(np.array([2.0, 4.0, 6.0])) == pytest.approx(0.5)


def test_cv_nan_when_mean_not_positive():
    assert math.isnan(coefficient_of_variation(np.array([-1.0, -2.0, -3.0])))
    assert math.isnan(coefficient_of_variation(np.array([1.0, 2.0])))


def test_owner_earnings_capex_below_da_adds_nothing():
    out = owner_earnings(np.array([10.0]), np.array([5.0]), np.array([3.0]))
    assert out[0] == 10.0  # was 12 when the D&A - capex gap was added back


def test_owner_earnings_capex_above_da_is_deducted():
    out = owner_earnings(np.array([10.0, 10.0]), np.array([5.0, 5.0]), np.array([8.0, 5.0]))
    assert list(out) == [7.0, 10.0]  # 10 + 5 - 8; capex == D&A


def test_median_tail_takes_the_last_n():
    assert median_tail(np.array([100.0, 1.0, 5.0, 3.0]), 3) == 3.0
    assert median_tail(np.array([1.0, 2.0, 10.0, 4.0]), 3) == 4.0


def test_median_tail_nan_when_too_short_and_rejects_bad_n():
    assert math.isnan(median_tail(np.array([1.0, 2.0]), 3))
    with pytest.raises(ValueError):
        median_tail(np.array([1.0]), 0)


def test_sum_ratio_hand_value():
    assert sum_ratio(np.array([1.0, 2.0]), np.array([2.0, 4.0])) == 0.5


def test_sum_ratio_nan_when_denominator_sum_not_positive():
    assert math.isnan(sum_ratio(np.array([1.0]), np.array([0.0])))
    assert math.isnan(sum_ratio(np.array([]), np.array([])))


def test_capitalised_value_hand_value():
    assert capitalised_value(10.0, 0.05) == pytest.approx(200.0)


def test_capitalised_value_negative_earnings_nan():
    assert math.isnan(capitalised_value(-1.0, 0.05))


def test_capitalised_value_rejects_nonpositive_rate():
    with pytest.raises(ValueError):
        capitalised_value(1.0, 0.0)


@pytest.mark.parametrize("bad", [np.nan, np.inf])
@pytest.mark.parametrize(
    "call",
    [
        lambda a: safe_ratio(a, np.ones_like(a)),
        lambda a: safe_ratio(np.ones_like(a), a),
        lambda a: mean_std(a),
        lambda a: coefficient_of_variation(a),
        lambda a: owner_earnings(a, np.ones_like(a), np.ones_like(a)),
        lambda a: owner_earnings(np.ones_like(a), a, np.ones_like(a)),
        lambda a: owner_earnings(np.ones_like(a), np.ones_like(a), a),
        lambda a: median_tail(a, 2),
        lambda a: sum_ratio(a, np.ones_like(a)),
        lambda a: sum_ratio(np.ones_like(a), a),
    ],
)
def test_non_finite_input_raises(call, bad):
    with pytest.raises(ValueError):
        call(np.array([1.0, bad, 3.0]))


def test_invested_capital():
    out = invested_capital(np.array([50.0, 0.0]), np.array([100.0, 20.0]), np.array([10.0, 30.0]))
    assert out.tolist() == [140.0, -10.0]  # debt + equity - cash, negatives kept for the caller


def test_invested_capital_length_mismatch_raises():
    with pytest.raises(ValueError):
        invested_capital(np.array([1.0, 2.0]), np.array([1.0]), np.array([1.0, 2.0]))


def test_incremental_return_hand_value():
    assert incremental_return(10.0, 20.0, 100.0, 150.0) == pytest.approx(0.2)
    assert incremental_return(20.0, 10.0, 100.0, 150.0) == pytest.approx(-0.2)


@pytest.mark.parametrize("cap_end", [100.0, 90.0])
def test_incremental_return_nan_when_capital_shrinks(cap_end):
    assert math.isnan(incremental_return(10.0, 20.0, 100.0, cap_end))


def test_incremental_return_nan_when_capital_grew_below_minimum_share():
    assert math.isnan(incremental_return(10.0, 20.0, 100.0, 109.0))  # 9% of starting capital
    assert incremental_return(10.0, 20.0, 100.0, 110.0) == pytest.approx(1.0)  # exactly 10%


@pytest.mark.parametrize("capital_start", [0.0, -5.0])
def test_incremental_return_nan_when_starting_capital_not_positive(capital_start):
    assert math.isnan(incremental_return(10.0, 20.0, capital_start, capital_start + 50.0))


@pytest.mark.parametrize("bad", [np.nan, np.inf])
def test_kernels_reject_non_finite(bad):
    ones = np.ones(2)
    for args in ((np.array([1.0, bad]), ones, ones), (ones, np.array([1.0, bad]), ones), (ones, ones, np.array([1.0, bad]))):
        with pytest.raises(ValueError):
            invested_capital(*args)
    for i in range(4):
        vals = [1.0, 2.0, 3.0, 4.0]
        vals[i] = bad
        with pytest.raises(ValueError):
            incremental_return(*vals)


def test_guarded_ratio_none_for_nonpositive_and_near_zero_denominators():
    num = np.array([10.0, 10.0, 10.0, 10.0, 10.0])
    den = np.array([50.0, 0.0, -5.0, 0.5, 1.0])  # scale 100, share 1%: 1.0 is the smallest allowed
    scale = np.full(5, 100.0)
    out = guarded_ratio(num, den, scale)
    assert out[0] == pytest.approx(0.2)
    assert np.isnan(out[1:4]).all()
    assert out[4] == pytest.approx(10.0)


def test_guarded_ratio_zero_scale_only_needs_positive_denominator():
    out = guarded_ratio(np.array([1.0, 1.0]), np.array([0.001, -1.0]), np.zeros(2))
    assert out[0] == pytest.approx(1000.0)
    assert math.isnan(out[1])


def test_guarded_sum_ratio_near_zero_total_is_nan():
    num, scale = np.array([80.0, 80.0]), np.array([1000.0, 1000.0])
    assert math.isnan(guarded_sum_ratio(num, np.array([1.0, 1.0]), scale))  # 2 < 1% of 2000
    assert guarded_sum_ratio(num, np.array([40.0, 40.0]), scale) == pytest.approx(2.0)
    assert math.isnan(guarded_sum_ratio(num, np.array([40.0, -40.0]), scale))


def test_ev_yield_hand_values_and_nonpositive_ev():
    # EV = mcap + debt - cash: 100 + 30 - 10 = 120; 50 + 0 - 60 = -10 (cash-rich: absent); 10 + 5 - 15 = 0 (absent)
    out = ev_yield(
        np.array([12.0, 5.0, 3.0]), np.array([100.0, 50.0, 10.0]), np.array([30.0, 0.0, 5.0]), np.array([10.0, 60.0, 15.0])
    )
    assert out[0] == pytest.approx(0.1)
    assert math.isnan(out[1])
    assert math.isnan(out[2])


def test_ev_yield_keeps_negative_numerator():
    out = ev_yield(np.array([-12.0]), np.array([100.0]), np.array([30.0]), np.array([10.0]))
    assert out[0] == pytest.approx(-0.1)


def test_ev_yield_rejects_nonfinite_and_length_mismatch():
    with pytest.raises(ValueError):
        ev_yield(np.array([1.0]), np.array([np.nan]), np.array([0.0]), np.array([0.0]))
    with pytest.raises(ValueError):
        ev_yield(np.array([1.0, 2.0]), np.array([1.0]), np.array([0.0]), np.array([0.0]))


def test_mean_tail_last_n_and_too_short():
    assert mean_tail(np.array([100.0, 1.0, 2.0, 3.0]), 3) == pytest.approx(2.0)  # only the last three
    assert math.isnan(mean_tail(np.array([1.0, 2.0]), 3))  # no partial mean
    with pytest.raises(ValueError):
        mean_tail(np.array([1.0]), 0)


def test_ratio_stats_hand_values_and_guards():
    num = np.array([10.0, 12.0, 30.0, 5.0])
    den = np.array([100.0, 200.0, -50.0, 0.5])  # a negative capital and a near-zero one (0.5 < 1% of revenue 100)
    mean, low, std, n = ratio_stats(num, den, revenue_scale(np.array([100.0, 100.0, 100.0, 100.0])))
    assert (n, mean, low) == (2, pytest.approx(0.08), pytest.approx(0.06)) and math.isnan(std)  # std needs 3 periods
    assert ratio_stats(num, den)[3] == 3  # no scale: only den > 0 is needed, 0.5 counts
    assert ratio_stats(np.array([1.0, 2.0, 4.0]), np.array([1.0, 1.0, 1.0]))[2] == pytest.approx(np.std([1, 2, 4], ddof=1))


def test_ratio_stats_empty_is_nan_and_zero():
    mean, low, std, n = ratio_stats(np.array([1.0]), np.array([-1.0]))
    assert n == 0 and math.isnan(mean) and math.isnan(low) and math.isnan(std)


def test_revenue_scale_turns_missing_revenue_into_zero():
    assert revenue_scale(np.array([5.0, np.nan])).tolist() == [5.0, 0.0]
