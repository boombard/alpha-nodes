"""Ranked price_behaviour lens: quartile stance, claim text, abstention, data-quality flag, config screens."""

from datetime import date
from pathlib import Path
from typing import Any

import pytest
import yaml
from alpha_nodes.lenses.price_behaviour import PriceBehaviour, ordinal
from alpha_nodes.metrics import MomentumResult
from alpha_nodes.peers import PeerRankResult, RiskProfileResult
from alpha_nodes.universe import ListingScreen
from lensgraph.charts import LineChart
from lensgraph.node import NodeContext
from lensgraph.types import Absent
from lensgraph.verdict import LensVerdict

START, END = date(2025, 1, 2), date(2026, 1, 2)
RUNS = Path(__file__).resolve().parents[3] / "runs"


def make_rank(
    percentile: float | None = 0.81,
    quartile: int | None = 4,
    peer_count: int = 212,
    peer_set: str = "GB",
    fallback: bool = False,
    note: str | None = None,
) -> PeerRankResult:
    """A hand-built `momentum_rank` result."""
    return PeerRankResult(
        field="mom_12_1", percentile=percentile, quartile=quartile, peer_count=peer_count,
        peer_set=peer_set, fallback=fallback, note=note,
    )  # fmt: skip


def make_momentum(total_return: float | None = 0.2, suspect: int = 0) -> MomentumResult:
    """A `momentum` result with `suspect` suspect bars."""
    return MomentumResult(
        total_return=total_return,
        bars=300,
        start=START,
        end=END,
        suspect_bars=suspect,
        currency="GBP",
    )


@pytest.fixture
def chart() -> LineChart:
    return LineChart(title="Price", x=[START, END], series={"tr_index": [1.0, 2.0]})


async def run_lens(lens: PriceBehaviour | None = None, **overrides: Any) -> LensVerdict:
    """Run the lens on a Q4 rank and a momentum result unless `overrides` replace them."""
    inputs: dict[str, Any] = {
        "momentum_rank": make_rank(),
        "momentum": make_momentum(),
        "price_chart": Absent(reason="not built"),
        "risk_profile": Absent(reason="not built"),
    }
    inputs.update(overrides)
    lens = lens or PriceBehaviour()
    lens.bind_upstream(
        {n: type(v) for n, v in inputs.items() if not isinstance(v, Absent | LineChart)}
    )
    return await lens.run(NodeContext(run_id="r", candidate=None), **inputs)


@pytest.mark.parametrize(("quartile", "stance"), [(1, -1), (2, 0), (3, 0), (4, 1)])
async def test_quartile_to_stance(quartile, stance):
    v = await run_lens(momentum_rank=make_rank(quartile / 4 - 0.1, quartile))
    assert v.stance == stance


@pytest.mark.parametrize("quartile", [1, 2, 3, 4])
async def test_conviction_always_low(quartile):
    v = await run_lens(momentum_rank=make_rank(quartile / 4 - 0.1, quartile))
    assert v.conviction == "low"


async def test_claim_text():
    v = await run_lens()
    (claim,) = v.claims
    assert claim.text == "12-1 momentum: 81st percentile (Q4) of 212 GB peers"
    assert set(claim.cites) == {
        "momentum_rank.quartile",
        "momentum_rank.percentile",
        "momentum_rank.peer_count",
        "momentum_rank.peer_set",
        "momentum.total_return",
    }


async def test_claim_cites_price_chart_when_present(chart):
    v = await run_lens(price_chart=chart)
    assert "price_chart" in v.claims[0].cites


async def test_claim_mentions_pool_fallback():
    v = await run_lens(momentum_rank=make_rank(0.5, 3, 80, "pool", fallback=True))
    assert v.claims[0].text == "12-1 momentum: 50th percentile (Q3) of 80 pool peers, pool fallback"


async def test_abstains_with_rank_note():
    rank = make_rank(None, None, 0, "none", note="GB has 12 peers, below 30")
    v = await run_lens(momentum_rank=rank)
    assert v.status == "abstained"
    assert v.error == "GB has 12 peers, below 30"


async def test_data_quality_flag_kept():
    v = await run_lens(momentum=make_momentum(suspect=2))
    (flag,) = v.flags
    assert (flag.severity, flag.code, flag.cites) == (
        "warn",
        "data_quality",
        ["momentum.suspect_bars"],
    )
    assert "2" in flag.text


async def test_no_flag_without_suspect_bars():
    assert (await run_lens()).flags == []


async def test_risk_profile_is_optional_evidence():
    risk = RiskProfileResult(
        volatility_pct=0.2,
        drawdown_pct=0.3,
        level="low",
        peer_count=212,
        peer_set="GB",
        fallback=False,
    )
    with_risk = await run_lens(risk_profile=risk)
    assert (with_risk.stance, with_risk.score) == (
        (await run_lens()).stance,
        (await run_lens()).score,
    )


def test_inputs_are_rank_and_evidence_only():
    assert set(PriceBehaviour.all_inputs().values()) == {
        "momentum_rank",
        "momentum",
        "price_chart",
        "risk_profile",
    }
    assert PriceBehaviour.input_weights == {"price_chart": 0.0, "risk_profile": 0.0}


@pytest.mark.parametrize(
    ("n", "text"),
    [(1, "1st"), (2, "2nd"), (3, "3rd"), (11, "11th"), (22, "22nd"), (81, "81st"), (100, "100th")],
)
def test_ordinal(n, text):
    assert ordinal(n) == text


def _campaign_configs() -> list[Path]:
    return [p for p in sorted(RUNS.glob("*.yaml")) if "campaign" in yaml.safe_load(p.read_text())]


def _price_behaviour_configs() -> list[Path]:
    return [p for p in sorted(RUNS.glob("*.yaml")) if _runs_lens(p)]


def _runs_lens(path: Path) -> bool:
    doc = yaml.safe_load(path.read_text())
    stages = doc.get("campaign", {}).get("stages", [])
    lenses = list(doc.get("panel", {}).get("lenses", [])) + [
        x for s in stages for x in s.get("lenses", [])
    ]
    return "price_behaviour" in lenses


@pytest.mark.parametrize("path", _campaign_configs(), ids=lambda p: p.name)
def test_configs_share_population_screen(path):
    doc = yaml.safe_load(path.read_text())
    if not _runs_lens(path):
        pytest.skip("campaign does not run price_behaviour")
    screen = doc["nodes"]["peer_distribution"]["screen"]
    assert screen == doc["campaign"]["population"]["params"]


@pytest.mark.parametrize("path", _price_behaviour_configs(), ids=lambda p: p.name)
def test_price_behaviour_configs_set_a_screen(path):
    screen = yaml.safe_load(path.read_text())["nodes"]["peer_distribution"]["screen"]
    parsed = ListingScreen.model_validate(
        screen
    )  # YAML reads 3.0e8 as a string; pydantic coerces it
    assert parsed.countries and parsed.min_mcap_usd > 0 and parsed.min_adv_usd > 0
