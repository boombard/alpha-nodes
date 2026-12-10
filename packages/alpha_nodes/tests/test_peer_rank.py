"""Peer-rank nodes (TASK-169): the rank rule, pool fallback, chains and the risk profile."""

from collections.abc import Sequence
from datetime import date

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.nodes.peer_rank import (
    DrawdownRank,
    MomentumRank,
    PeerRank,
    RiskProfile,
    VolatilityRank,
    rank_in_chain,
)
from alpha_nodes.peers import POOL_KEY, PeerDistribution, PeerGroup, PeerRankResult
from alpha_nodes.price_fields import field_value
from alpha_nodes.registry import build_registry
from alpha_nodes.series import total_return
from lensgraph.node import NodeContext

FIELD = "mom_12_1"


def group(
    key: str, values: Sequence[float | None], symbols: list[str] | None = None, field: str = FIELD
) -> PeerGroup:
    """A group whose `field` holds `values`; symbols default to `<key>0, <key>1, ...` (kept sorted)."""
    syms = symbols or [f"{key}{i:03d}" for i in range(len(values))]
    return PeerGroup(key=key, symbols=syms, values={field: list(values)})


def dist(*groups: PeerGroup, min_peers: int = 30) -> PeerDistribution:
    """A `PeerDistribution` of the given groups."""
    return PeerDistribution(
        effective_date=date(2026, 11, 27),
        screen="test",
        min_peers=min_peers,
        groups={g.key: g for g in groups},
        fields=list(next(iter(groups)).values),
        grouping="listing_country",
    )


def test_percentile_and_quartile() -> None:
    peers = dist(group("GB", [float(i) for i in range(40)]))
    r = rank_in_chain(39.5, "ME", FIELD, ["GB"], peers)  # above all 40 peers
    assert (r.percentile, r.quartile, r.peer_count, r.peer_set, r.fallback) == (
        1.0,
        4,
        40,
        "GB",
        False,
    )
    r = rank_in_chain(9.5, "ME", FIELD, ["GB"], peers)  # 10 peers below, 30 above: rank 11 of 41
    assert r.percentile == pytest.approx(10 / 40) and r.quartile == 2 and r.note is None
    r = rank_in_chain(-1.0, "ME", FIELD, ["GB"], peers)
    assert (r.percentile, r.quartile) == (0.0, 1)


def test_candidate_not_double_counted() -> None:
    values = [float(i) for i in range(40)]
    g = group("GB", values)
    r = rank_in_chain(5.0, g.symbols[5], FIELD, ["GB"], dist(g))  # the candidate is member 5
    assert r.peer_count == 39
    lab = (
        np.argsort(np.argsort(values))[5] / 39
    )  # lab rule over all 40 members: (rank - 1) / (n - 1)
    assert r.percentile == pytest.approx(lab)


def test_pool_fallback_below_min_peers() -> None:
    peers = dist(group("GB", [1.0] * 10), group(POOL_KEY, [float(i) for i in range(50)]))
    r = rank_in_chain(25.5, "ME", FIELD, ["GB", POOL_KEY], peers)
    assert (r.peer_set, r.fallback, r.peer_count) == (POOL_KEY, True, 50)
    assert r.note == "GB has 10 peers, below 30"
    assert r.percentile == pytest.approx(26 / 50)


def test_none_values_do_not_count_as_peers() -> None:
    peers = dist(
        group("GB", [None] * 20 + [float(i) for i in range(20)]),
        group(POOL_KEY, [float(i) for i in range(60)]),
    )
    r = rank_in_chain(1.0, "ME", FIELD, ["GB", POOL_KEY], peers)
    assert r.peer_set == POOL_KEY and r.note == "GB has 20 peers, below 30"


def test_pool_also_too_small_gives_none() -> None:
    peers = dist(group("GB", [1.0] * 10), group(POOL_KEY, [1.0] * 20))
    r = rank_in_chain(1.0, "ME", FIELD, ["GB", POOL_KEY], peers)
    assert (r.percentile, r.quartile, r.peer_set, r.peer_count) == (None, None, "none", 0)
    assert r.note == "GB has 10 peers, below 30; pool has 20 peers, below 30"
    assert r.fallback is True
    one = rank_in_chain(1.0, "ME", FIELD, ["GB"], dist(group("GB", [1.0] * 10)))
    assert one.percentile is None and one.fallback is False  # no fallback was attempted


def test_country_outside_screen() -> None:
    peers = dist(group(POOL_KEY, [float(i) for i in range(50)]))
    r = rank_in_chain(1.0, "ME", FIELD, ["JP", POOL_KEY], peers, group_label="listing country")
    assert (r.percentile, r.peer_set, r.fallback) == (None, "none", False)
    assert r.note == "listing country JP not in peer screen"


def test_short_history_note() -> None:
    peers = dist(group("GB", [float(i) for i in range(40)]))
    r = rank_in_chain(None, "ME", FIELD, ["GB"], peers)
    assert r.percentile is None and r.quartile is None and r.note == "no value: short history"


def test_rank_in_chain_three_keys() -> None:
    peers = dist(
        group("A", [1.0] * 5), group("B", [2.0] * 29), group("C", [float(i) for i in range(35)]),
        group(POOL_KEY, [0.0] * 99),
    )  # fmt: skip
    r = rank_in_chain(17.0, "ME", FIELD, ["A", "B", "C", POOL_KEY], peers)
    assert (r.peer_set, r.fallback, r.peer_count) == ("C", True, 35)
    assert r.note == "A has 5 peers, below 30; B has 29 peers, below 30"


def test_unknown_field_raises() -> None:
    peers = dist(group("GB", [1.0] * 40))
    with pytest.raises(ValueError, match="rev_1m"):
        rank_in_chain(1.0, "ME", "rev_1m", ["GB"], peers)


