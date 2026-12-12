"""Tests for campaign allocation (documentation/design/core/campaigns.md, Campaigns)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st
from lensgraph.campaign import (
    BetaPrior,
    Quotas,
    StratumState,
    allocate,
    draw_order,
    pass_rate,
    ranked_order,
    stratum_targets,
)
from lensgraph.graph import ParamsError

PRIOR = BetaPrior(alpha=1.0, beta=1.0)


def _state(target=10, accepted=0, passed=0, failed=0, remaining=100) -> StratumState:
    return StratumState(
        target=target, accepted=accepted, passed=passed, failed=failed, remaining=remaining
    )


def test_equal_targets_sum_exactly():
    sizes = {f"s{i:02d}": 100 for i in range(11)}
    t = stratum_targets(Quotas(total_min=50), sizes)
    assert sum(t.values()) == 50
    assert [t[f"s{i:02d}"] for i in range(11)] == [5] * 6 + [4] * 5


def test_proportional_targets_largest_remainder():
    q = Quotas(total_min=10, mode="proportional")
    t = stratum_targets(q, {"a": 50, "b": 30, "c": 20, "d": 0})
    assert t == {"a": 5, "b": 3, "c": 2, "d": 0}
    t = stratum_targets(Quotas(total_min=10, mode="proportional"), {"a": 1, "b": 1, "c": 1})
    assert t == {"a": 4, "b": 3, "c": 3}  # tie on remainders -> sorted name order


def test_explicit_targets_unknown_stratum_raises():
    q = Quotas(total_min=5, mode="explicit", per_stratum_min={"a": 3, "zz": 2})
    with pytest.raises(ParamsError):
        stratum_targets(q, {"a": 10, "b": 10})


def test_explicit_targets_absent_strata_get_zero():
    q = Quotas(total_min=3, mode="explicit", per_stratum_min={"a": 3})
    assert stratum_targets(q, {"a": 10, "b": 10}) == {"a": 3, "b": 0}


def test_small_stratum_keeps_its_target():
    t = stratum_targets(Quotas(total_min=10), {"a": 1, "b": 0})
    assert t == {"a": 5, "b": 5}


@given(
    total=st.integers(1, 500),
    sizes=st.dictionaries(st.text("abcdef", min_size=1, max_size=3), st.integers(0, 1000), min_size=1),
    mode=st.sampled_from(["equal", "proportional"]),
)
def test_targets_sum_property(total, sizes, mode):
    if mode == "proportional" and sum(sizes.values()) == 0:
        return
    assert sum(stratum_targets(Quotas(total_min=total, mode=mode), sizes).values()) == total


def test_pass_rate_posterior_mean():
    assert pass_rate(PRIOR, 0, 0) == 0.5
    assert pass_rate(BetaPrior(alpha=2, beta=3), 3, 7) == pytest.approx(5 / 15)


def test_allocate_sizes_by_deficit_over_pass_rate():
    s = {"a": _state(target=10, accepted=6, passed=6, failed=6)}  # rate 7/14 = .5, deficit 4
    assert allocate(s, prior=PRIOR, batch_size=100, remaining_evaluations=100) == {"a": 8}


def test_allocate_scales_to_cap_every_deficit_stratum_gets_one():
    s = {"a": _state(target=100), "b": _state(target=2), "c": _state(target=1)}
    out = allocate(s, prior=PRIOR, batch_size=10, remaining_evaluations=1000)
    assert sum(out.values()) == 10
    assert all(v >= 1 for v in out.values())
    out = allocate(s, prior=PRIOR, batch_size=2, remaining_evaluations=1000)
    assert out == {"a": 1, "b": 1, "c": 0}  # sorted name order gets the last slots


def test_allocate_respects_remaining_evaluations_and_per_stratum_max():
    s = {"a": _state(target=100), "b": _state(target=100, accepted=5)}
    out = allocate(s, prior=PRIOR, batch_size=100, remaining_evaluations=7)
    assert sum(out.values()) == 7
    out = allocate(s, prior=PRIOR, batch_size=100, remaining_evaluations=100, per_stratum_max=5)
    assert out["b"] == 0 and out["a"] > 0
    s = {"a": _state(target=100, remaining=3)}
    assert allocate(s, prior=PRIOR, batch_size=100, remaining_evaluations=100) == {"a": 3}


def test_allocate_all_met_or_exhausted_is_zero():
    s = {"a": _state(target=5, accepted=5), "b": _state(remaining=0)}
    assert allocate(s, prior=PRIOR, batch_size=10, remaining_evaluations=10) == {"a": 0, "b": 0}


states_st = st.dictionaries(
    st.text("abcde", min_size=1, max_size=2),
    st.builds(
        StratumState,
        target=st.integers(0, 50),
        accepted=st.integers(0, 60),
        passed=st.integers(0, 60),
        failed=st.integers(0, 60),
        remaining=st.integers(0, 200),
    ),
)


@given(
    states=states_st,
    batch=st.integers(1, 100),
    evals=st.integers(0, 150),
    cap=st.none() | st.integers(1, 60),
)
def test_allocate_invariants(states, batch, evals, cap):
    out = allocate(states, prior=PRIOR, batch_size=batch, remaining_evaluations=evals,
                   per_stratum_max=cap)
    assert out == allocate(states, prior=PRIOR, batch_size=batch, remaining_evaluations=evals,
                           per_stratum_max=cap)
    assert set(out) == set(states)
    assert sum(out.values()) <= min(batch, evals)
    for name, n in out.items():
        s = states[name]
        assert 0 <= n <= s.remaining
        if s.accepted >= s.target or s.remaining == 0 or (cap is not None and s.accepted >= cap):
            assert n == 0


@given(st.lists(st.text(min_size=1, max_size=5), unique=True), st.integers(), st.text())
def test_draw_order_is_permutation_and_deterministic(members, seed, stratum):
    order = draw_order(members, seed=seed, stratum=stratum)
    assert sorted(order) == sorted(members)
    assert order == draw_order(list(reversed(members)), seed=seed, stratum=stratum)


def test_draw_order_differs_by_seed_and_stratum():
    members = [f"m{i}" for i in range(30)]
    base = draw_order(members, seed=1, stratum="a")
    assert base != draw_order(members, seed=2, stratum="a")
    assert base != draw_order(members, seed=1, stratum="b")


def test_ranked_order_descending_ties_by_id():
    scores = {"a": 1.0, "b": 3.0, "c": 3.0, "d": 2.0}
    assert ranked_order(["d", "c", "b", "a"], scores) == ["b", "c", "d", "a"]


def test_ranked_order_none_and_nan_last():
    scores = {"a": None, "b": float("nan"), "c": 1.0, "d": 5.0}
    assert ranked_order(["a", "b", "c", "d", "e"], scores) == ["d", "c", "a", "b", "e"]


def test_ranked_order_ascending():
    scores = {"a": 1.0, "b": 3.0, "c": 3.0, "d": None}
    assert ranked_order(["a", "b", "c", "d"], scores, descending=False) == ["a", "b", "c", "d"]


@given(st.permutations(["a", "b", "c", "d", "e"]))
def test_ranked_order_is_permutation_independent_of_input_order(members):
    scores = {"a": 2.0, "b": 2.0, "c": None, "d": 9.0}
    assert ranked_order(members, scores) == ["d", "a", "b", "c", "e"]
