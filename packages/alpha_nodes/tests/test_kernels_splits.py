"""Tests for the split-factor kernel."""

import pytest
from alpha_nodes.kernels import split_factor


@pytest.mark.parametrize("ratio, expected", [(4.0, 4.0), (3.9, 4.0), (0.25, 0.25), (0.26, 0.25), (20.0, 20.0)])
def test_split_factor_recognises_splits_and_reverse_splits(ratio: float, expected: float) -> None:
    assert split_factor(ratio, tolerance=0.05) == pytest.approx(expected)


@pytest.mark.parametrize("ratio", [1.0, 1.05, 1.5, 0.9, 6.0, 0.0, -4.0, float("nan")])
def test_split_factor_none_for_ordinary_moves(ratio: float) -> None:
    assert split_factor(ratio) is None


def test_split_factor_tolerance_is_relative_and_adjustable() -> None:
    assert split_factor(3.7) is None  # 7.5% off 4 with the default 3%
    assert split_factor(3.7, tolerance=0.1) == 4.0
