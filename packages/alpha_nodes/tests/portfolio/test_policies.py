"""Tests of the two portfolio policies and `expected_returns`, on the toy scores of `conftest.py`."""

from collections.abc import Sequence

import numpy as np
import pytest
from alpha_nodes.portfolio.build import expected_returns
from alpha_nodes.portfolio.models import (
    ExpectedReturns,
    PolicyInputs,
    PortfolioSpec,
    SignalScores,
)
from alpha_nodes.portfolio.policies import Listing, MeanVariancePolicy, TopNEqualPolicy, policy_for

from .conftest import FORMATION, MARKETS, SYMBOLS


@pytest.fixture
def listings() -> dict[str, Listing]:
    return {
        s: Listing(country=m, currency="GBP" if m == "GB" else "USD")
        for s, m in zip(SYMBOLS, MARKETS, strict=True)
    }


@pytest.fixture
def expected(signal_scores: SignalScores) -> ExpectedReturns:
    names = [s for s in SYMBOLS if signal_scores.score(s) is not None]
    return expected_returns(signal_scores, names, 0.08)


def inputs(
    expected: ExpectedReturns, spec: PortfolioSpec, sectors: Sequence[str | None], regions: Sequence[str | None] | None = None
) -> PolicyInputs:
    n = len(expected.symbols)
    cov = np.diag(np.full(n, 0.002)) + 0.0005
    return PolicyInputs(
        formation_date=FORMATION, expected=expected, cov_monthly=cov, sectors=list(sectors),
        regions=list(regions) if regions is not None else [None] * n, current={}, spec=spec,
    )  # fmt: skip


def test_expected_returns_mu_is_dispersion_times_composite(
    signal_scores: SignalScores, expected: ExpectedReturns
) -> None:
    assert expected.formation_date == signal_scores.effective_date
    assert expected.scale == 0.08
    for s, mu, comp in zip(expected.symbols, expected.mu, expected.composite, strict=True):
        assert comp == signal_scores.score(s)
        assert mu == pytest.approx(0.08 * comp)
    eee = expected.symbols.index("EEE")  # US: only momentum, weight 1.0, percentile 4/7
    assert expected.contributions["mom_12_1"][eee] == pytest.approx(0.08 * (4 / 7 - 0.5) * 12**0.5)
    assert expected.contributions["earnings_yield"][eee] == 0.0


def test_expected_returns_flags(expected: ExpectedReturns) -> None:
    """GB names use the prior earnings_yield; US names have no weight on it (unmeasured there)."""
    gb = expected.symbols.index("AAA.L")
    us = expected.symbols.index("EEE")
    assert "prior_used" in expected.flags["AAA.L"]
    assert "ic_unmeasured:earnings_yield" in expected.flags["EEE"]
    assert "prior_used" not in expected.flags["EEE"]
    assert expected.coverage[gb] == 2
    assert expected.coverage[us] == 1


def test_expected_returns_rejects_name_without_composite(signal_scores: SignalScores) -> None:
    with pytest.raises(ValueError, match="HHH"):
        expected_returns(signal_scores, ["AAA.L", "HHH"], 0.1)


def test_mean_variance_and_top_n_policies_swap_by_config(
    expected: ExpectedReturns, portfolio_spec: PortfolioSpec, listings: dict[str, Listing]
) -> None:
    sectors = [None] * len(expected.symbols)
    mv_spec = portfolio_spec.model_copy(update={"policy": "mean_variance", "max_weight": 0.5, "sector_cap": None})
    top_spec = portfolio_spec.model_copy(update={"policy": "top_n_equal", "max_names": 3, "max_weight": 0.5, "sector_cap": None})
    mv_policy, top_policy = policy_for(mv_spec, listings), policy_for(top_spec, listings)
    assert isinstance(mv_policy, MeanVariancePolicy)
    assert isinstance(top_policy, TopNEqualPolicy)
    mv = mv_policy.target_weights(inputs(expected, mv_spec, sectors))
    top = top_policy.target_weights(inputs(expected, top_spec, sectors))
    assert mv.policy == "mean_variance" and top.policy == "top_n_equal"
    assert sum(mv.weights.values()) == pytest.approx(1.0)
    assert mv.solver_status == "optimal" and mv.ex_ante_vol and mv.ex_ante_vol > 0
    assert set(top.weights) == {"GGG", "FFF", "EEE"}  # the three highest composites
    assert all(w == pytest.approx(1 / 3) for w in top.weights.values())
    assert top.cash == pytest.approx(0.0)


