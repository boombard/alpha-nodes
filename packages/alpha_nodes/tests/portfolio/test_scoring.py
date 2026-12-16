"""`score_cross_section` (TASK-258): the pure scoring shared by the `signal_scores` node and the backtest."""

import asyncio
import inspect
from collections.abc import Mapping, Sequence
from datetime import date

import numpy as np
import pytest
from alpha_nodes.kernels.portfolio import blend_coefficients, composite, unit_score
from alpha_nodes.nodes.signal_scores import SignalScoresNode
from alpha_nodes.peers import POOL_KEY, PeerDistribution, PeerGroup, sector_group_key
from alpha_nodes.portfolio import scoring
from alpha_nodes.portfolio.models import BlendSpec, SignalEvidence, SignalScores, SignalSpec
from alpha_nodes.portfolio.scoring import score_cross_section
from lensgraph.node import NodeContext

DAY = date(2026, 11, 27)
A = SignalSpec(signal_id="a", source="peer_distribution", field="mom_12_1")
B = SignalSpec(signal_id="b", source="peer_distribution", field="season_1y")


def _ev(signal_id: str, market: str, ic: float) -> SignalEvidence:
    return SignalEvidence(
        signal_id=signal_id, market=market, status="measured", ic_mean=ic,
        window_end=date(2025, 12, 31), source="lab:toy",
    )  # fmt: skip


def _score(
    signals: list[SignalSpec],
    values: Mapping[str, Sequence[float | None]],
    chains: Mapping[str, Sequence[Sequence[str]]],
    *,
    markets: list[str] | None = None,
    evidence: list[SignalEvidence] | None = None,
    blend: BlendSpec | None = None,
    min_peers: int = 2,
    group_values: Mapping[str, Sequence[Mapping[str, float]]] | None = None,
) -> SignalScores:
    n = len(next(iter(values.values())))
    return score_cross_section(
        effective_date=DAY, signals=signals, symbols=[f"s{i}" for i in range(n)],
        markets=markets or ["GB"] * n, sectors=[None] * n, values=values, chains=chains,
        min_peers=min_peers, evidence=evidence or [], blend=blend or BlendSpec(), group_values=group_values,
    )  # fmt: skip


def test_country_group_used_when_enough_peers() -> None:
    chain = [["GB", POOL_KEY]] * 4
    out = _score([A], {"a": [1.0, 2.0, 3.0, 4.0]}, {"a": chain})
    assert out.groups["a"] == ["GB"] * 4
    assert out.percentiles["a"] == pytest.approx([0.0, 1 / 3, 2 / 3, 1.0])


def test_falls_back_to_pool_below_min_peers() -> None:
    chains = [["GB", POOL_KEY]] * 3 + [["US", POOL_KEY]]  # US has no other member
    out = _score([A], {"a": [1.0, 2.0, 3.0, 4.0]}, {"a": chains}, min_peers=2)
    assert out.groups["a"] == ["GB", "GB", "GB", POOL_KEY]
    assert out.percentiles["a"][3] == 1.0  # ranked in the pool of four
    assert out.percentiles["a"][0] == 0.0  # GB of three


def test_absent_value_has_no_percentile() -> None:
    out = _score([A], {"a": [1.0, None, 3.0, 4.0]}, {"a": [["GB"]] * 4})
    assert out.percentiles["a"][1] is None and out.groups["a"][1] is None
    assert out.percentiles["a"][3] == 1.0  # the absent member is not a peer
    assert out.composite[1] is None


