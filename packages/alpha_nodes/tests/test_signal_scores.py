"""`signal_scores` shared node (TASK-208): peer groups, percentiles, evidence-weighted composite."""

import asyncio
from collections.abc import Mapping, Sequence
from datetime import date

import numpy as np
import pytest
from alpha_nodes.kernels.cross_section import percentile_among
from alpha_nodes.nodes.peer_rank import rank_in_chain
from alpha_nodes.nodes.signal_scores import SignalScoresNode
from alpha_nodes.peers import POOL_KEY, PeerDistribution, PeerGroup, sector_group_key
from alpha_nodes.portfolio.models import BlendSpec, SignalEvidence, SignalScores, SignalSpec
from alpha_nodes.registry import build_registry
from lensgraph.campaign import DrawScores
from lensgraph.hashing import content_hash, memo_key
from lensgraph.node import NodeContext
from pydantic import ValidationError

DAY = date(2026, 11, 27)
MIN_PEERS = 3


def _group(key: str, symbols: list[str], values: Mapping[str, Sequence[float | None]]) -> PeerGroup:
    return PeerGroup(key=key, symbols=sorted(symbols), values={f: list(v) for f, v in values.items()})


def _dist(groups: list[PeerGroup], grouping: str = "listing_country") -> PeerDistribution:
    return PeerDistribution(
        effective_date=DAY, screen="test", min_peers=MIN_PEERS, groups={g.key: g for g in groups},
        fields=list(groups[0].values), grouping=grouping,
    )  # fmt: skip


def _price(gb: Sequence[float | None], us: Sequence[float | None], field: str = "mom_12_1") -> PeerDistribution:
    """Price distribution: GB symbols g0.., US symbols u0.., and the pool of both (g sorts before u)."""
    g = [f"g{i}" for i in range(len(gb))]
    u = [f"u{i}" for i in range(len(us))]
    return _dist([
        _group("GB", g, {field: gb}), _group("US", u, {field: us}),
        _group(POOL_KEY, sorted(g + u), {field: [*gb, *us]}),
    ])  # fmt: skip


def _fund(groups: Mapping[str, tuple[list[str], Sequence[float | None]]], field: str = "earnings_yield") -> PeerDistribution:
    return _dist([_group(k, s, {field: v}) for k, (s, v) in groups.items()], grouping="sector_region")


def _empty_fund() -> PeerDistribution:
    return _fund({sector_group_key("Tech", "Europe"): ([], [])})


MOM = SignalSpec(signal_id="mom_12_1", source="peer_distribution", field="mom_12_1")
SEASON = SignalSpec(signal_id="season_1y", source="peer_distribution", field="season_1y", markets=["GB"])
EY = SignalSpec(signal_id="earnings_yield", source="fundamental_peer_distribution", field="earnings_yield")


def _ev(signal_id: str, market: str, ic: float, status: str = "measured") -> SignalEvidence:
    return SignalEvidence(
        signal_id=signal_id, market=market, status=status, ic_mean=ic,  # type: ignore[arg-type]
        window_end=date(2025, 12, 31), source=f"{'lab' if status == 'measured' else 'prior'}:toy",
    )  # fmt: skip


def _run(
    node: SignalScoresNode, peers: PeerDistribution, fundamental_peers: PeerDistribution | None = None
) -> SignalScores:
    ctx = NodeContext(run_id="r", candidate=None)
    out = node.run(ctx, peers=peers, fundamental_peers=fundamental_peers or _empty_fund())
    return asyncio.run(out) if asyncio.iscoroutine(out) else out


def _node(signals: list[SignalSpec], evidence: list[SignalEvidence], **kw: object) -> SignalScoresNode:
    return SignalScoresNode(signals=signals, evidence=evidence, **kw)  # type: ignore[arg-type]


def _col(scores: SignalScores, field: str) -> dict[str, float | None]:
    return dict(zip(scores.symbols, scores.percentiles[field], strict=True))


