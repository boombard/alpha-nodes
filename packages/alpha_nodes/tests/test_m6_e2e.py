"""M6 demo gate offline: `runs/m6_fundamentals.yaml` replayed from the recorded yfinance and EDGAR fixtures.

The AI lenses answer through a counting `FunctionModel` that cites ids it finds in the prompt.
"""

import asyncio
import importlib.util
import json
import re
from pathlib import Path
from typing import Any

import duckdb
import pytest
from alpha_nodes.registry import build_registry
from alpha_nodes.web.views import SourceNote, build_run_view
from lensgraph import RunConfig, arun
from lensgraph.graph import build_plan
from lensgraph.llm import LLMProfile, ProfileRegistry
from lensgraph.panel import panel_registry
from lensgraph.plan import NodeKey, RunResult
from lensgraph.sources import FakeClock, build_source_store
from lensgraph.store.duckdb_index import DuckDBRunIndex
from lensgraph.store.files import FileBlobStore
from lensgraph.types import CandidateRef
from pydantic import BaseModel, ConfigDict
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    SystemPromptPart,
    TextPart,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from .edgar_replay import EdgarReplay
from .m7_replay import install_peer_screens, offline_replay, peer_nodes

ROOT = Path(__file__).parents[3]
RUN_YAML = ROOT / "runs" / "m6_fundamentals.yaml"
COMPARE_SCRIPT = ROOT / "packages" / "alpha_nodes" / "scripts" / "compare_variants.py"
SYMBOLS = ["AAPL", "BP.L", "HSBA.L", "BOOT.L", "ASML.AS", "SAP.DE", "NESN.SW", "NOVO-B.CO"]
UNKNOWN = "NOSUCH.L"
NOT_APPLICABLE = {"HSBA.L"}  # a bank: quality_value abstains before any model call (TASK-91)
LENSES = ["price_behaviour", "quality_value", "price_vs_fundamentals"]
PEERS = {  # recorded symbols with profiles and prices, by listing country: the only peers a replay can offer
    "US": ["AAPL"], "GB": ["BP.L", "HSBA.L", "VOD.L"], "NL": ["ASML.AS"], "DE": ["SAP.DE"],
    "CH": ["NESN.SW"], "DK": ["NOVO-B.CO"],
}  # fmt: skip
NO_PEERS = {"AAPL"}  # the replayed US screen yields no US peer group (no US peer fixtures): price_behaviour abstains
PREFERRED_CITES = ("profitability.roe_mean", "momentum.total_return")


class CountingModel(FunctionModel):
    """Answers every AI lens call with a valid verdict citing ids from the prompt; counts the calls."""

    def __init__(self) -> None:
        self.calls = 0
        super().__init__(self._answer)

    def _answer(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        self.calls += 1
        parts = [p for m in messages if isinstance(m, ModelRequest) for p in m.parts]
        system = "\n".join(str(p.content) for p in parts if isinstance(p, SystemPromptPart))
        user = "\n".join(str(p.content) for p in parts if isinstance(p, UserPromptPart))
        ids = re.findall(r"^### \[(.+)\]$", user, flags=re.MULTILINE)
        field = next((c for c in PREFERRED_CITES if c in ids), next(i for i in ids if "." in i))
        cites = [field]
        payload = {
            "status": "ok",
            "stance": 2 if "Warren Buffett" in system else 1,
            "conviction": "medium",
            "claims": [{"text": "Evidence supports the view", "direction": 1, "cites": cites}],
            "flags": [],
        }
        if info.output_tools:
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, payload)])
        return ModelResponse(parts=[TextPart(json.dumps(payload))])