def test_composite_matches_blend_kernels() -> None:
    values: dict[str, list[float | None]] = {"a": [1.0, 2.0, 3.0, 4.0], "b": [4.0, 1.0, 2.0, 3.0]}
    pa, pb = np.array([0, 1, 2, 3]) / 3, np.array([1.0, 0.0, 1 / 3, 2 / 3])  # hand-computed percentiles
    ev = [_ev("a", "GB", 0.04), _ev("b", "GB", 0.02)]
    out = _score([A, B], values, {k: [["GB"]] * 4 for k in values}, evidence=ev)
    b = blend_coefficients(
        np.array([0.04, 0.02]), np.array([True, True]), np.array([False, False]),
        weighting="ic", shrink_to_equal=BlendSpec().shrink_to_equal, max_prior_weight=BlendSpec().max_prior_weight,
    )  # fmt: skip
    expected = composite(np.column_stack([unit_score(pa), unit_score(pb)]), b)
    assert out.percentiles["b"] == pytest.approx(list(pb))
    assert out.weights_used["GB"] == pytest.approx({"a": b[0], "b": b[1]})
    assert out.composite == pytest.approx(list(expected))


def test_signal_outside_its_markets_has_zero_weight() -> None:
    gb_only = A.model_copy(update={"markets": ["GB"]})
    out = _score(
        [gb_only], {"a": [1.0, 2.0, 3.0, 4.0]}, {"a": [["P"]] * 4}, markets=["GB", "GB", "US", "US"],
        evidence=[_ev("a", "GB", 0.04), _ev("a", "US", 0.04)],
    )  # fmt: skip
    assert out.weights_used["US"] == {"a": 0.0} and out.weights_used["GB"]["a"] > 0
    assert out.percentiles["a"][2:] == [None, None] and out.composite[2:] == [None, None]
    assert out.percentiles["a"][0] == pytest.approx(0.0) and out.percentiles["a"][1] == pytest.approx(1 / 3)  # US still peers


def test_pool_markets_shrinks_ic() -> None:
    values: dict[str, list[float | None]] = {"a": [1.0, 2.0, 3.0, 4.0]}
    chains = {"a": [["P"]] * 4}
    ev = [_ev("a", "GB", 0.04), _ev("a", "US", 0.01)]
    kw = {"markets": ["GB", "GB", "US", "US"], "evidence": ev}
    plain = _score([A], values, chains, blend=BlendSpec(weighting="ic", shrink_to_equal=0.0), **kw)
    pooled = _score([A], values, chains, blend=BlendSpec(weighting="ic", shrink_to_equal=0.0, pool_markets=0.5), **kw)
    assert plain.weights_used["GB"]["a"] > pooled.weights_used["GB"]["a"] > pooled.weights_used["US"]["a"] > plain.weights_used["US"]["a"]


def test_node_equals_function() -> None:
    gb: list[float | None] = [float(i) for i in range(5)]
    us: list[float | None] = [1.0, 2.0]
    g, u = [f"g{i}" for i in range(5)], ["u0", "u1"]
    groups = {
        "GB": PeerGroup(key="GB", symbols=g, values={"mom_12_1": gb}),
        "US": PeerGroup(key="US", symbols=u, values={"mom_12_1": us}),
        POOL_KEY: PeerGroup(key=POOL_KEY, symbols=g + u, values={"mom_12_1": [*gb, *us]}),
    }
    peers = PeerDistribution(
        effective_date=DAY, screen="t", min_peers=3, groups=groups, fields=["mom_12_1"], grouping="listing_country"
    )  # fmt: skip
    empty = PeerDistribution(
        effective_date=DAY, screen="t", min_peers=3, grouping="sector_region", fields=["x"],
        groups={"Tech@Europe": PeerGroup(key="Tech@Europe", symbols=[], values={"x": []})},
    )  # fmt: skip
    ev = [_ev("a", "GB", 0.04), _ev("a", "US", 0.02)]
    node = SignalScoresNode(signals=[A], evidence=ev)
    out = node.run(NodeContext(run_id="r", candidate=None), peers=peers, fundamental_peers=empty)
    out = asyncio.run(out) if asyncio.iscoroutine(out) else out
    direct = score_cross_section(
        effective_date=DAY, signals=[A], symbols=[*g, *u], markets=["GB"] * 5 + ["US"] * 2, sectors=[None] * 7,
        values={"a": [*gb, *us]}, chains={"a": [["GB", POOL_KEY]] * 5 + [["US", POOL_KEY]] * 2},
        min_peers=3, evidence=ev, blend=BlendSpec(),
    )  # fmt: skip
    assert out == direct


