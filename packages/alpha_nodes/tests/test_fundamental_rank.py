"""Fundamental rank nodes (TASK-183): sector@region then sector@screen chain, unranked cases, registration."""

from datetime import date

import pandas as pd
import pytest
from alpha_nodes.metrics import ProfitabilityResult
from alpha_nodes.nodes.fundamental_rank import FUNDAMENTAL_RANK_NODES, FundamentalRank
from alpha_nodes.peers import (
    FUNDAMENTAL_FIELD_SOURCES,
    FUNDAMENTAL_PEER_FIELDS,
    PeerDistribution,
    PeerGroup,
    PeerRankResult,
    sector_group_key,
)
from alpha_nodes.registry import build_registry
from lensgraph.node import NodeContext
from lensgraph.types import CandidateRef

FIELD = "op_margin_mean"
EFFECTIVE = date(2026, 11, 27)
LONDON = pd.DataFrame({"exchange": ["XLON"], "sector": ["Industrials"], "industry": ["Machinery"]})
CTX = NodeContext(run_id="r", candidate=CandidateRef(id="ME"))
EUROPE_KEY = sector_group_key("Industrials", "Europe")
SCREEN_KEY = sector_group_key("Industrials", "screen")


def group(key: str, n: int, symbols: list[str] | None = None) -> PeerGroup:
    """A group of `n` peers whose `FIELD` values are 0..n-1."""
    syms = symbols or [f"{key}{i:03d}" for i in range(n)]
    return PeerGroup(key=key, symbols=syms, values={FIELD: [float(i) for i in range(n)]})


def dist(*groups: PeerGroup) -> PeerDistribution:
    """A fundamentals distribution of the given groups."""
    return PeerDistribution(
        effective_date=EFFECTIVE, screen="test", min_peers=30,
        groups={g.key: g for g in groups}, fields=[FIELD], grouping="sector_region",
    )  # fmt: skip


def metric(value: float | None = 0.5, last: date | None = date(2026, 6, 30), **kw: object) -> ProfitabilityResult:
    """A profitability result carrying `value` as `op_margin_mean`."""
    base: dict[str, object] = {
        "periods": 3, "first_period_end": date(2024, 6, 30), "last_period_end": last,
        "suspect_periods": 0, "currency": "GBP", "roe_mean": None, "roe_min": None, "roe_std": None,
        "op_margin_mean": value, "op_margin_std": None, "net_income_cv": None, "loss_years": None,
    }  # fmt: skip
    return ProfitabilityResult(**{**base, **kw})  # type: ignore[arg-type]


def rank(m: ProfitabilityResult, peers: PeerDistribution, profile: pd.DataFrame = LONDON) -> PeerRankResult:
    """Run the op_margin_mean rank node."""
    node = next(n for n in FUNDAMENTAL_RANK_NODES if n.field == FIELD)
    return node().run(CTX, m, peers, profile)


def test_percentile_and_quartile() -> None:
    r = rank(metric(39.5), dist(group(EUROPE_KEY, 40)))
    assert (r.field, r.percentile, r.quartile, r.peer_count, r.peer_set, r.fallback) == (
        FIELD, 1.0, 4, 40, EUROPE_KEY, False,
    )  # fmt: skip
    assert r.note is None


def test_value_is_the_candidates_calc_output() -> None:
    syms = ["ME"] + [f"P{i:03d}" for i in range(40)]
    g = PeerGroup(key=EUROPE_KEY, symbols=sorted(syms), values={FIELD: [float(i) for i in range(41)]})
    r = rank(metric(9.5), dist(g))
    assert r.peer_count == 40  # the 41-value group minus the candidate's own entry
    assert r.percentile == pytest.approx(9 / 40)  # peers 0..40 less value 0 (ME sorts first): 9 below 9.5


def test_screen_wide_fallback_below_min_peers() -> None:
    peers = dist(group(sector_group_key("Utilities", "Europe"), 12), group(sector_group_key("Utilities", "screen"), 35))
    profile = pd.DataFrame({"exchange": ["XLON"], "sector": ["Utilities"], "industry": ["Electric"]})
    r = rank(metric(), peers, profile)
    assert (r.peer_set, r.fallback, r.peer_count) == ("Utilities@screen", True, 35)
    assert r.note == "Utilities@Europe has 12 peers, below 30"


def test_no_screen_wide_group_gives_none() -> None:
    r = rank(metric(), dist(group(EUROPE_KEY, 12)))
    assert (r.percentile, r.peer_set) == (None, "none")
    assert r.note == f"{EUROPE_KEY} has 12 peers, below 30"


def test_financial_candidate_not_ranked() -> None:
    profile = pd.DataFrame({"exchange": ["XLON"], "sector": ["Financials"], "industry": ["Banks"]})
    r = rank(metric(), dist(group(EUROPE_KEY, 40)), profile)
    assert r.percentile is None and r.peer_set == "none" and r.note == "financial industry Banks: not ranked"


def test_stale_candidate_not_ranked() -> None:
    r = rank(metric(last=date(2025, 4, 30)), dist(group(EUROPE_KEY, 40)))  # 18+ months before 2026-11-27
    assert r.percentile is None and r.note == "latest period older than 18 months"
    assert rank(metric(last=None), dist(group(EUROPE_KEY, 40))).note == "latest period older than 18 months"


def test_none_value_note_carries_field_note() -> None:
    peers = dist(group(EUROPE_KEY, 40))
    assert rank(metric(None), peers).note == "no value"
    r = rank(metric(None, field_notes={FIELD: "no operating income"}), peers)
    assert r.percentile is None and r.note == "no value: no operating income"


def test_no_sector_note() -> None:
    profile = pd.DataFrame({"exchange": ["XLON"], "sector": [None], "industry": [None]})
    assert rank(metric(), dist(group(EUROPE_KEY, 40)), profile).note == "no sector"


def test_unknown_region_note() -> None:
    profile = pd.DataFrame({"exchange": ["ZZZZ"], "sector": ["Industrials"], "industry": ["Machinery"]})
    assert rank(metric(), dist(group(EUROPE_KEY, 40)), profile).note == "region unknown for exchange ZZZZ"


def test_ten_nodes_registered() -> None:
    registry = build_registry()
    assert [n.field for n in FUNDAMENTAL_RANK_NODES] == list(FUNDAMENTAL_PEER_FIELDS)
    for field in FUNDAMENTAL_PEER_FIELDS:
        node = registry.get(f"{field}_rank")
        assert issubclass(node, FundamentalRank) and node.field == field and node.memoize is False
        assert node.inputs == {
            "metric": FUNDAMENTAL_FIELD_SOURCES[field], "peers": "fundamental_peer_distribution", "profile": "profile",
        }  # fmt: skip
        assert node.output is PeerRankResult


def test_rank_carries_no_dates_or_names() -> None:
    r = rank(metric(39.5), dist(group(EUROPE_KEY, 40)))
    assert set(PeerRankResult.model_fields) == {"field", "percentile", "quartile", "peer_count", "peer_set", "fallback", "note"}
    text = r.model_dump_json()
    for leak in ("2026", "ME", "XLON", "Machinery"):
        assert leak not in text
