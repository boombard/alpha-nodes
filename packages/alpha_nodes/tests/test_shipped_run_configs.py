"""The shipped milestone run configs (`runs/m4..m7`) load, validate and name real nodes (no replay, no store)."""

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
