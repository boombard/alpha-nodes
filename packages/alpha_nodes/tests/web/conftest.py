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
