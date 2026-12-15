"""Contract tests for alpha_nodes.portfolio.models (TASK-203)."""

from datetime import UTC, date, datetime
from typing import ClassVar

import numpy as np
import pytest
from alpha_nodes.portfolio.models import (
    BlendSpec,
    EvidenceAfterFormation,
    ExpectedReturns,
    Holding,
    InfeasibleConstraints,
    OptimiserFailed,
    PolicyInputs,
    PortfolioError,
    PortfolioPolicy,
    PortfolioResult,
    PortfolioSpec,
    Quote,
    SignalEvidence,
    SignalScores,
    SignalSpec,
    SkippedTrade,
    TargetWeights,
    Trade,
    TradeList,
)
from pydantic import ValidationError

from .conftest import FORMATION, SYMBOLS


def test_signal_spec_field_must_match_source() -> None:
    SignalSpec(signal_id="a", source="peer_distribution", field="mom_12_1")
    SignalSpec(signal_id="b", source="fundamental_peer_distribution", field="earnings_yield")
    with pytest.raises(ValidationError):
        SignalSpec(signal_id="a", source="peer_distribution", field="earnings_yield")
    with pytest.raises(ValidationError):
        SignalSpec(signal_id="b", source="fundamental_peer_distribution", field="mom_12_1")


@pytest.mark.parametrize("source", ["price_behaviour", "finance_reviewer", "ai_node", ""])
def test_signal_source_rejects_lens_or_ai_node(source: str) -> None:
    with pytest.raises(ValidationError):
        SignalSpec(signal_id="a", source=source, field="mom_12_1")  # pyright: ignore[reportArgumentType]


@pytest.mark.parametrize("status", ["prior", "measured"])
def test_evidence_prior_needs_source(status: str) -> None:
    kwargs = {
        "signal_id": "a",
        "market": "GB",
        "status": status,
        "ic_mean": 0.01,
        "window_end": date(2025, 1, 1),
    }
    with pytest.raises(ValidationError):
        SignalEvidence(**kwargs, source="")  # pyright: ignore[reportArgumentType]
    SignalEvidence(**kwargs, source="prior:x")  # pyright: ignore[reportArgumentType]


def test_evidence_unmeasured_may_have_empty_source() -> None:
    SignalEvidence(
        signal_id="a",
        market="GB",
        status="unmeasured",
        ic_mean=0.0,
        window_end=date(2025, 1, 1),
        source="",
    )


def test_signal_scores_score_and_missing_symbol_none(signal_scores: SignalScores) -> None:
    assert signal_scores.score("AAA.L") == pytest.approx(0.0)
    assert signal_scores.score("GGG") == pytest.approx(0.6)
    assert signal_scores.score("HHH") is None  # present, composite missing
    assert signal_scores.score("NOPE") is None
    assert signal_scores.index_of("CCC.L") == 2
    assert signal_scores.index_of("NOPE") is None


def test_target_weights_sum_check() -> None:
    TargetWeights(formation_date=FORMATION, policy="p", weights={"A": 0.6, "B": 0.3}, cash=0.1,
                  solver_status=None, ex_ante_vol=None, binding=[])  # fmt: skip
    with pytest.raises(ValidationError):
        TargetWeights(formation_date=FORMATION, policy="p", weights={"A": 0.6, "B": 0.3}, cash=0.2,
                      solver_status=None, ex_ante_vol=None, binding=[])  # fmt: skip


def test_portfolio_spec_defaults(portfolio_spec: PortfolioSpec) -> None:
    s = portfolio_spec
    assert (s.base_currency, s.account_value, s.policy) == ("GBP", 50_000, "mean_variance")
    assert (s.max_weight, s.max_names, s.sector_cap, s.risk_aversion) == (0.10, 20, 0.25, 1.0)
    assert s.region_cap is None
    assert (s.cov_frequency, s.cov_window) == ("weekly", 104)
    assert (s.dispersion_windows, s.dispersion_window_sessions, s.min_trade_value) == (
        12,
        21,
        500.0,
    )
    b = BlendSpec()
    assert (b.weighting, b.shrink_to_equal, b.max_prior_weight) == ("ic", 0.25, 0.4)


def test_models_are_frozen_and_forbid_extra(portfolio_spec: PortfolioSpec) -> None:
    with pytest.raises(ValidationError):
        portfolio_spec.max_weight = 0.2  # pyright: ignore[reportAttributeAccessIssue]
    with pytest.raises(ValidationError):
        Holding(symbol="A", shares=1, extra=1)  # pyright: ignore[reportCallIssue]


def test_models_roundtrip_json(
    signal_scores: SignalScores, portfolio_spec: PortfolioSpec, evidence: list[SignalEvidence]
) -> None:
    expected = ExpectedReturns(
        formation_date=FORMATION, symbols=SYMBOLS[:2], mu=[0.01, -0.01], composite=[0.5, -0.5],
        contributions={"mom_12_1": [0.5, -0.5]}, scale=0.08, coverage=[1, 2],
        flags={"AAA.L": ["prior_used"], "BBB.L": []},
    )  # fmt: skip
    target = TargetWeights(formation_date=FORMATION, policy="top_n_equal", weights={"AAA.L": 0.1}, cash=0.9,
                           solver_status="optimal", ex_ante_vol=0.15, binding=["max_weight:AAA.L"])  # fmt: skip
    trades = TradeList(
        trades=[Trade(symbol="AAA.L", side="buy", shares=10, price=10.0, currency="GBP", value_base=100.0, cost_base=5.5)],
        skipped=[SkippedTrade(symbol="BBB.L", reason="below_min_trade")], total_cost_base=5.5, turnover=0.1,
    )  # fmt: skip
    result = PortfolioResult(
        portfolio_id="p1", campaign_id="c1", created_at=datetime(2026, 12, 1, tzinfo=UTC), formation_date=FORMATION,
        spec=portfolio_spec, scores_effective_date=FORMATION, expected=expected, target=target, trades=trades,
        evidence=evidence, notes=["survivorship"],
    )  # fmt: skip
    for model in (
        *signal_scores.signals, *evidence, BlendSpec(), signal_scores, expected, portfolio_spec.cost, portfolio_spec,
        target, Holding(symbol="A", shares=1.5),
        Quote(symbol="A", price=1.0, currency="GBP", fx_to_base=1.0, listing_country="GB", as_of=FORMATION),
        trades.trades[0], trades.skipped[0], trades, result,
    ):  # fmt: skip
        assert type(model).model_validate_json(model.model_dump_json()) == model