class Panels(BaseModel):
    """Two runs of the shipped config over `SYMBOLS` + `UNKNOWN` in one store, shared by this module's tests.

    `run_a` uses the default rubric variant; `run_b` re-runs it as `buffett_persona` on the same store.

    Attributes:
        root: the store both runs wrote to.
        provider_requests_b: yfinance and EDGAR requests made during `run_b` (a cached re-run makes none).
        model_calls_b: model requests made during `run_b`.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    root: Path
    run_a: RunResult
    run_b: RunResult
    provider_requests_b: int
    model_calls_b: int


async def _run_panel(
    root: Path, clock: FakeClock, profiles: ProfileRegistry, symbols: list[str], variant: str | None
) -> RunResult:
    """Run the shipped config over `symbols` on the fake clock into `root` (the same store every call)."""
    cfg = RunConfig.from_yaml(RUN_YAML)
    nodes: dict[str, Any] = {**peer_nodes(cfg.nodes), "prices": {"lookback_days": 700}}
    if variant:
        nodes["quality_value"] = {"variant": variant}
    cfg = cfg.model_copy(
        update={"candidates": [CandidateRef(id=s) for s in symbols], "nodes": nodes}
    )
    assert cfg.sources is not None
    store = build_source_store(cfg.sources, root, FileBlobStore(root / "blobs"), clock=clock)
    try:
        return await arun(
            cfg, build_registry(), store_root=root, services={"sources": store, "profiles": profiles}
        )
    finally:
        store.close()


@pytest.fixture(scope="module")
def panels(tmp_path_factory: pytest.TempPathFactory) -> Panels:
    """The default-rubric run, then the `buffett_persona` run, replayed once for every test below."""
    root = tmp_path_factory.mktemp("m6_panels")
    model = CountingModel()
    profiles = ProfileRegistry(
        {"dev": LLMProfile(name="dev", model="test")}, model_overrides={"dev": model}
    )
    candidates = [*SYMBOLS, UNKNOWN]
    with offline_replay() as (replay, clock), pytest.MonkeyPatch.context() as mp:
        mp.setenv("ALPHA_NODES_SEC_USER_AGENT", "Test Suite test@example.test")
        install_peer_screens(replay, PEERS)
        edgar = EdgarReplay()
        edgar.install(mp)
        run_a = asyncio.run(_run_panel(root, clock, profiles, candidates, None))
        replay.calls.clear()
        edgar.requests.clear()
        calls_a = model.calls
        run_b = asyncio.run(_run_panel(root, clock, profiles, candidates, "buffett_persona"))
        return Panels(
            root=root,
            run_a=run_a,
            run_b=run_b,
            provider_requests_b=len(replay.calls) + len(edgar.requests),
            model_calls_b=model.calls - calls_a,
        )


def verdict(result: RunResult, lens: str, symbol: str) -> Any:
    """The lens verdict of `symbol`."""
    return result.values[NodeKey(name=lens, candidate=symbol)]


def llm_candidates(root: Path, run: RunResult) -> list[str | None]:
    """The candidate of every model call the run made (read from the run index)."""
    index = DuckDBRunIndex.open_read_only(root / "index.duckdb")
    try:
        return [call.candidate for call in index.llm_calls(run.run_id)]
    finally:
        index.close()


@pytest.mark.e2e
def test_every_candidate_gets_three_verdicts(panels: Panels) -> None:
    result = panels.run_a
    assert result.status == "ok"
    for symbol in SYMBOLS:
        dossier = result.values[NodeKey(name="dossier", candidate=symbol)]
        assert sorted(v.lens for v in dossier.verdicts) == sorted(LENSES)
        not_ok = [v.lens for v in dossier.verdicts if v.status != "ok"]
        expected = (["quality_value"] if symbol in NOT_APPLICABLE else []) + (
            ["price_behaviour"] if symbol in NO_PEERS else []
        )
        assert sorted(not_ok) == sorted(expected), (
            symbol,
            [(v.lens, v.status, (v.error or "")[:140]) for v in dossier.verdicts],
        )
    con = duckdb.connect(str(panels.root / "sources.duckdb"), read_only=True)
    try:
        providers = dict(
            con.execute(
                "SELECT entity, any_value(provider) FROM facts_fundamentals GROUP BY entity"
            ).fetchall()
        )
    finally:
        con.close()
    assert providers["AAPL"] == "edgar"
    assert providers["BP.L"] == "yfinance"


@pytest.mark.e2e
def test_uk_european_coverage_lower_than_us(panels: Panels) -> None:
    result = panels.run_a
    us, uk = (verdict(result, "quality_value", s) for s in ("AAPL", "BP.L"))
    assert uk.coverage < us.coverage
    # No dossier-confidence comparison: price_behaviour conviction is momentum-only since TASK-165, so it no longer tracks fundamentals depth.
    assert len(result.values[NodeKey(name="annual_fundamentals", candidate="AAPL")]) >= 8
    assert len(result.values[NodeKey(name="annual_fundamentals", candidate="BP.L")]) <= 5


@pytest.mark.e2e
def test_bank_runs_without_operating_items(panels: Panels) -> None:
    for lens in LENSES:
        assert verdict(panels.run_a, lens, "HSBA.L").status in ("ok", "abstained"), lens
    assert verdict(panels.run_a, "quality_value", "HSBA.L").status != "failed"


@pytest.mark.e2e
def test_unknown_ticker_abstains_without_llm_calls(panels: Panels) -> None:
    for lens in ("quality_value", "price_vs_fundamentals"):
        v = verdict(panels.run_a, lens, UNKNOWN)
        assert v.status == "abstained"
        assert "annual_fundamentals" in (v.error or "")
    candidates = llm_candidates(panels.root, panels.run_a)
    assert "AAPL" in candidates, "the other candidates did call the model"
    assert UNKNOWN not in candidates


@pytest.mark.e2e
def test_variant_change_reruns_only_quality_value_and_dossier(panels: Panels) -> None:
    first, second = panels.run_a, panels.run_b
    assert panels.provider_requests_b == 0
    assert panels.model_calls_b == len(SYMBOLS) - len(NOT_APPLICABLE)  # one call per applicable candidate with fundamentals
    for key, result in second.results.items():
        if key.name == "dossier" and key.candidate in NOT_APPLICABLE:
            assert result.cache_hit, key  # the abstained verdict is the same under both variants
        elif key.name in ("quality_value", "dossier") and key.candidate != UNKNOWN:
            assert not result.cache_hit, key
        elif key.name in ("price_behaviour", "price_vs_fundamentals"):
            assert result.cache_hit, key
        if key.name not in ("quality_value", "dossier"):
            assert result.output_hash == first.results[key].output_hash, key


RUN_SOURCE = SourceNote(origin="index", live=False, stalled=False, last_activity=None, note=None)


@pytest.mark.e2e
def test_report_resolves_ai_cites(panels: Panels) -> None:
    index = DuckDBRunIndex(panels.root / "index.duckdb")
    try:
        run_view = build_run_view(
            panels.run_a.run_id, index, FileBlobStore(panels.root / "blobs"), source=RUN_SOURCE
        )
    finally:
        index.close()
    candidate = next(c for c in run_view.candidates if c.id == "AAPL")
    claim = next(c for c in candidate.claims if c.lens == "quality_value")
    resolved = {cite: run_view.cited[ref] for cite, ref in claim.cites.items() if ref is not None}
    assert resolved["profitability.roe_mean"].kind == "field"


@pytest.mark.e2e
def test_compare_variants_on_two_runs(panels: Panels) -> None:
    spec = importlib.util.spec_from_file_location("compare_variants", COMPARE_SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    comparison = module.compare(panels.root, panels.run_a.run_id, panels.run_b.run_id)
    assert [r.candidate for r in comparison.rows] == sorted([*SYMBOLS, UNKNOWN])
    assert 0.0 <= comparison.agreement_exact <= comparison.agreement_within_1 <= 1.0
    assert comparison.mean_abs_difference == 1.0  # the stub says 1 for the rubric and 2 for the persona
    assert comparison.cites_per_input_a["profitability"] == len(SYMBOLS) - len(NOT_APPLICABLE)
    assert "stance agreement" in comparison.render()


def test_shipped_m6_config_is_valid() -> None:
    cfg = RunConfig.from_yaml(RUN_YAML)
    ids = [c.id for c in cfg.candidates]
    assert len(ids) == len(set(ids)) == 15
    assert sum(i.endswith(".L") for i in ids) == 5
    assert cfg.panel is not None and cfg.panel.lenses == LENSES and cfg.panel.reviewer is None
    assert not any("profile" in params for params in cfg.nodes.values())  # AI lenses stay on `dev`
    assert "profile:" not in RUN_YAML.read_text().replace("    profile: [yfinance]", "")
    assert cfg.sources is not None
    assert set(cfg.sources.providers) == {"listings", "prices", "profile", "fx", "fundamentals"}
    assert cfg.sources.providers["fundamentals"] == ["edgar", "yfinance"]
    registry = panel_registry(cfg.panel, build_registry())
    plan = build_plan(cfg.panel.targets(), registry, cfg.candidates, node_params=cfg.nodes)
    assert {k.name for k in plan.nodes} >= {"fundamentals", "fx", "valuation", *LENSES}
    assert not {k.name for k in plan.nodes} & {"news", "recent_news"}  # parked, so no news fetch
    assert "news" not in cfg.sources.providers