def test_price_signal_ranked_within_country_pool_fallback() -> None:
    gb = [float(i) for i in range(10)]
    peers = _price(gb, [1.0, 2.0])  # US has 2 symbols: below min_peers, falls back to the pool
    out = _run(_node([MOM], [_ev("mom_12_1", "GB", 0.04)]), peers)
    pct = _col(out, "mom_12_1")
    assert pct["g9"] == 1.0 and pct["g0"] == 0.0
    groups = dict(zip(out.symbols, out.groups["mom_12_1"], strict=True))
    assert groups["g3"] == "GB" and groups["u0"] == POOL_KEY
    assert out.markets[out.symbols.index("u0")] == "US" and out.markets[out.symbols.index("g0")] == "GB"


def test_price_signal_none_when_pool_too_small() -> None:
    out = _run(_node([MOM], []), _price([1.0, 2.0], [3.0]))
    assert all(p is None for p in out.percentiles["mom_12_1"])
    assert out.composite == [None] * 3


def test_fundamental_signal_sector_region_then_screen_then_none() -> None:
    eu = sector_group_key("Tech", "Europe")
    scr = sector_group_key("Tech", "screen")
    ind = sector_group_key("Industrials", "Europe")
    # Tech@Europe has 3 symbols (below the bar once the member is removed: needs 3 peers), so use 5
    tech_eu = [f"t{i}" for i in range(5)]
    small = ["s0", "s1"]
    tech_us = ["a0", "a1", "a2", "a3"]
    fund = _fund({
        eu: (tech_eu, [float(i) for i in range(5)]),
        sector_group_key("Tech", "Northern America"): (tech_us, [1.0, 2.0, 3.0, 4.0]),
        scr: (sorted(tech_eu + tech_us), [float(i) for i in range(5)] + [1.0, 2.0, 3.0, 4.0]),
        ind: (small, [1.0, 2.0]),
    })  # fmt: skip
    out = _run(_node([EY], [_ev("earnings_yield", "GB", 0.02, "prior")]), _price([1.0] * 4, [1.0] * 4), fund)
    groups = dict(zip(out.symbols, out.groups["earnings_yield"], strict=True))
    pct = _col(out, "earnings_yield")
    assert groups["t0"] == eu and pct["t4"] == 1.0
    assert groups["s0"] is None and pct["s0"] is None  # Industrials: no screen group, region too small
    assert out.sectors[out.symbols.index("t0")] == "Tech"
    assert out.sectors[out.symbols.index("s0")] == "Industrials"
    assert out.sectors[out.symbols.index("g0")] is None


def test_fundamental_signal_falls_back_to_screen_group() -> None:
    reg = sector_group_key("Tech", "Europe")
    scr = sector_group_key("Tech", "screen")
    small = ["t0", "t1"]
    wide = ["t0", "t1", "t2", "t3", "t4"]
    fund = _fund({reg: (small, [1.0, 2.0]), scr: (wide, [1.0, 2.0, 3.0, 4.0, 5.0])})
    out = _run(_node([EY], []), _price([1.0] * 4, [1.0] * 4), fund)
    groups = dict(zip(out.symbols, out.groups["earnings_yield"], strict=True))
    assert groups["t0"] == scr and groups["t1"] == scr
    assert _col(out, "earnings_yield")["t1"] == pytest.approx(0.25)


def test_signal_restricted_to_markets() -> None:
    peers = _price([float(i) for i in range(5)], [float(i) for i in range(5)], field="season_1y")
    out = _run(_node([SEASON], [_ev("season_1y", "GB", 0.03)]), peers)
    pct = _col(out, "season_1y")
    assert all(pct[f"g{i}"] is not None for i in range(5))
    assert all(pct[f"u{i}"] is None for i in range(5))
    groups = dict(zip(out.symbols, out.groups["season_1y"], strict=True))
    assert groups["u0"] is None
    assert out.composite[out.symbols.index("u0")] is None


def _ey_values(syms: list[str]) -> list[float | None]:
    """Distinct values, the top two on g5 then u5 (so g5 is at percentile 10/11 and u5 at 1)."""
    return [100.0 if s == "g5" else 101.0 if s == "u5" else float(i) for i, s in enumerate(syms)]


