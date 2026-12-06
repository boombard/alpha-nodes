"""M7 demo gate offline: `runs/m7_universe.yaml` replayed from the recorded yfinance fixtures.

The universe is the recorded UK listings of four companies with recorded profiles plus the
Amsterdam and Xetra listings of ASML and SAP (quotes rebuilt from their recorded profiles), so the
screen, the profiles, prices, fundamentals and fx all replay without a network. The lenses and
the reviewer answer through one scripted `FunctionModel`.
"""

import functools
import json
import re
from pathlib import Path
from typing import Any

import duckdb
import pydantic_ai.models
import pytest
import yaml
from alpha_nodes.campaigns import build_campaign_registry
from alpha_nodes.providers.yfinance.screen import YFScreenPayload
from alpha_nodes.registry import build_registry
from click.testing import CliRunner
from lensgraph import acampaign
from lensgraph.campaign import CampaignConfig, CampaignResult, loop
from lensgraph.cli import main
from lensgraph.llm import LLMProfile, ProfileRegistry
from lensgraph.sources import FakeClock
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from .conftest import YF_FIXTURES
from .yf_replay import YFReplay

ROOT = Path(__file__).parents[3]
RUN_YAML = ROOT / "runs" / "m7_universe.yaml"
LENSES = ["price_behaviour", "quality_value", "price_vs_fundamentals"]  # every lens in the shipped config
UK = ["BOOT.L", "BP.L", "HSBA.L", "VOD.L"]
UNIVERSE = {"GB": UK, "NL": ["ASML.AS"], "DE": ["SAP.DE"]}
PRICED_MODEL = (
    "anthropic:claude-haiku-5-5"  # a priced name, so the campaign cost cap can be checked
)
MEMBERS = 5  # Henry Boot (market cap about USD 200m) falls below the config's min_mcap_usd of 3e8
VENUES = {"GB": "XLON", "NL": "XAMS", "DE": "XETR"}  # the ig_uk_share_dealing venue of each; AT:XWBO has no fixture
SECTORS = 4  # Energy, Financials, Communication Services, Information Technology
PREFERRED_CITES = ("profitability.roe_mean", "momentum.total_return")


def _revenue_cells(user: str) -> list[str]:
    """The cells of the `revenue` row of the metric-major fundamentals table in a prompt."""
    row = next((ln for ln in user.splitlines() if ln.startswith("| revenue |")), "")
    return [c.strip() for c in row.strip("|").split("|")]


class ScriptedModel(FunctionModel):
    """Answers lens calls with a valid verdict and review calls with a clean review.

    Args:
        conflicts: candidates the reviewer flags `brief_conflict`.

    Attributes:
        lens_calls, review_calls: requests served so far, by kind.
    """

    def __init__(
        self,
        conflicts: frozenset[str] = frozenset(),
        quality: dict[str, int | None] | None = None,
    ) -> None:
        self.conflicts = conflicts
        self.quality = quality or {}  # text in a candidate's lens prompt -> its quality_value stance; None = abstain
        self.lens_calls = 0
        self.review_calls = 0
        super().__init__(self._answer, model_name=PRICED_MODEL)

    def _answer(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        user = "\n".join(
            str(p.content)
            for m in messages
            if isinstance(m, ModelRequest)
            for p in m.parts
            if isinstance(p, UserPromptPart)
        )
        ids = re.findall(r"^### \[(.+)\]$", user, flags=re.MULTILINE)
        schema = info.output_tools[0].parameters_json_schema if info.output_tools else {}
        if "summary" in schema.get("properties", {}):
            self.review_calls += 1
            payload = self._review(user, ids)
        else:
            self.lens_calls += 1
            cite = next((c for c in PREFERRED_CITES if c in ids), next(i for i in ids if "." in i))
            quality = "profitability.roe_mean" in ids
            marker = next((m for m in self.quality if m in _revenue_cells(user)), None)
            stance = self.quality[marker] if quality and marker else 1
            payload = {
                "status": "ok", "stance": stance, "conviction": "medium", "flags": [],
                "claims": [{"text": "Evidence supports the view", "direction": 1, "cites": [cite]}],
            }  # fmt: skip
        if "stance" in payload and payload["stance"] is None:
            payload = {"status": "abstained", "abstain_reason": "not applicable to industry 'Banks'", "claims": [], "flags": []}  # fmt: skip
        if info.output_tools:
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, payload)])
        return ModelResponse(parts=[TextPart(json.dumps(payload))])

    def _review(self, user: str, ids: list[str]) -> dict[str, Any]:
        """A review without flags, or with `brief_conflict` when the dossier is a conflicting one."""
        flags = []
        if any(f'"candidate": "{symbol}"' in user for symbol in self.conflicts):
            cite = next(i for i in ids if i.startswith("verdict."))
            flags = [{"severity": "warn", "code": "brief_conflict", "text": "Conflicts with the brief", "cites": [cite]}]  # fmt: skip
        return {"summary": "Reviewed.", "fit": [], "gaps": [], "flags": flags}


