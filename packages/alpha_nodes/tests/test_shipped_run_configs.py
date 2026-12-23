"""The shipped milestone run configs (`runs/m4..m7`) load, validate and name real nodes (no replay, no store)."""

from datetime import date
from pathlib import Path

import pytest
import yaml
from alpha_nodes.campaigns import build_campaign_registry
from alpha_nodes.nodes.fetch import FxRates, Prices, Profile
from alpha_nodes.registry import build_registry
from lensgraph import RunConfig
from lensgraph.campaign import CampaignConfig
from lensgraph.graph import build_plan
from lensgraph.panel import panel_registry

from .m7_replay import RUN_YAML

RUNS = Path(__file__).parents[3] / "runs"
M4_YAML = RUNS / "m4_prices.yaml"
M5_YAML = RUNS / "m5_price_behaviour.yaml"
M6_YAML = RUNS / "m6_fundamentals.yaml"
CALC_NODES = {"total_return", "momentum", "price_chart"}  # the M5 calc nodes the price lens needs
LENSES = ["price_behaviour", "quality_value", "price_vs_fundamentals"]  # the M6 panel


def test_registry_and_catalog_expose_the_fetch_nodes() -> None:
    assert {"fx", "prices", "profile"} <= set(build_registry().names())
    assert (Prices().lookback_days or 0) >= 3653
    assert Profile.dataset == "profile"
    assert FxRates().entities == ["GBP", "EUR", "CHF", "SEK", "NOK", "DKK", "PLN"]


def test_shipped_run_config_matches_the_m4_spec() -> None:
    cfg = RunConfig.from_yaml(M4_YAML)
    assert [c.id for c in cfg.candidates] == [
        "BP.L", "HSBA.L", "VOD.L", "SHEL.L", "ULVR.L", "ASML.AS",
        "SAP.DE", "MC.PA", "NESN.SW", "NOVO-B.CO", "AAPL",
    ]  # fmt: skip
    assert cfg.targets == ["prices", "profile", "fx"]
    assert cfg.registry == "alpha_nodes.registry:build_registry"
    assert cfg.sources is not None
    assert cfg.sources.catalog == "alpha_nodes.catalog:CATALOG"
    assert cfg.sources.providers == {"prices": ["yfinance"], "profile": ["yfinance"], "fx": ["yfinance"]}


def test_shipped_m5_config_is_valid() -> None:
    cfg = RunConfig.from_yaml(M5_YAML)
    ids = [c.id for c in cfg.candidates]
    assert len(ids) == len(set(ids)) == 50
    assert sum(i.endswith(".L") for i in ids) == 20
    assert cfg.panel is not None
    assert cfg.panel.lenses == ["price_behaviour"] and cfg.panel.reviewer is None
    assert cfg.nodes["price_behaviour"]["thresholds"] == [-1.5, -0.5, 0.5, 1.5]
    assert cfg.sources is not None and set(cfg.sources.providers) == {"listings", "prices", "profile", "fx"}
    registry = panel_registry(cfg.panel, build_registry())
    plan = build_plan(cfg.panel.targets(), registry, cfg.candidates, node_params=cfg.nodes)
    assert {k.name for k in plan.nodes} >= {"prices", "price_behaviour", "dossier", *CALC_NODES}


def test_shipped_m6_config_is_valid() -> None:
    cfg = RunConfig.from_yaml(M6_YAML)
    ids = [c.id for c in cfg.candidates]
    assert len(ids) == len(set(ids)) == 15
    assert sum(i.endswith(".L") for i in ids) == 5
    assert cfg.panel is not None and cfg.panel.lenses == LENSES and cfg.panel.reviewer is None
    assert not any("profile" in params for params in cfg.nodes.values())  # AI lenses stay on `dev`
    assert "profile:" not in M6_YAML.read_text().replace("    profile: [yfinance]", "")
    assert cfg.sources is not None
    assert set(cfg.sources.providers) == {"listings", "prices", "profile", "fx", "fundamentals"}
    assert cfg.sources.providers["fundamentals"] == ["edgar", "yfinance"]
    registry = panel_registry(cfg.panel, build_registry())
    plan = build_plan(cfg.panel.targets(), registry, cfg.candidates, node_params=cfg.nodes)
    assert {k.name for k in plan.nodes} >= {"fundamentals", "fx", "valuation", *LENSES}
    assert not {k.name for k in plan.nodes} & {"news", "recent_news"}  # parked, so no news fetch
    assert "news" not in cfg.sources.providers