# --- the nodes ---


def walk_tr(n: int = 800, seed: int = 3) -> pd.DataFrame:
    """A total-return frame of a seeded random walk ending 2026-11-27."""
    days = pd.bdate_range(end="2026-11-27", periods=n)
    closes = 100.0 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0.0003, 0.01, n)))
    return total_return(
        pd.DataFrame(
            {"date": days, "close": closes, "dividends": 0.0, "currency": "GBP", "quality": "ok"}
        )
    )


CTX = NodeContext(run_id="r", candidate=None)
LONDON = pd.DataFrame({"exchange": ["XLON"]})


def around(field: str, tr: pd.DataFrame, n: int = 40) -> list[float | None]:
    """`n` values spread evenly below and above the candidate's own `field` value."""
    v = field_value(field, tr)  # type: ignore[arg-type]
    assert v is not None
    return [v + (i - n / 2 + 0.5) * 0.01 for i in range(n)]


def test_node_ranks_in_listing_country() -> None:
    tr = walk_tr()
    peers = dist(group("GB", around(FIELD, tr)), group(POOL_KEY, [0.0] * 99))
    r = MomentumRank().run(CTX, tr, peers, LONDON)
    assert (r.field, r.peer_set, r.peer_count, r.fallback) == (FIELD, "GB", 40, False)
    assert r.percentile == pytest.approx(0.5) and r.quartile == 3


def test_node_truncates_at_effective_date() -> None:
    tr = walk_tr()
    later = tr.copy()  # bars after the effective date must not change the value
    extra = later.iloc[[-1]].assign(date=pd.Timestamp("2026-12-30"), tr_index=1e6)
    later = pd.concat([later, extra], ignore_index=True)
    peers = dist(group("GB", around(FIELD, tr)))
    assert MomentumRank().run(CTX, later, peers, LONDON) == MomentumRank().run(
        CTX, tr, peers, LONDON
    )


def test_node_country_outside_screen_and_unknown_exchange() -> None:
    tr = walk_tr()
    peers = dist(group("DE", around(FIELD, tr)))
    r = MomentumRank().run(CTX, tr, peers, LONDON)
    assert r.percentile is None and r.note == "listing country GB not in peer screen"
    r = MomentumRank().run(CTX, tr, peers, pd.DataFrame({"exchange": ["ZZZZ"]}))
    assert r.percentile is None and r.note is not None and "ZZZZ" in r.note


def test_node_short_history() -> None:
    peers = dist(group("GB", [float(i) for i in range(40)]))
    r = MomentumRank().run(CTX, walk_tr(100), peers, LONDON)
    assert r.percentile is None and r.note == "no value: short history"


def test_registered_rank_nodes() -> None:
    registry = build_registry()
    names = {
        "momentum_rank": "mom_12_1", "momentum_6_1_rank": "mom_6_1", "reversal_1m_rank": "rev_1m",
        "season_1y_rank": "season_1y", "volatility_rank": "vol_252", "drawdown_rank": "max_dd_756",
    }  # fmt: skip
    for name, field in names.items():
        node = registry.get(name)
        assert issubclass(node, PeerRank) and node.field == field and node.memoize is False
    assert registry.get("risk_profile") is RiskProfile


# --- risk profile ---


def rank(
    pct: float | None, field: str = "vol_252", set_: str = "GB", fallback: bool = False
) -> PeerRankResult:
    return PeerRankResult(
        field=field, percentile=pct, quartile=None if pct is None else 4, peer_count=40 if pct is not None else 0,
        peer_set=set_ if pct is not None else "none", fallback=fallback,
    )  # fmt: skip


def test_risk_profile_directions() -> None:
    """A high volatility percentile and a low drawdown percentile (deep fall) both mean high risk."""
    r = RiskProfile().run(CTX, rank(0.9), rank(0.1, "max_dd_756"))
    assert (r.volatility_pct, r.drawdown_pct, r.level) == (0.9, pytest.approx(0.9), "high")
    r = RiskProfile().run(CTX, rank(0.1), rank(0.9, "max_dd_756"))  # calm, shallow
    assert (r.volatility_pct, r.drawdown_pct, r.level) == (0.1, pytest.approx(0.1), "low")
    r = RiskProfile().run(CTX, rank(0.1), rank(0.5, "max_dd_756"))  # the larger of the two decides
    assert r.level == "mid"


def test_risk_profile_tercile_edges() -> None:
    def level(vol: float) -> str | None:
        return RiskProfile().run(CTX, rank(vol), rank(None, "max_dd_756")).level

    assert (level(0.3), level(1 / 3), level(2 / 3), level(0.7)) == ("low", "mid", "mid", "high")


def test_risk_profile_uses_the_available_side() -> None:
    r = RiskProfile().run(CTX, rank(None), rank(0.2, "max_dd_756", "pool", True))
    assert (r.volatility_pct, r.drawdown_pct, r.level) == (None, pytest.approx(0.8), "high")
    assert (r.peer_set, r.fallback, r.peer_count) == ("pool", True, 40)


def test_risk_profile_level_none_when_both_none() -> None:
    r = RiskProfile().run(CTX, rank(None), rank(None, "max_dd_756"))
    assert (r.volatility_pct, r.drawdown_pct, r.level, r.peer_count, r.peer_set) == (
        None,
        None,
        None,
        0,
        "none",
    )


def test_volatility_and_drawdown_ranks_use_their_fields() -> None:
    tr = walk_tr()
    for node, field in ((VolatilityRank(), "vol_252"), (DrawdownRank(), "max_dd_756")):
        peers = dist(group("GB", around(field, tr), field=field))
        assert node.run(CTX, tr, peers, LONDON).field == field
