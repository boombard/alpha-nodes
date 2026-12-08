"""Shared M8 web fixtures: finished toy run and campaign stores (index + blobs) on disk.

The builders are plain functions so later tasks can rebuild the same stores with an observer
(e.g. the event sink); the session fixtures build them once without one.
"""

import asyncio
from pathlib import Path

import pytest
from alpha_nodes.web.events import EventSink
from lensgraph.observe import Observer

from ..conftest import ToyStore, build_toy_campaign_store, build_toy_run_store  # noqa: F401  (the make_*.py scripts read them here)
from ..m7_replay import CAMPAIGN_ID, Campaign, ScriptedModel, offline_replay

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
    """A finished, replayed M7 finance campaign in its own tmp store (offline, scripted model, events log).

    The `EventSink` writes event logs beside the index; the tests that read the index ignore them.
    """
    root = tmp_path_factory.mktemp("finance_campaign")
    return build_finance_campaign_store(root, observer=EventSink(root))


FINANCE_STORE_FIXTURES = {"finance_campaign_store", "observed_finance"}
"""Fixtures that replay the full M7 finance campaign; tests needing one are `e2e` (see pyproject.toml)."""


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Mark every web test that depends (even transitively) on a finance campaign store as `e2e`."""
    for item in items:
        if FINANCE_STORE_FIXTURES & set(getattr(item, "fixturenames", ())):
            item.add_marker(pytest.mark.e2e)
