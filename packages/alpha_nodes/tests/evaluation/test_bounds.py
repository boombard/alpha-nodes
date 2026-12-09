"""Tests of the delisting sensitivity grid (evaluation.bounds): shares, returns, cells, pairing, break-even."""

import pytest
from alpha_nodes.evaluation.bounds import (
    anchor_share,
    break_even_share,
    delist_grids,
    drift_cap,
    grid_row_sets,
    low_share,
    r_hp,
)
from alpha_nodes.evaluation.models import DelistGridSpec, GridCell, GridRowSet, MetricRow, TStats

M_BOTTOM, M_TOP, M_UNIV, SE = 0.02, 0.10, 0.06, 0.01
"""Survivor means over h = 12 and one standard error used by the hand-checked grids."""


@pytest.mark.parametrize(
    ("bucket", "h", "expected"),
    [
        ("bottom", 6, 0.111), ("bottom", 12, 0.200), ("top", 6, 0.084), ("top", 12, 0.112),
        ("universe", 6, 0.033), ("universe", 12, 0.066),
        ("bottom", 3, 0.0555),  # half the 6-month anchor, through (0, 0)
        ("bottom", 9, 0.1555),  # midway between the anchors
        ("bottom", 24, 0.400), ("top", 24, 0.224),  # anchor_12 x h/12
    ],
)  # fmt: skip
def test_share_interpolation(bucket: str, h: int, expected: float) -> None:
    assert anchor_share(bucket, h) == pytest.approx(expected)  # type: ignore[arg-type]


def test_low_share_scales_with_horizon() -> None:
    assert low_share(0.012, 12) == pytest.approx(0.012)
    assert low_share(0.012, 3) == pytest.approx(0.003)
    assert low_share(0.012, 24) == pytest.approx(0.024)


@pytest.mark.parametrize(("h", "factor"), [(1, 1 / 24), (12, 0.5), (24, 1.0), (60, 1.0)])
def test_drift_cap_scaling(h: int, factor: float) -> None:
    assert drift_cap("fail", h) == pytest.approx(-0.63 * factor)
    assert drift_cap("merge", h) == pytest.approx(0.47 * factor)


def test_r_hp_on_hand_values() -> None:
    assert r_hp(0.0, -0.315, -0.30) == pytest.approx(-0.30)  # no drift: the terminal alone
    assert r_hp(1.0, -0.315, -0.55) == pytest.approx(0.685 * 0.45 - 1)
    assert r_hp(2 / 3, 0.235, 0.0194) == pytest.approx((1 + 0.235 * 2 / 3) * 1.0194 - 1)
    assert r_hp(1.0, -0.315, -1.0) == pytest.approx(-1.0)  # total loss stays total


@pytest.fixture
def sets() -> dict[str, GridRowSet]:
    result = grid_row_sets(DelistGridSpec(), 12, M_BOTTOM, M_TOP, M_UNIV, SE, SE)
    return {s.name: s for s in result}


def _cell(rs: GridRowSet, kind: str, terminal: float, drift: float) -> GridCell:
    (cell,) = [c for c in rs.cells if c.share_kind == kind and c.terminal == terminal and c.drift == pytest.approx(drift)]
    return cell


def test_cell_counts_per_row_set(sets: dict[str, GridRowSet]) -> None:
    assert {n: len(s.cells) for n, s in sets.items()} == {"bottom": 48, "top_merger": 16, "top_mixed": 24, "universe": 48}
    assert {n: len(s.break_evens) for n, s in sets.items()} == {"bottom": 12, "top_merger": 16, "top_mixed": 24, "universe": 12}


def test_bottom_cell_on_hand_values(sets: dict[str, GridRowSet]) -> None:
    cell = _cell(sets["bottom"], "anchor", -0.55, 1.0)
    r = 0.685 * 0.45 - 1
    assert cell.share == pytest.approx(0.20)
    assert cell.ret == pytest.approx(r)
    assert cell.delta == pytest.approx(0.20 * (r - M_BOTTOM))
    assert cell.delta < 0  # dead losers lower the bucket mean
    assert cell.restored_mean == pytest.approx(M_BOTTOM + cell.delta)
    assert cell.change == pytest.approx(-cell.delta)  # the spread rises by -delta_bottom


def test_bottom_low_case_shares(sets: dict[str, GridRowSet]) -> None:
    kinds = {c.share_kind: c.share for c in sets["bottom"].cells}
    assert kinds == pytest.approx({"anchor": 0.20, "0.5%/yr": 0.005, "1.2%/yr": 0.012, "5.6%/yr": 0.056})