def test_errors_hierarchy() -> None:
    for err in (EvidenceAfterFormation, InfeasibleConstraints, OptimiserFailed):
        assert issubclass(err, PortfolioError)


class _ToyPolicy:
    """Equal weight over every symbol; checks the protocol structurally."""

    name: ClassVar[str] = "toy"

    def target_weights(self, inputs: PolicyInputs) -> TargetWeights:
        syms = inputs.expected.symbols
        return TargetWeights(formation_date=inputs.formation_date, policy=self.name,
                             weights={s: 1 / len(syms) for s in syms}, cash=0.0,
                             solver_status=None, ex_ante_vol=None, binding=[])  # fmt: skip


def test_policy_protocol_toy_policy_type_checks(portfolio_spec: PortfolioSpec) -> None:
    policy: PortfolioPolicy = _ToyPolicy()  # pyright checks the protocol here
    expected = ExpectedReturns(formation_date=FORMATION, symbols=["A", "B"], mu=[0.0, 0.0], composite=[0.0, 0.0],
                               contributions={}, scale=0.0, coverage=[0, 0], flags={})  # fmt: skip
    inputs = PolicyInputs(formation_date=FORMATION, expected=expected, cov_monthly=np.eye(2), sectors=[None, None],
                          regions=[None, None], current={}, spec=portfolio_spec)  # fmt: skip
    assert policy.target_weights(inputs).weights == {"A": 0.5, "B": 0.5}


def test_signal_scores_rejects_misaligned_lists(signal_scores: SignalScores) -> None:
    data = signal_scores.model_dump()
    data["composite"] = data["composite"][:-1]
    with pytest.raises(ValidationError):
        SignalScores.model_validate(data)
    data = signal_scores.model_dump()
    data["percentiles"]["mom_12_1"] = data["percentiles"]["mom_12_1"][:-1]
    with pytest.raises(ValidationError):
        SignalScores.model_validate(data)


@pytest.mark.parametrize("shape", [(2, 3), (3, 3), (1, 1)])
def test_policy_inputs_rejects_bad_cov_shape(
    portfolio_spec: PortfolioSpec, shape: tuple[int, int]
) -> None:
    """Non-square, and square but not the size of `expected.symbols` (2)."""
    expected = ExpectedReturns(formation_date=FORMATION, symbols=["A", "B"], mu=[0.0, 0.0], composite=[0.0, 0.0],
                               contributions={}, scale=0.0, coverage=[0, 0], flags={})  # fmt: skip
    with pytest.raises(ValidationError):
        PolicyInputs(formation_date=FORMATION, expected=expected, cov_monthly=np.zeros(shape), sectors=[None, None],
                     regions=[None, None], current={}, spec=portfolio_spec)  # fmt: skip


def test_max_weight_in_unit_interval(portfolio_spec: PortfolioSpec) -> None:
    assert PortfolioSpec(cost=portfolio_spec.cost, max_weight=1).max_weight == 1
    for bad in (0, -0.1, 1.01, 2):
        with pytest.raises(ValidationError):
            PortfolioSpec(cost=portfolio_spec.cost, max_weight=bad)


def test_region_cap_must_be_positive(portfolio_spec: PortfolioSpec) -> None:
    assert portfolio_spec.model_copy(update={"region_cap": 0.6}).region_cap == 0.6
    for bad in (0.0, -0.1):
        with pytest.raises(ValidationError):
            PortfolioSpec(cost=portfolio_spec.cost, region_cap=bad)


def test_policy_inputs_rejects_misaligned_regions(portfolio_spec: PortfolioSpec) -> None:
    expected = ExpectedReturns(formation_date=FORMATION, symbols=["A", "B"], mu=[0.0, 0.0], composite=[0.0, 0.0],
                               contributions={}, scale=0.0, coverage=[0, 0], flags={})  # fmt: skip
    with pytest.raises(ValidationError, match="regions"):
        PolicyInputs(formation_date=FORMATION, expected=expected, cov_monthly=np.eye(2), sectors=[None, None],
                     regions=["EU"], current={}, spec=portfolio_spec)  # fmt: skip


def test_region_caps_must_be_in_unit_interval(portfolio_spec: PortfolioSpec) -> None:
    ok = PortfolioSpec(cost=portfolio_spec.cost, region_caps={"Northern Europe": 0.3, "Americas": 1.0})
    assert ok.region_cap_for("Northern Europe") == 0.3 and ok.region_cap_for("Asia") is None
    assert (ok.region_level, portfolio_spec.region_caps) == ("un_region", None)
    for bad in (0.0, -0.1, 1.1):
        with pytest.raises(ValidationError):
            PortfolioSpec(cost=portfolio_spec.cost, region_caps={"X": bad})
    with pytest.raises(ValidationError):
        PortfolioSpec(cost=portfolio_spec.cost, region_level="continent")  # type: ignore[arg-type]