_CLI_SERVICES: dict[str, Any] = {}


def cli_services() -> dict[str, Any]:
    """Services factory the CLI test's config names (`services:`); set by the `campaign_env` fixture."""
    return _CLI_SERVICES


@pytest.fixture(autouse=True)
def _offline(monkeypatch: pytest.MonkeyPatch) -> None:
    """No real model request."""
    monkeypatch.setattr(pydantic_ai.models, "ALLOW_MODEL_REQUESTS", False)


@pytest.fixture
def universe(replay: YFReplay) -> None:
    """The listings the screen returns per country (`UNIVERSE`), instead of the full recorded screens."""
    recorded = YFScreenPayload.model_validate_json(
        (YF_FIXTURES / "screen" / "screen_GB.json").read_text()
    )
    quotes = {"GB": [q for q in recorded.quotes if q["symbol"] in UK]}
    for country, (symbol,) in (("NL", UNIVERSE["NL"]), ("DE", UNIVERSE["DE"])):
        info = json.loads((YF_FIXTURES / f"profile_{symbol}.json").read_text())["info"]
        quotes[country] = [{
            "symbol": symbol, "longName": info["longName"], "currency": info["currency"],
            "regularMarketPrice": info["regularMarketPrice"], "marketCap": info["marketCap"],
            "averageDailyVolume3Month": info["averageDailyVolume3Month"],
        }]  # fmt: skip
    for country, items in quotes.items():  # the broker makes the screen one entity per venue: CC:MIC
        mic = VENUES[country]
        replay.screens[f"{country}:{mic}"] = YFScreenPayload(
            country=country, mic=mic, total=len(items), quotes=items
        )


class Campaign:
    """Runs the shipped campaign config on the fake clock into one store (`root`) with a shared model."""

    def __init__(self, root: Path, clock: FakeClock, model: ScriptedModel) -> None:
        self.root, self.clock, self.model = root, clock, model
        self.profiles = ProfileRegistry(
            {"dev": LLMProfile(name="dev", model=PRICED_MODEL)},
            model_overrides={"dev": model},
        )

    def config(self, quota: int = SECTORS, **campaign: Any) -> CampaignConfig:
        """The shipped config narrowed to the replayed countries, with `quota` accepted wanted."""
        cfg = CampaignConfig.from_yaml(RUN_YAML)
        spec = cfg.campaign.model_dump(mode="json")
        spec["population"]["params"]["countries"] = ["GB", "NL", "DE"]
        spec["quotas"]["total_min"] = quota
        spec.update(campaign)
        raw = cfg.model_dump(mode="json") | {"campaign": spec}
        raw["nodes"] = {
            **raw["nodes"],
            "prices": {"lookback_days": 700},
        }  # the fixtures hold ~2 years
        return CampaignConfig.model_validate(raw)

    async def run(self, config: CampaignConfig | None = None) -> CampaignResult:
        """One campaign run; the id is fixed, so a second run resumes from the memo cache."""
        return await acampaign(
            config or self.config(), build_registry(), build_campaign_registry(),
            store_root=self.root, services={"profiles": self.profiles}, campaign_id="m7",
        )  # fmt: skip


