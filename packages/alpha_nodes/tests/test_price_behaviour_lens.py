"""price_behaviour lens: scoring, claims, data-quality flag and run-time overrides."""

from datetime import date
from typing import Any

import pytest
from alpha_nodes.lenses.price_behaviour import PriceBehaviour
from alpha_nodes.metrics import DrawdownResult, MomentumResult, VolatilityResult
from lensgraph.charts import LineChart
from lensgraph.deterministic import LinearScorer
from lensgraph.node import NodeContext
from lensgraph.types import Absent
from lensgraph.verdict import LensVerdict

START, END = date(2025, 1, 2), date(2026, 1, 2)


def _window(suspect: int = 0) -> dict[str, Any]:
    return {"bars": 300, "start": START, "end": END, "suspect_bars": suspect, "currency": "GBP"}


def make_inputs(
    momentum: float | None = 0.1,
    vol: float | None = 0.30,
    dd: float | None = -0.375,
    suspect: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Result models for the three calc inputs; `suspect` maps input name -> suspect bars."""
    s = suspect or {}
    return {
        "momentum": MomentumResult(total_return=momentum, **_window(s.get("momentum", 0))),
        "volatility": VolatilityResult(annualised=vol, **_window(s.get("volatility", 0))),
        "drawdown": DrawdownResult(
            max_drawdown=dd, peak_date=None, trough_date=None, **_window(s.get("drawdown", 0))
        ),
    }


@pytest.fixture
def chart() -> LineChart:
    return LineChart(title="Price", x=[START, END], series={"tr_index": [1.0, 2.0]})


async def run_lens(lens: PriceBehaviour | None = None, **inputs: Any) -> LensVerdict:
    inputs.setdefault("price_chart", Absent(reason="not built"))
    lens = lens or PriceBehaviour()
    lens.bind_upstream({n: type(v) for n, v in inputs.items() if not isinstance(v, Absent | LineChart)})
    return await lens.run(NodeContext(run_id="r", candidate=None), **inputs)


async def test_strong_uptrend_is_strongly_bullish():
    v = await run_lens(**make_inputs(0.5, vol=0.15, dd=-0.10))
    assert v.stance == 2
    assert set(v.components) == {"momentum", "volatility", "drawdown"}


async def test_crash_is_strongly_bearish():
    v = await run_lens(**make_inputs(-0.4, vol=0.6, dd=-0.7))
    assert v.stance == -2  # momentum -0.4 is below the band floor


async def test_middling_stock_is_neutral():
    v = await run_lens(**make_inputs(0.1, vol=0.30, dd=-0.375))
    assert v.score == pytest.approx(0.0)
    assert v.stance == 0


async def test_missing_momentum_abstains_despite_evidence():
    v = await run_lens(**make_inputs(momentum=None, vol=0.2))
    assert v.status == "abstained"


async def test_all_values_none_abstains():
    v = await run_lens(**make_inputs(None, None, None))
    assert v.status == "abstained"


async def test_suspect_bars_raise_data_quality_flag():
    v = await run_lens(**make_inputs(suspect={"momentum": 2, "drawdown": 1}))
    (flag,) = v.flags
    assert (flag.severity, flag.code) == ("warn", "data_quality")
    assert flag.cites == ["momentum.suspect_bars", "drawdown.suspect_bars"]
    assert "momentum" in flag.text and "2" in flag.text


async def test_no_flag_without_suspect_bars():
    assert (await run_lens(**make_inputs())).flags == []


async def test_claims_cite_price_chart_when_present(chart):
    v = await run_lens(price_chart=chart, **make_inputs())
    cites = {c.text.split()[0]: c.cites for c in v.claims}
    assert cites["12-1"] == ["momentum.total_return", "price_chart"]
    assert cites["Realised"] == ["volatility.annualised"]


async def test_claims_without_price_chart():
    v = await run_lens(**make_inputs())
    assert all("price_chart" not in c.cites for c in v.claims)
    assert v.coverage == pytest.approx(1.0)


async def test_chart_does_not_change_coverage(chart):
    with_chart = await run_lens(price_chart=chart, **make_inputs())
    assert with_chart.coverage == pytest.approx(1.0)


async def test_overrides_change_the_verdict():
    inputs = make_inputs(0.5, vol=0.6, dd=-0.7)  # momentum +1, the rest -1
    base = await run_lens(**inputs)
    assert base.stance == 2
    shifted = await run_lens(PriceBehaviour(thresholds=(-2.0, -1.5, 0.0, 1.5)), **inputs)
    assert shifted.stance == 1
    weighted = await run_lens(PriceBehaviour(weight_overrides={"volatility": 1.0, "drawdown": 1.0}), **inputs)
    assert weighted.stance == -1  # operators can still opt the risk components back in
    scorer = {"momentum": LinearScorer(lo=0.6, hi=1.0)}
    rescored = await run_lens(PriceBehaviour(scorer_overrides=scorer), **inputs)
    assert rescored.components["momentum"] == -1.0
    assert rescored.stance == -2


def test_lens_reads_only_calc_nodes():
    assert set(PriceBehaviour.all_inputs().values()) == {
        "momentum",
        "volatility",
        "drawdown",
        "price_chart",
    }


async def test_claim_texts_render():
    v = await run_lens(**make_inputs(momentum=0.25))
    assert "12-1 month total return +25%" in {c.text for c in v.claims}


async def test_price_behaviour_claim_text():
    v = await run_lens(**make_inputs(momentum=0.153, vol=0.3, dd=-0.375))
    texts = {c.text for c in v.claims}
    assert "12-1 month total return +15.3%" in texts
    assert "Realised volatility 30%/yr" in texts
    assert "Max drawdown -37.5% over the window" in texts


async def test_stance_from_momentum_only():
    calm = await run_lens(**make_inputs(0.3, vol=0.15, dd=-0.10))
    wild = await run_lens(**make_inputs(0.3, vol=0.60, dd=-0.70))
    assert (calm.stance, calm.score) == (wild.stance, wild.score)


async def test_zero_weight_components_still_claim():
    v = await run_lens(**make_inputs())
    cites = {c for claim in v.claims for c in claim.cites}
    assert {"volatility.annualised", "drawdown.max_drawdown"} <= cites
    assert {c.name: c.weight for c in PriceBehaviour.components} == {
        "momentum": 1.0,
        "volatility": 0.0,
        "drawdown": 0.0,
    }


async def test_abstains_without_momentum():
    v = await run_lens(**make_inputs(momentum=None))
    assert v.status == "abstained"
    assert v.error == "momentum unavailable"


def test_no_trend_input():
    assert "trend" not in PriceBehaviour.inputs
    assert not any(c.source.startswith("trend.") for c in PriceBehaviour.components)


async def test_abstains_without_momentum_even_with_risk_weights_overridden():
    lens = PriceBehaviour(weight_overrides={"momentum": 1.0, "volatility": 1.0})
    v = await run_lens(lens, **make_inputs(momentum=None))
    assert v.status == "abstained"
    assert v.error == "momentum unavailable"