def test_top_n_respects_sector_cap_without_relaxing(
    expected: ExpectedReturns, portfolio_spec: PortfolioSpec, listings: dict[str, Listing]
) -> None:
    """Cap 0.4 with weight 1/4 each: at most one name per sector; the cap is never relaxed, cash absorbs the gap."""
    spec = portfolio_spec.model_copy(update={"policy": "top_n_equal", "max_names": 4, "sector_cap": 0.4, "max_weight": 0.5})
    sectors = [{"AAA.L": "A", "BBB.L": "A", "CCC.L": "B", "DDD.L": "B", "EEE": "C", "FFF": "C", "GGG": "D"}[s] for s in expected.symbols]
    target = policy_for(spec, listings).target_weights(inputs(expected, spec, sectors))
    by_sector: dict[str, float] = {}
    for s, w in target.weights.items():
        by_sector[sectors[expected.symbols.index(s)] or "unknown"] = by_sector.get(
            sectors[expected.symbols.index(s)] or "unknown", 0.0
        ) + w
    assert all(v <= 0.4 + 1e-9 for v in by_sector.values())
    assert set(target.weights) == {"GGG", "FFF", "DDD.L", "BBB.L"}  # next-best per sector, skipping repeats
    assert target.cash == pytest.approx(0.0)


def test_top_n_cash_when_caps_leave_too_few_names(
    expected: ExpectedReturns, portfolio_spec: PortfolioSpec, listings: dict[str, Listing]
) -> None:
    spec = portfolio_spec.model_copy(update={"policy": "top_n_equal", "max_names": 4, "sector_cap": 0.25, "max_weight": 0.5})
    sectors: list[str | None] = ["same"] * len(expected.symbols)
    target = policy_for(spec, listings).target_weights(inputs(expected, spec, sectors))
    assert len(target.weights) == 1 and target.cash == pytest.approx(0.75)


def test_mean_variance_needs_cost_entry(
    expected: ExpectedReturns, portfolio_spec: PortfolioSpec, listings: dict[str, Listing]
) -> None:
    from alpha_nodes.portfolio.trades import MissingCostEntry

    broken = dict(listings, GGG=Listing(country="JP", currency="JPY"))
    with pytest.raises(MissingCostEntry, match="JP"):
        policy_for(portfolio_spec, broken).target_weights(
            inputs(expected, portfolio_spec, [None] * len(expected.symbols))
        )


def _regions(expected: ExpectedReturns) -> list[str | None]:
    return ["Europe" if s.endswith(".L") else "Americas" for s in expected.symbols]


def test_top_n_respects_region_cap_without_relaxing(
    expected: ExpectedReturns, portfolio_spec: PortfolioSpec, listings: dict[str, Listing]
) -> None:
    """Composites rise with the index, so the US names (EEE, FFF, GGG) lead; cap 0.5 at 1/4 each lets two in, then GB fills up."""
    spec = portfolio_spec.model_copy(
        update={"policy": "top_n_equal", "max_names": 4, "sector_cap": None, "region_cap": 0.5, "max_weight": 0.5}
    )
    regions = _regions(expected)
    target = policy_for(spec, listings).target_weights(inputs(expected, spec, [None] * len(regions), regions))
    by_region: dict[str, float] = {}
    for s, w in target.weights.items():
        r = regions[expected.symbols.index(s)] or "unknown"
        by_region[r] = by_region.get(r, 0.0) + w
    assert by_region == pytest.approx({"Americas": 0.5, "Europe": 0.5})
    assert set(target.weights) == {"GGG", "FFF", "DDD.L", "CCC.L"}


def test_top_n_region_cap_leaves_cash_when_too_few_names(
    expected: ExpectedReturns, portfolio_spec: PortfolioSpec, listings: dict[str, Listing]
) -> None:
    spec = portfolio_spec.model_copy(
        update={"policy": "top_n_equal", "max_names": 4, "sector_cap": None, "region_cap": 0.25, "max_weight": 0.5}
    )
    target = policy_for(spec, listings).target_weights(
        inputs(expected, spec, [None] * len(expected.symbols), ["one"] * len(expected.symbols))
    )
    assert len(target.weights) == 1 and target.cash == pytest.approx(0.75)


def test_mean_variance_policy_passes_region_cap_through(
    expected: ExpectedReturns, portfolio_spec: PortfolioSpec, listings: dict[str, Listing]
) -> None:
    spec = portfolio_spec.model_copy(update={"max_weight": 0.5, "sector_cap": None, "region_cap": 0.5})
    regions = _regions(expected)
    target = policy_for(spec, listings).target_weights(inputs(expected, spec, [None] * len(regions), regions))
    america = sum(w for s, w in target.weights.items() if regions[expected.symbols.index(s)] == "Americas")
    assert america <= 0.5 + 1e-6
    assert "region_cap:Americas" in target.binding


def test_top_n_honours_region_caps(
    expected: ExpectedReturns, portfolio_spec: PortfolioSpec, listings: dict[str, Listing]
) -> None:
    """Per-region cap 0.25 on Americas (one name at 1/4) overrides the 0.75 default; Europe fills the rest."""
    spec = portfolio_spec.model_copy(update={
        "policy": "top_n_equal", "max_names": 4, "sector_cap": None, "max_weight": 0.5,
        "region_cap": 0.75, "region_caps": {"Americas": 0.25},
    })  # fmt: skip
    regions = _regions(expected)
    target = policy_for(spec, listings).target_weights(inputs(expected, spec, [None] * len(regions), regions))
    america = [s for s in target.weights if regions[expected.symbols.index(s)] == "Americas"]
    assert america == ["GGG"] and len(target.weights) == 4