def test_top_rows_carry_two_shares(sets: dict[str, GridRowSet]) -> None:
    for name in ("top_merger", "top_mixed"):
        assert {c.share_kind for c in sets[name].cells} == {"anchor", "0.5%/yr"}


def test_top_merger_cell_and_pairing(sets: dict[str, GridRowSet]) -> None:
    cell = _cell(sets["top_merger"], "anchor", 0.0194, 1.0)
    r_m = 1.235 * 1.0194 - 1
    assert cell.ret == pytest.approx(r_m)
    delta_top = 0.112 * (r_m - M_TOP)
    assert cell.delta == pytest.approx(delta_top)
    # Paired universe cell: same share kind and drift index, failure terminal at the middle value (-55 %).
    r_u = 0.56 * r_m + 0.44 * (0.685 * 0.45 - 1)
    delta_u = 0.066 * (r_u - M_UNIV)
    assert cell.change == pytest.approx(delta_top - delta_u)
    assert _cell(sets["universe"], "anchor", -0.55, 1.0).delta == pytest.approx(delta_u)


def test_top_mixed_cell_and_pairing(sets: dict[str, GridRowSet]) -> None:
    cell = _cell(sets["top_mixed"], "0.5%/yr", -1.0, 2 / 3)
    r_m = (1 + 0.235 * 2 / 3) * 1.0194 - 1
    r_f_top = -1.0  # the non-mergers get no pre-delisting drift
    r = 0.85 * r_m + 0.15 * r_f_top
    assert cell.ret == pytest.approx(r)
    assert cell.share == pytest.approx(0.005)
    r_f_u = (1 - 0.315 * 2 / 3) * 0.0 - 1.0  # the universe's failures take the same drift index
    r_u = 0.56 * r_m + 0.44 * r_f_u
    delta_u = 0.005 * (r_u - M_UNIV)
    assert cell.change == pytest.approx(0.005 * (r - M_TOP) - delta_u)  # same failure terminal t = -100 %


def test_universe_row_set_has_no_change(sets: dict[str, GridRowSet]) -> None:
    cell = _cell(sets["universe"], "anchor", -0.30, 1 / 3)
    r_m = (1 + 0.235 / 3) * 1.0194 - 1
    r_f = (1 - 0.315 / 3) * 0.70 - 1
    assert cell.ret == pytest.approx(0.56 * r_m + 0.44 * r_f)
    assert cell.change is None
    assert {c.share_kind for c in sets["universe"].cells} == {"anchor", "0.5%/yr", "1.2%/yr", "5.6%/yr"}


def test_top_delta_can_be_negative(sets: dict[str, GridRowSet]) -> None:
    """A merger return below the top survivors' mean lowers the top bucket; it is reported signed."""
    assert _cell(sets["top_merger"], "anchor", 0.0194, 0.0).delta < 0


def test_break_even_is_the_share_that_makes_the_change_one_se(sets: dict[str, GridRowSet]) -> None:
    be = next(b for b in sets["bottom"].break_evens if b.terminal == -0.55 and b.drift == pytest.approx(1.0))
    assert be.share is not None
    r = 0.685 * 0.45 - 1
    assert be.share * (M_BOTTOM - r) == pytest.approx(SE)  # change = -share x (R - m) equals one se
    uni_ret = 0.56 * (1.235 * 1.0194 - 1) + 0.44 * (0.685 * 0.45 - 1)  # paired universe return, k = 1, t = -55 %
    for kind, ratio in (("anchor", 0.066 / 0.112), ("0.5%/yr", 1.0)):
        top = next(
            b for b in sets["top_merger"].break_evens
            if b.terminal == 0.0231 and b.drift == pytest.approx(1.0) and b.share_kind == kind
        )  # fmt: skip
        assert top.share is not None
        # The full change at the break-even share, universe term included, is one se.
        change = top.share * (top.ret - M_TOP) - ratio * top.share * (uni_ret - M_UNIV)
        assert change == pytest.approx(SE)
        assert top.share != pytest.approx(SE / (top.ret - M_TOP))  # the universe term matters
    uni = next(b for b in sets["universe"].break_evens if b.terminal == -1.0 and b.drift == pytest.approx(0.0))
    assert uni.share is not None
    assert uni.share * (M_UNIV - uni.ret) == pytest.approx(SE)


