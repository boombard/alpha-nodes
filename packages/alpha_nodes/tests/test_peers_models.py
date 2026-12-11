"""Contract tests for the peer-ranking result models (TASK-166)."""

from datetime import date, datetime

import pytest
from alpha_nodes.evaluation.signals import SIGNALS
from alpha_nodes.peers import (
    FUNDAMENTAL_FIELD_SOURCES,
    FUNDAMENTAL_PEER_FIELDS,
    PEER_FIELDS,
    MarketStateResult,
    PeerDistribution,
    PeerGroup,
    PeerRankResult,
    RiskProfileResult,
    period_older_than,
    sector_group_key,
)
from alpha_nodes.registry import build_registry
from pydantic import ValidationError


def group(**over: object) -> PeerGroup:
    """A valid two-symbol group; `over` replaces fields."""
    base: dict[str, object] = {
        "key": "GB",
        "symbols": ["AAA", "BBB"],
        "values": {"mom_12_1": [0.1, None]},
        "index_dates": [date(2024, 1, 2), date(2024, 1, 3)],
        "index_levels": [1.0, 1.01],
    }
    return PeerGroup(**(base | over))  # type: ignore[arg-type]


def test_peer_group_index_is_optional() -> None:
    g = group(index_dates=[], index_levels=[])
    assert g.index_dates == [] and g.index_levels == []
    bare = PeerGroup(key="DE", symbols=["A"], values={"anything": [1.0]})
    assert bare.index_dates == [] and bare.index_levels == []


def test_values_and_field_keyed_by_any_name() -> None:
    assert group(values={"pe_ratio": [1.0, 2.0]}).values["pe_ratio"] == [1.0, 2.0]
    r = PeerRankResult(field="pe_ratio", percentile=0.5, quartile=2, peer_count=40, peer_set="GB", fallback=False)
    assert r.field == "pe_ratio"


def test_distribution_carries_fields_and_grouping() -> None:
    d = PeerDistribution(
        effective_date=date(2024, 1, 3), screen="GB", min_peers=30,
        groups={"GB": group()}, fields=["mom_12_1"], grouping="listing_country",
    )  # fmt: skip
    assert d.fields == ["mom_12_1"] and d.grouping == "listing_country"


def test_peer_group_lengths_checked() -> None:
    group()
    with pytest.raises(ValidationError):
        group(values={"mom_12_1": [0.1]})
    with pytest.raises(ValidationError):
        group(index_levels=[1.0])


def test_rank_result_has_no_dates() -> None:
    for model in (PeerRankResult, RiskProfileResult, MarketStateResult):
        for name, info in model.model_fields.items():
            assert "symbol" not in name and "name" not in name.replace("field", "")
            assert info.annotation not in (date, datetime), f"{model.__name__}.{name}"


def test_peer_fields_match_lab_signals() -> None:
    assert set(PEER_FIELDS) <= set(SIGNALS)
    assert PEER_FIELDS == ("mom_12_1", "mom_6_1", "rev_1m", "season_1y", "vol_252", "max_dd_756")


@pytest.mark.parametrize("q", [0, 5])
def test_quartile_range(q: int) -> None:
    with pytest.raises(ValidationError):
        PeerRankResult(field="mom_12_1", percentile=0.5, quartile=q, peer_count=40, peer_set="GB", fallback=False)


def test_quartile_accepts_range() -> None:
    r = PeerRankResult(field="mom_12_1", percentile=0.9, quartile=4, peer_count=40, peer_set="GB", fallback=False)
    assert r.quartile == 4


def test_percentile_range() -> None:
    with pytest.raises(ValidationError):
        PeerRankResult(field="mom_12_1", percentile=1.5, quartile=4, peer_count=40, peer_set="GB", fallback=False)


def test_level_literal() -> None:
    ok = {"volatility_pct": 0.5, "drawdown_pct": 0.5, "peer_count": 40, "peer_set": "GB", "fallback": False}
    assert RiskProfileResult(level="mid", **ok).level == "mid"
    assert RiskProfileResult(level=None, **ok).level is None
    with pytest.raises(ValidationError):
        RiskProfileResult(level="medium", **ok)  # type: ignore[arg-type]


def test_index_counts_default_empty_and_length_checked() -> None:
    assert group().index_counts == []
    assert group(index_counts=[1, 2]).index_counts == [1, 2]
    with pytest.raises(ValidationError):
        group(index_counts=[1])


def test_fundamental_field_sources_name_real_fields() -> None:
    registry = build_registry()
    for field, node_name in FUNDAMENTAL_FIELD_SOURCES.items():
        assert field in registry.get(node_name).output.model_fields, (field, node_name)


def test_fundamental_fields_and_sources_agree() -> None:
    assert tuple(FUNDAMENTAL_FIELD_SOURCES) == FUNDAMENTAL_PEER_FIELDS
    assert len(FUNDAMENTAL_PEER_FIELDS) == 10


def test_sector_group_key() -> None:
    assert sector_group_key("Utilities", "Europe") == "Utilities@Europe"


def test_period_older_than() -> None:
    end = date(2025, 3, 31)
    assert period_older_than(end, date(2026, 10, 1), 18)
    assert not period_older_than(end, date(2026, 9, 30), 18)


def test_peer_rank_result_accepts_fundamental_field() -> None:
    r = PeerRankResult(
        field="op_margin_mean", percentile=0.4, quartile=2, peer_count=35, peer_set="Industrials@Europe", fallback=False
    )
    assert r.peer_set == "Industrials@Europe"
