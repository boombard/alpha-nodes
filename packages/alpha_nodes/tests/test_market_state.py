"""`market_state` node (TASK-173): index returns, vols, trend, crash conditions, group choice."""

from datetime import date

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.nodes.market_state import MarketState
from alpha_nodes.peers import POOL_KEY, MarketStateResult, PeerDistribution, PeerGroup
from alpha_nodes.registry import build_registry
from lensgraph.node import NodeContext

CTX = NodeContext(run_id="r", candidate=None)
LONDON = pd.DataFrame({"exchange": ["XLON"]})


def levels_from(log_rets: np.ndarray) -> list[float]:
    """Index levels starting at 1.0 from daily log returns."""
    return [float(v) for v in np.exp(np.concatenate([[0.0], np.cumsum(log_rets)]))]


def zigzag(n: int, drift: float, amp: float) -> np.ndarray:
    """`n` log returns alternating `drift +- amp` (sample std is about `amp`)."""
    return drift + amp * np.where(np.arange(n) % 2 == 0, 1.0, -1.0)


def group(key: str, levels: list[float], n_symbols: int = 3, count: int = 3) -> PeerGroup:
    """A group with `n_symbols` symbols and the given index levels, `count` members on each date."""
    dates = [d.date() for d in pd.bdate_range("2020-01-01", periods=len(levels))]
    return PeerGroup(
        key=key,
        symbols=[f"{key}{i}" for i in range(n_symbols)],
        values={"mom_12_1": [0.1] * n_symbols},
        index_dates=dates,
        index_levels=levels,
        index_counts=[count] * len(levels),
    )


def dist(*groups: PeerGroup, min_peers: int = 2) -> PeerDistribution:
    """A distribution of the given groups."""
    return PeerDistribution(
        effective_date=date(2026, 11, 27), screen="t", min_peers=min_peers,
        groups={g.key: g for g in groups}, fields=["mom_12_1"], grouping="listing_country",
    )  # fmt: skip


def run(peers: PeerDistribution, profile: pd.DataFrame = LONDON) -> MarketStateResult:
    """Run the node on a distribution and profile."""
    return MarketState().run(CTX, peers, profile)


def test_returns_and_vols_hand_computed() -> None:
    rets = zigzag(800, 0.0004, 0.01)
    levels = levels_from(rets)
    r = run(dist(group("GB", levels)))
    assert r.peer_set == "GB" and r.constituents == 3
    assert r.market_return_12m == pytest.approx(levels[-1] / levels[-253] - 1)
    assert r.market_return_12m == pytest.approx(np.exp(rets[-252:].sum()) - 1)
    assert r.market_return_24m == pytest.approx(np.exp(rets[-504:].sum()) - 1)
    assert r.market_vol_126 == pytest.approx(np.std(rets[-126:], ddof=1) * np.sqrt(252))
    assert r.market_vol_756 == pytest.approx(np.std(rets[-756:], ddof=1) * np.sqrt(252))
    ma200 = np.mean(levels[-200:])
    assert r.market_pct_above_ma == pytest.approx(levels[-1] / ma200 - 1)


def test_pct_above_ma() -> None:
    levels = [1.0] * 199 + [2.0]  # 200 levels: mean 1.005, last 2.0
    r = run(dist(group("GB", levels)))
    assert r.market_pct_above_ma == pytest.approx(2.0 / 1.005 - 1)
    assert r.market_return_12m is None and r.market_vol_756 is None  # too short
    assert run(dist(group("GB", levels[1:]))).market_pct_above_ma is None  # 199 levels


def test_crash_conditions_true_after_fall_with_high_vol() -> None:
    calm = zigzag(674, -0.0003, 0.004)
    wild = zigzag(126, -0.002, 0.03)
    r = run(dist(group("GB", levels_from(np.concatenate([calm, wild])))))
    assert r.market_return_24m is not None and r.market_return_24m < 0
    assert r.market_vol_126 is not None and r.market_vol_756 is not None
    assert r.market_vol_126 > r.market_vol_756
    assert r.crash_conditions is True


def test_crash_conditions_false_when_calm_or_rising() -> None:
    r = run(dist(group("GB", levels_from(zigzag(800, 0.001, 0.005)))))
    assert r.crash_conditions is False


def test_crash_conditions_none_when_short() -> None:
    r = run(dist(group("GB", levels_from(zigzag(600, -0.001, 0.01)))))  # 24m and 756-vol need more
    assert r.market_return_24m is not None and r.market_vol_756 is None
    assert r.crash_conditions is None


def test_pool_group_when_country_small() -> None:
    gb = group("GB", levels_from(zigzag(300, 0.0, 0.01)), n_symbols=1)
    pool = group(POOL_KEY, levels_from(zigzag(300, 0.001, 0.01)), n_symbols=5, count=4)
    r = run(dist(gb, pool, min_peers=2))
    assert r.peer_set == POOL_KEY and r.constituents == 4
    big = group("GB", gb.index_levels, n_symbols=2)
    assert run(dist(big, pool, min_peers=2)).peer_set == "GB"


def test_outside_screen_all_none() -> None:
    pool = group(POOL_KEY, levels_from(zigzag(300, 0.0, 0.01)))
    for profile in (
        LONDON,
        pd.DataFrame({"exchange": ["ZZZZ"]}),
    ):  # country not in screen / unknown
        r = run(dist(pool), profile)
        assert r.peer_set == "none" and r.constituents == 0
        assert set(r.model_dump(exclude={"peer_set", "constituents"}).values()) == {None}


def test_result_has_no_dates() -> None:
    r = run(dist(group("GB", levels_from(zigzag(800, 0.0, 0.01)))))
    assert set(MarketStateResult.model_fields) == {
        "peer_set", "constituents", "market_return_12m", "market_return_24m", "market_vol_126",
        "market_vol_756", "market_pct_above_ma", "crash_conditions",
    }  # fmt: skip
    assert not any(isinstance(v, date) for v in r.model_dump().values())


def test_registered() -> None:
    assert build_registry().get("market_state") is MarketState