@pytest.fixture
def campaign_env(
    tmp_path: Path, clock: FakeClock, universe: None, monkeypatch: pytest.MonkeyPatch
) -> Campaign:
    """A `Campaign` over `tmp_path`; the campaign's own source store runs on the fake clock."""
    monkeypatch.setattr(
        loop, "build_source_store", functools.partial(loop.build_source_store, clock=clock)
    )
    env = Campaign(tmp_path, clock, ScriptedModel())
    _CLI_SERVICES.clear()
    _CLI_SERVICES["profiles"] = env.profiles
    return env


def test_m7_config_loads_and_validates_names() -> None:
    cfg = CampaignConfig.from_yaml(RUN_YAML)
    registry, campaigns = build_registry(), build_campaign_registry()
    spec = cfg.campaign
    population = campaigns.population(spec.population)
    assert population.name == "listing_screen"
    assert population.selected_countries() == ["AT", "DE", "GB", "NL"]  # type: ignore[attr-defined]
    campaigns.policy(spec.acceptance)
    for stage in spec.stages:
        if stage.gate:
            campaigns.policy(stage.gate)
    assert spec.review is not None and spec.review.reviewer in registry.names()
    for lens in (lens for stage in spec.stages for lens in [*stage.lenses, *stage.nodes]):
        assert lens in registry.names()
    assert cfg.nodes["review"] == {"show_stances": False}
    assert cfg.sources is not None and cfg.sources.providers["listings"] == ["yfinance"]
    assert cfg.sources.providers["fundamentals"] == ["yfinance"]


def test_m7_config_rejects_a_typo() -> None:
    raw = yaml.safe_load(RUN_YAML.read_text())
    raw["campaign"]["population"]["name"] = "listing_scren"
    cfg = CampaignConfig.model_validate(raw)
    with pytest.raises(Exception, match="listing_scren"):
        build_campaign_registry().population(cfg.campaign.population)
    raw["campaign"]["population"] = {"name": "listing_screen", "params": {"broker": "nobody", "countries": ["GB"], "min_mcap_usd": 0, "min_adv_usd": 0}}  # fmt: skip
    cfg = CampaignConfig.model_validate(raw)
    with pytest.raises(Exception, match="nobody"):
        build_campaign_registry().population(cfg.campaign.population)


async def test_m7_campaign_replayed(campaign_env: Campaign) -> None:
    result = await campaign_env.run()
    assert result.stop_reason in ("quotas_met", "exhausted")
    assert result.evaluated == len(result.draws)
    assert result.accepted, "the scripted panel accepts at least one candidate"
    accepted_ids = {c.id for c in result.accepted}
    for stage_decisions in ("acceptance", "review"):
        passed = {
            d.candidate
            for d in result.decisions
            if d.stage == stage_decisions and d.outcome == "pass"
        }
        assert accepted_ids <= passed, stage_decisions
    for stats in result.strata:  # drawn = rejected + accepted, per stratum
        assert stats.drawn == sum(stats.rejected_at.values()) + stats.accepted, stats
    assert sum(s.accepted for s in result.strata) == len(result.accepted)
    for candidate in result.accepted:
        run_ids = {d.run_id for d in result.decisions if d.candidate == candidate.id and d.stage in ("acceptance", "review")}  # fmt: skip
        assert len(run_ids) == 2  # the final panel run (dossier) and the review run
    assert campaign_env.model.review_calls == len(result.accepted)
    assert campaign_env.model.lens_calls > 0


async def test_m7_review_rejection_recorded(campaign_env: Campaign, tmp_path: Path) -> None:
    probe = Campaign(
        tmp_path / "probe", campaign_env.clock, ScriptedModel()
    )  # a clean pass finds who is accepted
    victim = (await probe.run()).accepted[0].id
    campaign_env.model.conflicts = frozenset({victim})
    result = await campaign_env.run()
    rejected = [d for d in result.decisions if d.stage == "review" and d.outcome == "reject"]
    assert [(d.candidate, d.rule) for d in rejected] == [(victim, "review")]
    assert "brief_conflict" in rejected[0].reason
    assert victim not in {c.id for c in result.accepted}
    stratum = next(s for s in result.strata if s.stratum == rejected[0].stratum)
    assert stratum.rejected_at["review"] == 1