def _run_node(node: SignalScoresNode, peers: PeerDistribution, fund: PeerDistribution) -> SignalScores:
    out = node.run(NodeContext(run_id="r", candidate=None), peers=peers, fundamental_peers=fund)
    return asyncio.run(out) if asyncio.iscoroutine(out) else out


def _dist(groups: dict[str, tuple[list[str], list[float | None]]], field: str, grouping: str) -> PeerDistribution:
    return PeerDistribution(
        effective_date=DAY, screen="t", min_peers=3, fields=[field], grouping=grouping,
        groups={k: PeerGroup(key=k, symbols=s, values={field: v}) for k, (s, v) in groups.items()},
    )  # fmt: skip


EY = SignalSpec(signal_id="earnings_yield", source="fundamental_peer_distribution", field="earnings_yield")
_EU, _SCR = sector_group_key("Tech", "Europe"), sector_group_key("Tech", "screen")
_EMPTY_PRICE = _dist({"GB": ([], []), POOL_KEY: ([], [])}, "mom_12_1", "listing_country")


def test_node_equals_function_for_fundamentals_with_unranked_member() -> None:
    """t5 sits only in the screen group: a peer there, but unranked (no region group)."""
    members = [f"t{i}" for i in range(6)]
    fund = _dist({_EU: (members[:5], [float(i) for i in range(5)]), _SCR: (members, [float(i) for i in range(6)])}, "earnings_yield", "sector_region")  # fmt: skip
    out = _run_node(SignalScoresNode(signals=[EY], evidence=[_ev("earnings_yield", "unknown", 0.03)]), _EMPTY_PRICE, fund)
    direct = score_cross_section(
        effective_date=DAY, signals=[EY], symbols=members, markets=["unknown"] * 6, sectors=["Tech"] * 6,
        values={"earnings_yield": [float(i) for i in range(6)]},
        chains={"earnings_yield": [[_EU, _SCR]] * 5 + [[_SCR]]}, min_peers=3,
        evidence=[_ev("earnings_yield", "unknown", 0.03)], blend=BlendSpec(),
        unranked={"earnings_yield": [False] * 5 + [True]},
    )  # fmt: skip
    assert out == direct
    assert out.groups["earnings_yield"][5] is None and out.groups["earnings_yield"][0] == _EU


def test_member_without_local_value_still_counts_in_wide_group() -> None:
    """Local value None, wide value present: unranked itself, yet a peer of others in the wide group."""
    members = [f"t{i}" for i in range(5)]
    local = (members, [None, 1.0, 2.0, None, None])  # only t1, t2 hold a local value: too few peers
    fund = _dist({_EU: local, _SCR: (members, [9.0, 1.0, 2.0, 3.0, 4.0])}, "earnings_yield", "sector_region")
    out = _run_node(SignalScoresNode(signals=[EY], evidence=[]), _EMPTY_PRICE, fund)
    pct = dict(zip(out.symbols, out.percentiles["earnings_yield"], strict=True))
    assert pct["t0"] is None  # no local value: unranked
    assert pct["t1"] == pytest.approx(0.0) and pct["t2"] == pytest.approx(0.25)  # t0's 9.0 is a wide peer (5 values)


def test_missing_field_raises_only_when_ranking_reaches_the_group() -> None:
    members = [f"g{i}" for i in range(4)]
    bad = PeerDistribution(
        effective_date=DAY, screen="t", min_peers=3, fields=["other"], grouping="listing_country",
        groups={k: PeerGroup(key=k, symbols=members, values={"other": [1.0] * 4}) for k in ("GB", POOL_KEY)},
    )  # fmt: skip
    empty_fund = _dist({_EU: ([], [])}, "earnings_yield", "sector_region")
    with pytest.raises(ValueError, match="no values for field mom_12_1"):
        _run_node(SignalScoresNode(signals=[A], evidence=[]), bad, empty_fund)
    restricted = A.model_copy(update={"markets": ["US"]})  # no member is in US: no group is reached
    out = _run_node(SignalScoresNode(signals=[restricted], evidence=[]), bad, empty_fund)
    assert out.percentiles["a"] == [None] * 4