def test_qv_cross_statement_config_is_valid() -> None:
    """`runs/qv_cross_statement.yaml` (TASK-270): 20 audit candidates, `quality_value` only, the live config's fundamental peer screen."""
    cfg = RunConfig.from_yaml(RUNS / "qv_cross_statement.yaml")
    ids = [c.id for c in cfg.candidates]
    assert len(ids) == len(set(ids)) == 20
    assert {"CORD.L", "PAH3.DE", "EQNR", "LLY", "FTS"} <= set(ids)
    assert cfg.panel is not None and cfg.panel.lenses == ["quality_value"]
    live = yaml.safe_load((RUNS / "mvp_live.yaml").read_text())["nodes"]
    assert cfg.nodes["fundamental_peer_distribution"] == live["fundamental_peer_distribution"]
    assert "variant" not in cfg.nodes.get("quality_value", {})  # the default run; the variant copy is made with sed
    registry = panel_registry(cfg.panel, build_registry())
    plan = build_plan(cfg.panel.targets(), registry, cfg.candidates, node_params=cfg.nodes)
    assert {"quality_value", "fundamental_peer_distribution"} <= {k.name for k in plan.nodes}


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


@pytest.fixture(scope="module", params=["mvp.yaml", "mvp_live.yaml"])
def mvp_doc(request: pytest.FixtureRequest) -> dict:
    """`runs/mvp.yaml` (TASK-214, the MVP demo config) and `runs/mvp_live.yaml` (its full-budget live copy), parsed."""
    return yaml.safe_load((RUNS / request.param).read_text())


def test_mvp_live_shares_the_mvp_setup_and_portfolio_block() -> None:
    """`mvp_live.yaml` is tuned by hand (gate, quotas, budget); the shared setup and the whole portfolio block match `mvp.yaml`."""
    pilot = yaml.safe_load((RUNS / "mvp.yaml").read_text())
    live = yaml.safe_load((RUNS / "mvp_live.yaml").read_text())
    for key in ("registry", "campaign_registry", "sources", "brief", "nodes"):
        assert live[key] == pilot[key]
    for key in ("population", "strata", "draw", "review"):
        assert live["campaign"][key] == pilot["campaign"][key]
    assert live["portfolio"] == pilot["portfolio"]
    assert live["portfolio"]["account"] == "ig-uk"


def test_bt_mvp_wiring_matches_the_live_config() -> None:
    """`runs/bt_mvp.yaml` (M13.7) shares the live config's source wiring and runs the live strategy's signals and portfolio
    (the full field-by-field comparison is `backtest/test_run.py::test_bt_mvp_matches_live_config`)."""
    from alpha_nodes.backtest.run import load_backtest_config

    config = load_backtest_config(RUNS / "bt_mvp.yaml")
    live = yaml.safe_load((RUNS / "mvp_live.yaml").read_text())
    assert config.sources.catalog == live["sources"]["catalog"]
    assert all(config.sources.providers[d] == live["sources"]["providers"][d] for d in config.sources.providers)
    block = live["portfolio"]
    assert config.backtest.portfolio.region_caps == block["region_caps"]
    assert config.backtest.portfolio.max_names == block["max_names"]