def _tech_everywhere(syms: list[str]) -> PeerDistribution:
    """All symbols in one Tech sector and one region (plus the screen group)."""
    group = (syms, _ey_values(syms))
    return _fund({sector_group_key("Tech", "Europe"): group, sector_group_key("Tech", "screen"): group})


def _two_market_peers() -> PeerDistribution:
    return _price([float(i) for i in range(6)], [float(i) for i in range(6)])


def test_composite_uses_market_evidence() -> None:
    peers = _two_market_peers()
    # earnings_yield data for every member through the Tech@screen group
    syms = sorted(f"{c}{i}" for c in "gu" for i in range(6))
    fund = _tech_everywhere(syms)
    node = _node(
        [MOM, EY],
        [_ev("mom_12_1", "GB", 0.04), _ev("earnings_yield", "GB", 0.04), _ev("mom_12_1", "US", 0.04)],
        blend=BlendSpec(weighting="ic", shrink_to_equal=0.0, max_prior_weight=1.0),
    )
    out = _run(node, peers, fund)
    assert out.weights_used["GB"] == pytest.approx({"mom_12_1": 0.04, "earnings_yield": 0.04})
    assert out.weights_used["US"] == pytest.approx({"mom_12_1": 0.04, "earnings_yield": 0.0})
    i, j = out.symbols.index("g5"), out.symbols.index("u5")
    z_top = np.sqrt(12) * 0.5
    z_ey_g5 = (10 / 11 - 0.5) * np.sqrt(12)
    assert out.composite[i] == pytest.approx(0.04 * z_top + 0.04 * z_ey_g5)  # both signals weighted
    assert out.composite[j] == pytest.approx(0.04 * z_top)  # US: earnings_yield has no evidence, weight 0


def test_prior_cap_applied() -> None:
    peers = _two_market_peers()
    syms = sorted(f"{c}{i}" for c in "gu" for i in range(6))
    fund = _tech_everywhere(syms)
    node = _node(
        [MOM, EY],
        [_ev("mom_12_1", "GB", 0.04), _ev("earnings_yield", "GB", 0.04, "prior")],
        blend=BlendSpec(weighting="ic", shrink_to_equal=0.0, max_prior_weight=0.4),
    )
    w = _run(node, peers, fund).weights_used["GB"]
    assert w["earnings_yield"] / sum(w.values()) == pytest.approx(0.4)


def test_member_without_any_rank_composite_none() -> None:
    peers = _price([1.0, 2.0, 3.0, None], [1.0] * 5)  # g3 has no value at all
    out = _run(_node([MOM], [_ev("mom_12_1", "GB", 0.04)]), peers)
    assert out.composite[out.symbols.index("g3")] is None
    assert out.composite[out.symbols.index("g0")] is not None
    assert out.weights_used["GB"]["mom_12_1"] > 0


def test_unmeasured_market_weight_zero_and_listed() -> None:
    out = _run(_node([MOM], [_ev("mom_12_1", "GB", 0.04)]), _two_market_peers())
    assert out.weights_used["US"] == {"mom_12_1": 0.0}  # listed, weight 0
    j = out.symbols.index("u5")
    assert out.composite[j] == 0.0  # ranked but unweighted: neutral, not None


def test_member_missing_from_price_screen_has_unknown_market() -> None:
    fund = _fund({sector_group_key("Tech", "screen"): (["x0", "x1", "x2", "x3"], [1.0, 2.0, 3.0, 4.0])})
    out = _run(_node([EY], []), _two_market_peers(), fund)
    assert out.markets[out.symbols.index("x0")] == "unknown"
    assert out.symbols == sorted(out.symbols)


def test_satisfies_draw_scores_protocol() -> None:
    out = _run(_node([MOM], [_ev("mom_12_1", "GB", 0.04)]), _two_market_peers())
    assert isinstance(out, DrawScores)
    assert out.score("g5") == out.composite[out.symbols.index("g5")]
    assert out.score("nobody") is None