def test_code_version_covers_the_scoring_module_and_input_reader() -> None:
    assert scoring in SignalScoresNode.code_deps
    assert "def _signal_inputs" in inspect.getsource(SignalScoresNode)  # `code_version` hashes the class source


def test_group_values_override_the_member_value_per_group() -> None:
    """Member s0 holds 1.0 locally and 5.0 in the pool: the pool cross-section uses 5.0."""
    chains = {"a": [["L", "W"], ["L", "W"], ["W"], ["W"]]}
    kw = {"values": {"a": [1.0, 2.0, 3.0, 4.0]}, "chains": chains}
    out = _score([A], group_values={"a": [{"L": 1.0, "W": 5.0}, {}, {}, {}]}, **kw)  # type: ignore[arg-type]
    assert out.groups["a"] == ["W"] * 4  # L has one other member: all fall back to W
    assert out.percentiles["a"] == pytest.approx([1.0, 0.0, 1 / 3, 2 / 3])  # s0 ranks as 5.0, the top
    plain = _score([A], **kw)  # type: ignore[arg-type]
    assert plain.percentiles["a"][0] == 0.0  # without the override s0 is 1.0, the bottom


def test_group_values_none_equals_values_only() -> None:
    kw = {"values": {"a": [1.0, None, 3.0, 4.0]}, "chains": {"a": [["GB"]] * 4}}
    assert _score([A], **kw) == _score([A], group_values={"a": [{}] * 4}, **kw)  # type: ignore[arg-type]


# --- ridge weighting (TASK-265) ---

RIDGE = BlendSpec(weighting="ridge", ridge_lambda=1e-9, shrink_to_equal=0.0, max_prior_weight=1.0)


def _two_signal_inputs():
    chain = [["GB"]] * 6
    values = {"a": [float(i) for i in range(6)], "b": [float(i) for i in range(6)]}
    return values, {"a": chain, "b": chain}


def test_ridge_blend_uses_market_correlation() -> None:
    """`weights_used` are the ridge coefficients of the market's correlation, then shrink and cap as for IC."""
    values, chains = _two_signal_inputs()
    ev = [_ev("a", "GB", 0.04), _ev("b", "GB", 0.03)]
    corr = np.array([[1.0, 0.5], [0.5, 1.0]])
    out = score_cross_section(
        effective_date=DAY, signals=[A, B], symbols=[f"s{i}" for i in range(6)], markets=["GB"] * 6,
        sectors=[None] * 6, values=values, chains=chains, min_peers=2, evidence=ev, blend=RIDGE,
        corr={"GB": corr},
    )  # fmt: skip
    expected = np.linalg.solve(corr, [0.04, 0.03])
    assert [out.weights_used["GB"][k] for k in ("a", "b")] == pytest.approx(list(expected), rel=1e-6)


def test_ridge_needs_correlation_for_every_market() -> None:
    values, chains = _two_signal_inputs()
    with pytest.raises(ValueError, match="corr"):
        _score([A, B], values, chains, evidence=[_ev("a", "GB", 0.04)], blend=RIDGE)


def test_node_rejects_ridge_weighting() -> None:
    """The live node has no score history to estimate the correlation: a setup error."""
    with pytest.raises(ValueError, match="ridge"):
        SignalScoresNode(signals=[A], evidence=[], blend=BlendSpec(weighting="ridge"))


def test_ridge_lambda_must_be_positive() -> None:
    with pytest.raises(ValueError):
        BlendSpec(weighting="ridge", ridge_lambda=0.0)