def test_mvp_config_is_a_ranked_nested_quota_campaign(mvp_doc: dict, tmp_path: Path) -> None:
    from alpha_nodes.nodes.signal_scores import SignalScoresNode
    from alpha_nodes.portfolio.config import check_draw, parse_block

    check_draw(mvp_doc)  # the portfolio needs draw: {node: signal_scores}
    assert parse_block(mvp_doc) is not None
    body = {k: v for k, v in mvp_doc.items() if k != "portfolio"}  # lensgraph forbids the finance block
    path = tmp_path / "mvp.yaml"
    path.write_text(yaml.safe_dump(body))
    spec = CampaignConfig.from_yaml(path).campaign
    registry, campaigns = build_registry(), build_campaign_registry()
    population = campaigns.population(spec.population)
    assert population.selected_countries() == ["AT", "DE", "GB", "NL", "US"]  # type: ignore[attr-defined]
    assert spec.strata == ["un_subregion", "sector"]
    assert spec.quotas.mode == "nested"
    per_value = spec.quotas.levels[0].per_value or {}
    assert sum(per_value.values()) == spec.quotas.total_min  # the explicit level fills total_min exactly
    shares = {r: n / spec.quotas.total_min for r, n in per_value.items()}
    assert shares == pytest.approx({"Northern Europe": 0.3, "Western Europe": 0.3, "Northern America": 0.4})  # 30/30/40 (user 2026-12-13)
    assert spec.draw is not None and spec.draw.node in registry.names()
    assert spec.budget.max_llm_cost_usd is not None and 0 < spec.budget.max_llm_cost_usd <= 10  # pilot 0.20, live 5
    campaigns.policy(spec.acceptance)
    scores = SignalScoresNode(**body["nodes"]["signal_scores"])
    assert {e.market for e in scores.evidence} == {"GB", "DE", "NL", "AT", "US"}
    assert all(e.source for e in scores.evidence)
    assert scores.blend.pool_markets == 0.5  # cross-market IC pooling (TASK-226, user 2026-12-13)
    assert all(e.window_end < date.today() for e in scores.evidence)  # walk-forward guard at formation


def test_mvp_block_names_the_ig_account_and_its_regions(mvp_doc: dict) -> None:
    from alpha_nodes.portfolio.config import parse_block

    block = parse_block(mvp_doc)
    assert block is not None and block.account == "ig-uk"
    assert block.region_level == "un_subregion"
    assert block.region_caps == {"Northern Europe": 0.3, "Western Europe": 0.3, "Northern America": 0.4}  # 30/30/40 (user 2026-12-13)
    quota_regions = set(mvp_doc["campaign"]["quotas"]["levels"][0]["per_value"])
    assert set(block.region_caps or {}) == quota_regions  # one cap per quota region, no more, no fewer
    assert sum((block.region_caps or {}).values()) == pytest.approx(1.0)  # caps summing to 1 force the split


def test_ig_cost_file_follows_the_ig_rulings() -> None:
    from alpha_nodes.portfolio.models import CostModel

    cost = CostModel.model_validate(yaml.safe_load((RUNS / "accounts" / "ig-uk-cost.yaml").read_text()))
    assert all(fee == 0.0 for fee in cost.flat_fee.values())  # real fills showed commission 0 (user ruling 2026-12-16)
    assert not any(cost.fractional[c] for c in ("GB", "DE", "NL", "AT", "US"))  # IG UK takes whole shares only (user, 2026-12-14)
    assert cost.fx_bps == 70


def test_mvp_warmup_config_shares_the_mvp_wiring(mvp_doc: dict) -> None:
    cfg = RunConfig.from_yaml(RUNS / "mvp_warmup.yaml")
    assert cfg.targets == ["signal_scores"] and len(cfg.candidates) == 1
    warm = yaml.safe_load((RUNS / "mvp_warmup.yaml").read_text())
    for key in ("registry", "sources", "nodes"):
        assert warm[key] == mvp_doc[key]
    assert "signal_scores" in build_registry().names()


def test_mvp_peer_screens_share_the_population_screen(mvp_doc: dict) -> None:
    screen = mvp_doc["campaign"]["population"]["params"]
    assert mvp_doc["nodes"]["peer_distribution"]["screen"] == screen
    assert mvp_doc["nodes"]["fundamental_peer_distribution"]["screen"] == screen