def test_params_reject_lens_source() -> None:
    with pytest.raises(ValidationError):
        SignalScoresNode(signals=[{"signal_id": "x", "source": "quality_value", "field": "mom_12_1"}], evidence=[])  # type: ignore[list-item]
    with pytest.raises(ValidationError):
        _node([MOM, MOM], [])  # duplicate signal id
    with pytest.raises(ValidationError):
        _node([MOM], [_ev("nope", "GB", 0.1)])  # evidence for an unknown signal


def test_registered_with_both_inputs_and_salt_follows_params() -> None:
    node = _node([MOM], [])
    assert build_registry().get("signal_scores") is SignalScoresNode
    assert (SignalScoresNode.scope, SignalScoresNode.inputs) == (
        "shared", {"peers": "peer_distribution", "fundamental_peers": "fundamental_peer_distribution"},
    )  # fmt: skip
    assert node.memo_salt({}) == node.memo_salt({})
    assert node.memo_salt({}) != _node([MOM], [], blend=BlendSpec(shrink_to_equal=0.5)).memo_salt({})


def test_effective_date_is_the_later_of_the_two() -> None:
    fund = _empty_fund().model_copy(update={"effective_date": date(2026, 11, 30)})
    out = _run(_node([MOM], []), _two_market_peers(), fund)
    assert out.effective_date == date(2026, 11, 30)


def test_parity_percentile_with_rank_node_rule_documented() -> None:
    """Same group and same percentile as `rank_in_chain` for a member's stored value.

    The cross-section includes the member; the rank node ranks the candidate against peers with the
    candidate removed. Both use average ranks of ties among peers plus the member, so the numbers
    coincide; the member needs `min_peers` *other* values for a group to qualify in both.
    """
    gb = [1.0, 2.0, 2.0, 5.0, 7.0, None]
    peers = _price(gb, [1.0] * 6)
    out = _run(_node([MOM], []), peers)
    for i, value in enumerate(gb):
        if value is None:
            continue
        ref = rank_in_chain(value, f"g{i}", "mom_12_1", ["GB", POOL_KEY], peers)
        assert _col(out, "mom_12_1")[f"g{i}"] == pytest.approx(ref.percentile)
        assert dict(zip(out.symbols, out.groups["mom_12_1"], strict=True))[f"g{i}"] == ref.peer_set
        others = np.array([v for k, v in enumerate(gb) if v is not None and k != i], dtype=float)
        assert ref.percentile == pytest.approx(percentile_among(value, others))
    # a group of exactly min_peers members holding values (member included) has too few peers
    small = _price([1.0, 2.0, 3.0], [1.0] * 5)
    out = _run(_node([MOM], []), small)
    assert dict(zip(out.symbols, out.groups["mom_12_1"], strict=True))["g0"] == POOL_KEY


def test_memo_key_follows_each_distribution_content_and_date() -> None:
    node = _node([MOM], [])
    peers, fund = _two_market_peers(), _empty_fund()

    def key(p: PeerDistribution, f: PeerDistribution) -> str:
        hashes = {"peers": content_hash(p), "fundamental_peers": content_hash(f)}
        return memo_key(node, hashes, None, node.memo_salt({}))

    base = key(peers, fund)
    assert key(peers, fund) == base
    assert key(peers.model_copy(update={"effective_date": date(2026, 11, 30)}), fund) != base
    assert key(peers, fund.model_copy(update={"effective_date": date(2026, 11, 30)})) != base
    assert key(_price([1.0, 2.0, 3.0, 4.0], [1.0] * 4), fund) != base  # content change


def test_unmeasured_evidence_weight_zero_and_listed() -> None:
    node = _node([MOM, EY], [_ev("mom_12_1", "GB", 0.04), _ev("earnings_yield", "GB", 0.09, "unmeasured")])
    out = _run(node, _two_market_peers())
    assert out.weights_used["GB"]["earnings_yield"] == 0.0 and out.weights_used["GB"]["mom_12_1"] > 0