def test_break_even_none_when_sign_is_wrong() -> None:
    """With universe survivors far below the paired universe return, its term cancels the top gain: none."""
    result = {s.name: s for s in grid_row_sets(DelistGridSpec(), 12, M_BOTTOM, M_TOP, -0.9, SE, SE)}
    be = next(b for b in result["top_merger"].break_evens if b.terminal == 0.0194 and b.drift == pytest.approx(0.0))
    assert be.ret < M_TOP and be.share is None
    assert all(c.change is not None and c.change < 0 for c in result["top_merger"].cells if c.drift == 0.0)


def test_break_even_none_for_bottom_when_return_above_survivors() -> None:
    result = {s.name: s for s in grid_row_sets(DelistGridSpec(), 12, -0.9, M_TOP, M_UNIV, SE, SE)}
    assert all(b.share is None for b in result["bottom"].break_evens if b.terminal == -0.3 and b.drift == 0.0)


def test_break_even_top_matches_cell_changes(sets: dict[str, GridRowSet]) -> None:
    """The break-even share reproduces the cell's own change: change(share) is linear along the kind's path."""
    for name in ("top_merger", "top_mixed"):
        for be in sets[name].break_evens:
            cells = [c for c in sets[name].cells if c.terminal == be.terminal and c.drift == be.drift and c.share_kind == be.share_kind]
            (cell,) = cells
            assert cell.change is not None
            if be.share is None:
                assert cell.change <= 0
            else:
                assert cell.change / cell.share * be.share == pytest.approx(SE)


@pytest.mark.parametrize(("coef", "se", "expected"), [(0.5, 0.01, 0.02), (-0.5, 0.01, None), (0.0, 0.01, None), (0.5, None, None), (0.5, 0.0, None)])
def test_break_even_share(coef: float, se: float | None, expected: float | None) -> None:
    assert break_even_share(coef, se) == expected


def test_undefined_se_gives_none_break_evens() -> None:
    result = grid_row_sets(DelistGridSpec(), 12, M_BOTTOM, M_TOP, M_UNIV, None, None)
    assert all(b.share is None for s in result for b in s.break_evens)


def test_spec_overrides_change_the_grid() -> None:
    spec = DelistGridSpec(fail_terminals=[-0.5], merger_terminals=[0.02], drift_points=[0.0, 1.0], low_shares=[0.01], top_low_shares=[0.01])
    counts = {s.name: len(s.cells) for s in grid_row_sets(spec, 6, M_BOTTOM, M_TOP, M_UNIV, SE, SE)}
    assert counts == {"bottom": 2 * 2, "top_merger": 2 * 2, "top_mixed": 2 * 2, "universe": 2 * 2}


def _stats(mean: float, se: float | None) -> TStats:
    return TStats(mean=mean, se_ewc=se, t_naive=None, t_ewc=None, p_ewc=None, ewc_dof=None,
                  t_nw=None, p_nw=None, nw_crit=None, nw_lag=None, n=50)  # fmt: skip


def _row(horizon: int = 12, **extra: object) -> MetricRow:
    base = {
        "market": "TOY", "signal": "mom_12_1", "ranking": "market", "horizon": horizon, "period": "all",
        "names_median": 30.0, "ic": _stats(0.03, 0.01), "spread": _stats(0.05, SE),
        "top_excess": _stats(0.02, SE), "top_turnover": 0.4, "spread_net": 0.0, "top_excess_net": 0.0,
        "bottom_mean": M_BOTTOM, "top_mean": M_TOP, "universe_mean": M_UNIV,
    }  # fmt: skip
    return MetricRow.model_validate({**base, **extra})


def test_delist_grids_one_per_row_with_survivor_means() -> None:
    grids = delist_grids(DelistGridSpec(), [_row(12), _row(6, period="pre")])
    assert [(g.horizon, g.period) for g in grids] == [(12, "all"), (6, "pre")]
    assert grids[0].anchors == pytest.approx({"bottom": 0.2, "top": 0.112, "universe": 0.066})
    assert [s.name for s in grids[0].row_sets] == ["bottom", "top_merger", "top_mixed", "universe"]
    assert grids[0].row_sets[0].se == SE and grids[0].row_sets[0].statistic == "spread"
    assert grids[0].row_sets[1].statistic == "top_excess"


def test_delist_grids_skip_rows_without_means() -> None:
    assert delist_grids(DelistGridSpec(), [_row(bottom_mean=None)]) == []