def test_m7_shortfall_honest(campaign_env: Campaign, tmp_path: Path) -> None:
    """A quota far beyond the five-member universe ends `exhausted` with a shortfall per stratum; the CLI exits 0."""
    raw = campaign_env.config(quota=50).model_dump(mode="json", exclude_none=True)
    raw["services"] = f"{__name__}:cli_services"
    path = tmp_path / "shortfall.yaml"
    path.write_text(yaml.safe_dump(raw))
    store = tmp_path / "cli_store"
    out = CliRunner().invoke(main, ["campaign", str(path), "--store", str(store), "--no-report"])
    assert out.exit_code == 0, out.output
    assert "stop reason: exhausted" in out.stdout
    (campaign_dir,) = (store / "campaigns").iterdir()
    result = CampaignResult.model_validate_json((campaign_dir / "campaign.json").read_text())
    assert result.stop_reason == "exhausted"
    assert {s.reason for s in result.shortfall} == {"exhausted"}
    assert {s.stratum for s in result.shortfall} == {s.stratum for s in result.strata}
    assert all(s.accepted < s.target for s in result.shortfall)
    assert result.evaluated == MEMBERS  # every member of the snapshot was drawn


async def test_m7_rerun_reuses_cache(campaign_env: Campaign, replay: YFReplay) -> None:
    first = await campaign_env.run()
    assert replay.calls, "the first run fetched from the (replayed) provider"
    replay.calls.clear()
    llm_calls = campaign_env.model.lens_calls + campaign_env.model.review_calls
    second = await campaign_env.run()
    assert second.accepted == first.accepted
    assert replay.calls == []
    assert campaign_env.model.lens_calls + campaign_env.model.review_calls == llm_calls
    con = duckdb.connect(str(campaign_env.root / "index.duckdb"), read_only=True)
    try:
        rows = con.execute(
            "SELECT node, cache_hit FROM node_results WHERE run_id IN (SELECT unnest(?)) AND node IN (SELECT unnest(?))",
            [second.run_ids, LENSES],
        ).fetchall()
    finally:
        con.close()
    assert rows and all(hit for _, hit in rows), rows


async def test_m7_quality_gate_rejects_weak_and_abstained(campaign_env: Campaign) -> None:
    """The stage[2] quality_value gate rejects a stance of -1 and an abstention; neither is accepted.

    SAP (revenue cell "29.5") is scripted to -1 and ASML ("21.2") to abstain; HSBA
    abstains on its own (the real lens declines banks).
    """
    campaign_env.model.quality = {"29.5": -1, "21.2": None}
    result = await campaign_env.run()
    gate = {d.candidate: d for d in result.decisions if d.stage == "stage[2]" and d.outcome == "reject"}
    assert set(gate) == {"SAP.DE", "ASML.AS", "HSBA.L"}
    assert "-1" in gate["SAP.DE"].reason or "rejected" in gate["SAP.DE"].reason
    assert "abstained" in gate["ASML.AS"].reason
    assert "abstained" in gate["HSBA.L"].reason
    assert {c.id for c in result.accepted} == {"BP.L"}
    for stats in result.strata:
        assert stats.drawn == sum(stats.rejected_at.values()) + stats.accepted, stats


async def test_m7_roic_pre_gate_rejects_before_the_ai_lenses(campaign_env: Campaign) -> None:
    """The stage[1] `metric_gate` rejects VOD.L (pre-tax ROIC mean below 0.05) with no AI lens run for it."""
    result = await campaign_env.run()
    pre = {d.candidate: d for d in result.decisions if d.stage == "stage[1]" and d.outcome == "reject"}
    assert set(pre) == {"VOD.L"}
    assert pre["VOD.L"].rule == "metric_gate"
    assert "capital_returns.roic_pretax_mean" in pre["VOD.L"].reason
    assert {d.stage for d in result.decisions if d.candidate == "VOD.L"} == {"stage[0]", "stage[1]"}
    con = duckdb.connect(str(campaign_env.root / "index.duckdb"), read_only=True)
    try:
        ai = con.execute(
            "SELECT count(*) FROM node_results WHERE candidate = 'VOD.L' AND node IN ('quality_value', 'price_vs_fundamentals')"
        ).fetchone()
    finally:
        con.close()
    assert ai == (0,)