def test_negative_sign_inverts_unit_score() -> None:
    vals = [float(i) for i in range(6)]
    peers = _price(vals, vals)
    up = _run(_node([MOM], [_ev("mom_12_1", "GB", 0.04)]), peers)
    down_spec = MOM.model_copy(update={"sign": -1})
    down = _run(_node([down_spec], [_ev("mom_12_1", "GB", 0.04)]), peers)
    i = up.symbols.index("g5")
    assert up.percentiles["mom_12_1"][i] == down.percentiles["mom_12_1"][i] == 1.0  # raw percentile unchanged
    up_score, down_score = up.composite[i], down.composite[i]
    assert up_score is not None and down_score is not None and down_score == pytest.approx(-up_score)


def test_fundamental_member_without_region_group_unranked_despite_big_screen_group() -> None:
    members = [f"t{i}" for i in range(6)]
    screen = sector_group_key("Tech", "screen")
    region = sector_group_key("Tech", "Europe")
    fund = _fund({screen: (members, [float(i) for i in range(6)]), region: (members[:5], [float(i) for i in range(5)])})
    out = _run(_node([EY], []), _two_market_peers(), fund)
    groups = dict(zip(out.symbols, out.groups["earnings_yield"], strict=True))
    assert groups["t5"] is None and _col(out, "earnings_yield")["t5"] is None  # in the screen group only
    assert groups["t0"] == region


def _pool_node(pool: float, evidence: list[SignalEvidence] | None = None) -> SignalScoresNode:
    ev = evidence or [_ev("mom_12_1", "GB", 0.025), _ev("mom_12_1", "US", 0.007)]
    blend = BlendSpec(weighting="ic", shrink_to_equal=0.0, max_prior_weight=1.0, pool_markets=pool)
    return _node([MOM], ev, blend=blend)


def test_pool_markets_zero_matches_current_composites() -> None:
    peers = _two_market_peers()
    default = _run(_node([MOM], [_ev("mom_12_1", "GB", 0.025), _ev("mom_12_1", "US", 0.007)]), peers)
    explicit = _run(_pool_node(0.0), peers)
    assert explicit.composite == default.composite
    assert explicit.weights_used == default.weights_used
    assert explicit.weights_used["GB"]["mom_12_1"] == pytest.approx(0.025)
    assert explicit.weights_used["US"]["mom_12_1"] == pytest.approx(0.007)


def test_pool_markets_raises_low_ic_market_weights() -> None:
    out = _run(_pool_node(1.0), _two_market_peers())
    assert out.weights_used["GB"]["mom_12_1"] == pytest.approx(0.016)
    assert out.weights_used["US"]["mom_12_1"] == pytest.approx(0.016)
    half = _run(_pool_node(0.5), _two_market_peers())
    assert half.weights_used["US"]["mom_12_1"] == pytest.approx(0.0115)


def test_pooling_never_admits_a_signal_without_evidence() -> None:
    """A market with no admitted row (absent, unmeasured, outside `markets`) stays at weight 0."""
    ev = [_ev("mom_12_1", "GB", 0.025), _ev("mom_12_1", "US", 0.05, status="unmeasured")]
    out = _run(_pool_node(1.0, ev), _two_market_peers())
    assert out.weights_used["GB"]["mom_12_1"] == pytest.approx(0.025)  # mean of the one admitted market
    assert out.weights_used["US"]["mom_12_1"] == 0.0
    only_gb = _run(_pool_node(1.0, [_ev("mom_12_1", "GB", 0.025)]), _two_market_peers())
    assert only_gb.weights_used["US"]["mom_12_1"] == 0.0


def test_pooling_keeps_prior_status_per_market() -> None:
    """Pooled IC of a prior market is still a prior, so `max_prior_weight` caps it."""
    peers = _two_market_peers()
    ev = [_ev("mom_12_1", "GB", 0.04), _ev("mom_12_1", "US", 0.02, status="prior")]
    blend = BlendSpec(weighting="ic", shrink_to_equal=0.0, max_prior_weight=0.0, pool_markets=1.0)
    out = _run(_node([MOM], ev, blend=blend), peers)
    assert out.weights_used["GB"]["mom_12_1"] == pytest.approx(0.03)
    assert out.weights_used["US"]["mom_12_1"] == 0.0  # prior share capped at 0 in its own market


def test_pool_markets_rejects_out_of_range() -> None:
    with pytest.raises(ValueError):
        BlendSpec(pool_markets=1.5)
