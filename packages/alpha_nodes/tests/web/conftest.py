"""Shared M8 web fixtures: finished toy run and campaign stores (index + blobs) on disk.

The builders are plain functions so later tasks can rebuild the same stores with an observer
(e.g. the event sink); the session fixtures build them once without one.
"""

import asyncio
from pathlib import Path

import pytest
from campaign_helpers import (  # pyright: ignore[reportMissingImports]
    RejectIds,
    _config,
    _registry,
    _services,
)
from lensgraph import RunConfig, arun
from lensgraph.campaign import CampaignRegistry, acampaign, default_campaign_registry
from lensgraph.observe import Observer
from pydantic import BaseModel
from toy.population import ToyPopulation  # pyright: ignore[reportMissingImports]
from toy.registry import build_registry, build_services  # pyright: ignore[reportMissingImports]

from ..m7_replay import CAMPAIGN_ID, Campaign, ScriptedModel, offline_replay

TOY_RUN_YAML = Path(__file__).parents[3] / "lensgraph" / "tests" / "toy" / "toy_run.yaml"


class ToyStore(BaseModel):
    """A finished toy store: `root` holds `index.duckdb` and `blobs/`; ids name its run/campaign."""

    root: Path
    run_id: str | None = None
    campaign_id: str | None = None


def build_toy_run_store(root: Path, *, observer: Observer | None = None) -> ToyStore:
    """Run the lensgraph toy panel (`toy/toy_run.yaml`, scripted model) into `root`."""
    config = RunConfig.from_yaml(TOY_RUN_YAML)
    result = asyncio.run(
        arun(config, build_registry(), store_root=root, services=build_services(), observer=observer)
    )
    return ToyStore(root=root, run_id=result.run_id)


def build_toy_campaign_store(root: Path, *, observer: Observer | None = None) -> ToyStore:
    """Run a toy campaign into `root`: a gate stage that rejects `archaeon-1`, then acceptance."""
    campaigns: CampaignRegistry = default_campaign_registry()
    campaigns.register_population(ToyPopulation)
    campaigns.register_policy(RejectIds)
    result = asyncio.run(
        acampaign(
            _config(reject_at_gate=["archaeon-1"], total_min=3, batch_size=4),
            _registry(), campaigns, store_root=root, services=_services(), observer=observer,
        )
    )
    return ToyStore(root=root, campaign_id=result.campaign_id)


@pytest.fixture(scope="session")
def toy_run_store(tmp_path_factory: pytest.TempPathFactory) -> ToyStore:
    """A finished toy run in its own tmp store."""
    return build_toy_run_store(tmp_path_factory.mktemp("toy_run"))


@pytest.fixture(scope="session")
def toy_campaign_store(tmp_path_factory: pytest.TempPathFactory) -> ToyStore:
    """A finished toy campaign in its own tmp store."""
    return build_toy_campaign_store(tmp_path_factory.mktemp("toy_campaign"))


PRICE_GATE_REJECTS_AT_OR_BELOW = 0
"""The price_behaviour gate threshold of the finance store: stance 0 or less is rejected at stage[0].

The shipped config rejects -1 or less; with the recorded prices that rejects nobody, so the store
raises it to reject ASML.AS and SAP.DE (stance 0), keeping the real deterministic lens.
"""


def build_finance_campaign_store(root: Path, *, observer: Observer | None = None) -> ToyStore:
    """Replay the M7 finance campaign into `root` (see `tests/m7_replay.py`).

    Outcomes: ASML.AS and SAP.DE are rejected at the price gate (stage[0]), VOD.L at the
    `metric_gate` pre-gate (stage[1]), HSBA.L at the quality gate (stage[2]: the lens abstains on
    banks) and BP.L is accepted (after review).
    """
    with offline_replay() as (_, clock):
        campaign = Campaign(root, clock, ScriptedModel())
        spec = campaign.config().campaign.model_dump(mode="json")
        spec["stages"][0]["gate"]["params"]["reject_at_or_below"] = PRICE_GATE_REJECTS_AT_OR_BELOW
        result = asyncio.run(campaign.run(campaign.config(stages=spec["stages"]), observer=observer))
    assert result.campaign_id == CAMPAIGN_ID
    return ToyStore(root=root, campaign_id=result.campaign_id)


@pytest.fixture(scope="session")
def finance_campaign_store(tmp_path_factory: pytest.TempPathFactory) -> ToyStore:
    """A finished, replayed M7 finance campaign in its own tmp store (offline, scripted model)."""
    return build_finance_campaign_store(tmp_path_factory.mktemp("finance_campaign"))
