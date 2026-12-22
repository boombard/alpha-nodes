"""M7 demo gate offline: `runs/m7_universe.yaml` replayed from the recorded yfinance fixtures.

The universe is the recorded UK listings of four companies with recorded profiles plus the
Amsterdam and Xetra listings of ASML and SAP (quotes rebuilt from their recorded profiles), so the
screen, the profiles, prices, fundamentals and fx all replay without a network. The lenses and
the reviewer answer through one scripted `FunctionModel`.
"""

from collections.abc import Callable

import pytest
from alpha_nodes.web.events import EventLogCampaignReader
from lensgraph.campaign import CampaignResult
from lensgraph.sources import FakeClock
from lensgraph.store.location import StoreLocation
from lensgraph.store.pg_index import PostgresRunIndex
from pg_fixtures import fetch_rows, location_for, restore_store

from .m7_replay import (
    LENSES,
    MEMBERS,
    Campaign,
    CliCampaign,
    ReplayedCampaign,
    ScriptedModel,
    install_universe,
    run_default_campaign,
    use_clock,
)
from .yf_replay import YFReplay

pytestmark = pytest.mark.e2e


@pytest.fixture
def universe(replay: YFReplay) -> None:
    """The listings the screen returns per country (`UNIVERSE`), instead of the full recorded screens."""
    install_universe(replay)


@pytest.fixture
def campaign_env(
    store_location: StoreLocation, clock: FakeClock, universe: None, monkeypatch: pytest.MonkeyPatch
) -> Campaign:
    """A fresh `Campaign` over `store_location`, for tests that change the model or re-run the store."""
    use_clock(monkeypatch, clock)
    return Campaign(store_location, clock, ScriptedModel())


@pytest.fixture(scope="module")
def default_campaign(tmp_path_factory: pytest.TempPathFactory, pg_session_dsn_factory: Callable[[], str]) -> ReplayedCampaign:
    """The default scripted campaign, replayed once: the read-only tests below share it."""
    return run_default_campaign(location_for(tmp_path_factory.mktemp("m7_default"), pg_session_dsn_factory()))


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


async def test_m7_rerun_reuses_cache(
    campaign_env: Campaign, replay: YFReplay, default_campaign: ReplayedCampaign
) -> None:
    """A second run over a copy of the default campaign's store fetches nothing and calls no model."""
    assert default_campaign.fetched, "the first run fetched from the (replayed) provider"
    restore_store(default_campaign.env.location, campaign_env.location)
    first = default_campaign.result
    second = await campaign_env.run()
    assert second.accepted == first.accepted
    assert replay.calls == []
    assert campaign_env.model.lens_calls + campaign_env.model.review_calls == 0
    rows = fetch_rows(
        campaign_env.location.index_dsn,
        "SELECT node, cache_hit FROM node_results WHERE run_id = ANY(:runs) AND node = ANY(:nodes)",
        runs=second.run_ids, nodes=list(LENSES),
    )
    assert rows and all(hit for _, hit in rows), rows


async def test_m7_quality_gate_rejects_weak_and_abstained(campaign_env: Campaign) -> None:
    """The stage[2] quality_value gate rejects a stance of -1 and a missing-data abstention; neither is accepted (the not-applicable HSBA is).

    SAP (revenue cell "29.5") is scripted to -1 and ASML ("21.2") to abstain; HSBA
    abstains not_applicable on its own (the real lens declines banks), which the gate passes.
    """
    campaign_env.model.quality = {"29.5": -1, "21.2": None}
    result = await campaign_env.run()
    gate = {d.candidate: d for d in result.decisions if d.stage == "stage[2]" and d.outcome == "reject"}
    assert set(gate) == {"SAP.DE", "ASML.AS"}
    assert "-1" in gate["SAP.DE"].reason or "rejected" in gate["SAP.DE"].reason
    assert gate["ASML.AS"].reason == "quality_value abstained (missing data)"
    assert {c.id for c in result.accepted} == {"BP.L", "HSBA.L"}  # HSBA passes as not applicable
    for stats in result.strata:
        assert stats.drawn == sum(stats.rejected_at.values()) + stats.accepted, stats


def test_m7_roic_pre_gate_rejects_before_the_ai_lenses(default_campaign: ReplayedCampaign) -> None:
    """The stage[1] `metric_gate` rejects VOD.L (pre-tax ROIC mean below 0.05) with no AI lens run for it."""
    result = default_campaign.result
    pre = {d.candidate: d for d in result.decisions if d.stage == "stage[1]" and d.outcome == "reject"}
    assert set(pre) == {"VOD.L"}
    assert pre["VOD.L"].rule == "metric_gate"
    assert "capital_returns.roic_pretax_mean" in pre["VOD.L"].reason
    assert {d.stage for d in result.decisions if d.candidate == "VOD.L"} == {"stage[0]", "stage[1]"}
    ai = fetch_rows(
        default_campaign.env.location.index_dsn,
        "SELECT count(*) FROM node_results WHERE candidate = 'VOD.L' AND node IN ('quality_value', 'price_vs_fundamentals')",
    )
    assert ai == [(0,)]


def test_alpha_nodes_campaign_writes_logs(quota50_cli: CliCampaign) -> None:
    store = quota50_cli.store
    assert quota50_cli.exit_code == 0, quota50_cli.output
    assert "reports" not in quota50_cli.stdout and not (store / "reports").exists()
    assert quota50_cli.stdout.splitlines()[-1] == f"view: alpha-nodes serve --store {store}"
    (campaign_dir,) = (store / "campaigns").iterdir()
    assert (campaign_dir / "events.jsonl").is_file() and (campaign_dir / "glossary.json").is_file()
    index = PostgresRunIndex.open(quota50_cli.location.index_dsn)
    try:
        cid = campaign_dir.name
        reader = EventLogCampaignReader(store)
        assert reader.campaign_record(cid) == index.campaign_record(cid)
        links = index.campaign_runs(cid)
        assert links and reader.campaign_runs(cid) == links
        for link in links:
            assert (store / "runs" / link.run_id / "events.jsonl").is_file()
            assert (store / "runs" / link.run_id / "glossary.json").is_file()
    finally:
        index.close()
