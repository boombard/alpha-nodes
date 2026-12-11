"""M7 demo gate offline: `runs/m7_universe.yaml` replayed from the recorded yfinance fixtures.

The universe is the recorded UK listings of four companies with recorded profiles plus the
Amsterdam and Xetra listings of ASML and SAP (quotes rebuilt from their recorded profiles), so the
screen, the profiles, prices, fundamentals and fx all replay without a network. The lenses and
the reviewer answer through one scripted `FunctionModel`.
"""

import shutil
from pathlib import Path

import duckdb
import pydantic_ai.models
import pytest
import yaml
from alpha_nodes.campaigns import build_campaign_registry
from alpha_nodes.registry import build_registry
from lensgraph.campaign import CampaignConfig, CampaignResult
from lensgraph.sources import FakeClock

from .m7_replay import (
    LENSES,
    MEMBERS,
    RUN_YAML,
    Campaign,
    CliCampaign,
    ReplayedCampaign,
    ScriptedModel,
    install_universe,
    run_default_campaign,
    use_clock,
)
from .yf_replay import YFReplay


@pytest.fixture(autouse=True)
def _offline(monkeypatch: pytest.MonkeyPatch) -> None:
    """No real model request."""
    monkeypatch.setattr(pydantic_ai.models, "ALLOW_MODEL_REQUESTS", False)


@pytest.fixture
def universe(replay: YFReplay) -> None:
    """The listings the screen returns per country (`UNIVERSE`), instead of the full recorded screens."""
    install_universe(replay)


@pytest.fixture
def campaign_env(
    tmp_path: Path, clock: FakeClock, universe: None, monkeypatch: pytest.MonkeyPatch
) -> Campaign:
    """A fresh `Campaign` over `tmp_path`, for tests that change the model or re-run the store."""
    use_clock(monkeypatch, clock)
    return Campaign(tmp_path, clock, ScriptedModel())


@pytest.fixture(scope="module")
def default_campaign(tmp_path_factory: pytest.TempPathFactory) -> ReplayedCampaign:
    """The default scripted campaign, replayed once: the read-only tests below share it."""
    return run_default_campaign(tmp_path_factory.mktemp("m7_default"))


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
    assert "review" not in cfg.nodes  # stances are shown to the reviewer (TASK-193)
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


@pytest.mark.e2e
def test_m7_campaign_replayed(default_campaign: ReplayedCampaign) -> None:
    result, model = default_campaign.result, default_campaign.env.model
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
    assert model.review_calls == len(result.accepted)
    assert model.lens_calls > 0


@pytest.mark.e2e
async def test_m7_review_rejection_recorded(
    campaign_env: Campaign, default_campaign: ReplayedCampaign
) -> None:
    victim = default_campaign.result.accepted[0].id  # a clean pass finds who is accepted
    campaign_env.model.conflicts = frozenset({victim})
    result = await campaign_env.run()
    rejected = [d for d in result.decisions if d.stage == "review" and d.outcome == "reject"]
    assert [(d.candidate, d.rule) for d in rejected] == [(victim, "review")]
    assert "brief_conflict" in rejected[0].reason
    assert victim not in {c.id for c in result.accepted}
    stratum = next(s for s in result.strata if s.stratum == rejected[0].stratum)
    assert stratum.rejected_at["review"] == 1


@pytest.mark.e2e
def test_m7_shortfall_honest(quota50_cli: CliCampaign) -> None:
    """A quota far beyond the five-member universe ends `exhausted` with a shortfall per stratum; the CLI exits 0."""
    assert quota50_cli.exit_code == 0, quota50_cli.output
    assert "stop reason: exhausted" in quota50_cli.stdout
    (campaign_dir,) = (quota50_cli.store / "campaigns").iterdir()
    result = CampaignResult.model_validate_json((campaign_dir / "campaign.json").read_text())
    assert result.stop_reason == "exhausted"
    assert {s.reason for s in result.shortfall} == {"exhausted"}
    assert {s.stratum for s in result.shortfall} == {s.stratum for s in result.strata}
    assert all(s.accepted < s.target for s in result.shortfall)
    assert result.evaluated == MEMBERS  # every member of the snapshot was drawn


@pytest.mark.e2e
async def test_m7_rerun_reuses_cache(
    campaign_env: Campaign, replay: YFReplay, default_campaign: ReplayedCampaign
) -> None:
    """A second run over a copy of the default campaign's store fetches nothing and calls no model."""
    assert default_campaign.fetched, "the first run fetched from the (replayed) provider"
    shutil.copytree(default_campaign.env.root, campaign_env.root, dirs_exist_ok=True)
    first = default_campaign.result
    second = await campaign_env.run()
    assert second.accepted == first.accepted
    assert replay.calls == []
    assert campaign_env.model.lens_calls + campaign_env.model.review_calls == 0
    con = duckdb.connect(str(campaign_env.root / "index.duckdb"), read_only=True)
    try:
        rows = con.execute(
            "SELECT node, cache_hit FROM node_results WHERE run_id IN (SELECT unnest(?)) AND node IN (SELECT unnest(?))",
            [second.run_ids, LENSES],
        ).fetchall()
    finally:
        con.close()
    assert rows and all(hit for _, hit in rows), rows


@pytest.mark.e2e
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


@pytest.mark.e2e
def test_m7_roic_pre_gate_rejects_before_the_ai_lenses(default_campaign: ReplayedCampaign) -> None:
    """The stage[1] `metric_gate` rejects VOD.L (pre-tax ROIC mean below 0.05) with no AI lens run for it."""
    result = default_campaign.result
    pre = {d.candidate: d for d in result.decisions if d.stage == "stage[1]" and d.outcome == "reject"}
    assert set(pre) == {"VOD.L"}
    assert pre["VOD.L"].rule == "metric_gate"
    assert "capital_returns.roic_pretax_mean" in pre["VOD.L"].reason
    assert {d.stage for d in result.decisions if d.candidate == "VOD.L"} == {"stage[0]", "stage[1]"}
    con = duckdb.connect(str(default_campaign.env.root / "index.duckdb"), read_only=True)
    try:
        ai = con.execute(
            "SELECT count(*) FROM node_results WHERE candidate = 'VOD.L' AND node IN ('quality_value', 'price_vs_fundamentals')"
        ).fetchone()
    finally:
        con.close()
    assert ai == (0,)