@pytest.mark.parametrize("name", ["mvp.yaml", "mvp_live.yaml", "mvp_warmup.yaml"])
def test_mvp_earnings_yield_is_unmeasured_and_gets_no_blend_weight(name: str) -> None:
    """`earnings_yield` has no lab measurement (TASK-285, research/value-signals.md): no row is admitted, weight 0 in every market.

    The signal stays in `signals`, so its rank is still computed and shown.
    """
    from alpha_nodes.nodes.signal_scores import SignalScoresNode
    from alpha_nodes.portfolio import scoring

    scores = SignalScoresNode(**yaml.safe_load((RUNS / name).read_text())["nodes"]["signal_scores"])
    rows = [e for e in scores.evidence if e.signal_id == "earnings_yield"]
    assert {e.market for e in rows} == {"GB", "DE", "US", "NL", "AT"}
    assert all(e.status == "unmeasured" and "research/value-signals.md" in e.source for e in rows)
    assert not any(scoring._admitted(e, next(s for s in scores.signals if s.signal_id == "earnings_yield"), e.market) for e in rows)
    ids = [s.signal_id for s in scores.signals]
    assert "earnings_yield" in ids  # still ranked
    for market in {e.market for e in scores.evidence}:
        coef = scoring._coefficients(market, scores.signals, scores.evidence, scores.blend)
        assert coef[ids.index("earnings_yield")] == 0.0
        assert coef.sum() > 0  # the other signals still carry the blend


def test_shipped_value_lab_config_matches_its_pre_registration() -> None:
    """`runs/lab_value.yaml` parses and carries the registered value-lab shape (research/value-lab-preregistration.md)."""
    from alpha_nodes.evaluation.report import load_lab_config

    cfg = load_lab_config(RUNS / "lab_value.yaml")
    assert cfg.sources.providers["fundamentals"] == ["edgar", "yfinance"]
    lab = cfg.lab
    assert lab.signals == [
        "earnings_yield", "owner_earnings_yield", "ebit_ev_yield", "book_to_market", "cf_yield", "earnings_yield_5y",
    ]  # fmt: skip
    assert lab.horizons == [1, 3, 6, 12]
    assert set(lab.rankings) == {"market", "sector"}
    assert lab.quantiles == 4
    assert lab.formation_start == date(2010, 2, 1)
    assert not lab.periods  # the whole window only: EDGAR facts start about FY2008/09
    assert [m.name for m in lab.markets] == ["GB", "DE", "US_broad"]
    us = lab.markets[-1]
    assert us.symbols is not None and len(us.symbols) == len(set(us.symbols)) == 791


def test_shipped_value_quality_config_matches_its_pre_registration() -> None:
    """`runs/lab_value_quality.yaml` carries the registered arms, differences and panel (research/value-quality-preregistration.md)."""
    from alpha_nodes.evaluation.report import load_lab_config

    lab = load_lab_config(RUNS / "lab_value_quality.yaml").lab
    value = {"ey": "earnings_yield", "btm": "book_to_market", "ebitev": "ebit_ev_yield"}
    profit = {"gpa": "gross_profitability", "roic": "roic_pretax_mean"}
    assert lab.signals == [*value.values(), *profit.values()]
    expected = {
        f"{v}_{p}_{kind}": (kind, value[v], profit[p])
        for v in value for p in profit for kind in ("restricted", "conditional", "rank_sum")
    }  # fmt: skip
    assert {a.name: (a.kind, a.value, a.profitability) for a in lab.arms} == expected and len(lab.arms) == 18
    pairs = {(d.a, d.b) for d in lab.differences}
    assert len(pairs) == len(lab.differences) == 18
    assert ("ey_gpa_conditional", "ey_gpa_restricted") in pairs and ("ey_gpa_rank_sum", "ey_gpa_restricted") in pairs
    assert ("ey_roic_rank_sum", "roic_pretax_mean") in pairs
    assert lab.horizons == [1, 3, 6, 12] and set(lab.rankings) == {"market", "sector"} and lab.quantiles == 4
    assert lab.formation_start == date(2012, 2, 1) and not lab.periods
    assert [m.name for m in lab.markets] == ["GB", "DE", "US_broad"]
    reference = load_lab_config(RUNS / "lab_value.yaml").lab
    assert [m.model_dump() for m in lab.markets] == [m.model_dump() for m in reference.markets]  # TASK-286's panel and costs
