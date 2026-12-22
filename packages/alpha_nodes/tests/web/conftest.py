"""Shared M8 web fixtures: finished toy run and campaign stores (run-index database + blobs) on disk.

The builders are plain functions so later tasks can rebuild the same stores with an observer
(e.g. the event sink); the session fixtures build them once without one.
"""

import asyncio
from collections.abc import Callable

import pytest
from alpha_nodes.web.events import EventSink
from lensgraph.campaign import CampaignConfig
from lensgraph.observe import Observer
from lensgraph.store.location import StoreLocation
from pg_fixtures import location_for

from ..conftest import ToyStore, build_toy_campaign_store, build_toy_run_store  # noqa: F401  (the make_*.py scripts read them here)
from ..m7_replay import CAMPAIGN_ID, Campaign, ScriptedModel, offline_replay

FINANCE_STORE_MIN_PEERS = 4
"""`peer_distribution.min_peers` of the finance store: above any country group, so ranks are pool ranks."""

PRICE_GATE_REJECTS_AT_OR_BELOW = -1
"""The price_behaviour gate threshold of the finance store: stance -1 or less is rejected at stage[0].

The shipped configs have no stage-0 gate (TASK-165), but the web views need a stage-0 reject to
render, so the store adds this gate to the config, rejecting SAP.DE (stance -1, the bottom quartile of the pool)
and keeping the real ranked lens. The store also sets `min_peers` to `FINANCE_STORE_MIN_PEERS`, so every name is
ranked in the pool of the four others: the three UK names would otherwise be ranked in a three-member GB group.
"""


def build_finance_campaign_store(location: StoreLocation, *, observer: Observer | None = None) -> ToyStore:
    """Replay the M7 finance campaign into `location` (see `tests/m7_replay.py`).

    Outcomes: SAP.DE is rejected at the price gate (stage[0]), VOD.L at the
    `metric_gate` pre-gate (stage[1]), HSBA.L passing the quality gate (the lens abstains not_applicable on
    banks, which the gate passes) and BP.L is accepted (after review).
    """
    with offline_replay() as (_, clock):
        campaign = Campaign(location, clock, ScriptedModel())
        config = campaign.config()
        spec = config.campaign.model_dump(mode="json")
        spec["stages"][0]["gate"] = {
            "name": "lens_gate",
            "params": {"lens": "price_behaviour", "reject_at_or_below": PRICE_GATE_REJECTS_AT_OR_BELOW},
        }
        raw = config.model_dump(mode="json") | {"campaign": spec}
        raw["nodes"]["peer_distribution"]["min_peers"] = FINANCE_STORE_MIN_PEERS
        result = asyncio.run(campaign.run(CampaignConfig.model_validate(raw), observer=observer))
    assert result.campaign_id == CAMPAIGN_ID
    return ToyStore(location=location, campaign_id=result.campaign_id)


@pytest.fixture(scope="session")
def finance_campaign_store(tmp_path_factory: pytest.TempPathFactory, pg_session_dsn_factory: Callable[[], str]) -> ToyStore:
    """A finished, replayed M7 finance campaign in its own tmp store (offline, scripted model, events log).

    The `EventSink` writes event logs beside the index; the tests that read the index ignore them.
    """
    location = location_for(tmp_path_factory.mktemp("finance_campaign"), pg_session_dsn_factory())
    return build_finance_campaign_store(location, observer=EventSink(location.root))


FINANCE_STORE_FIXTURES = {"finance_campaign_store", "observed_finance"}
"""Fixtures that replay the full M7 finance campaign; tests needing one are `e2e` (see pyproject.toml)."""


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Mark every web test that depends (even transitively) on a finance campaign store as `e2e`."""
    for item in items:
        if FINANCE_STORE_FIXTURES & set(getattr(item, "fixturenames", ())):
            item.add_marker(pytest.mark.e2e)
