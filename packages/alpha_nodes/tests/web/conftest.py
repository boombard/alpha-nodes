"""Shared M8 web fixtures: finished toy run and campaign stores (index + blobs) on disk.

The builders are plain functions so later tasks can rebuild the same stores with an observer
(e.g. the event sink); the session fixtures build them once without one.
"""

import asyncio
from pathlib import Path

import pytest
from alpha_nodes.web.events import EventSink
from lensgraph.campaign import CampaignConfig
from lensgraph.observe import Observer

from ..conftest import ToyStore, build_toy_campaign_store, build_toy_run_store  # noqa: F401  (the make_*.py scripts read them here)
from ..m7_replay import CAMPAIGN_ID, Campaign, ScriptedModel, offline_replay

RISK_WEIGHTS = {"volatility": 1.0, "drawdown": 1.0}
"""Opts the zero-weight risk components back into price_behaviour's score for the finance store.

With momentum alone every recorded name but SAP.DE is at stance 2; adding the risk components
restores the spread the web tests were written against (ASML.AS 0, SAP.DE -1, the UK names above 0).
"""

PRICE_GATE_REJECTS_AT_OR_BELOW = 0
"""The price_behaviour gate threshold of the finance store: stance 0 or less is rejected at stage[0].

The shipped configs have no stage-0 gate (TASK-165), but the web views need a stage-0 reject to
render, so the store adds this gate to the config, rejecting ASML.AS and SAP.DE (stance 0) and
keeping the real deterministic lens (see `RISK_WEIGHTS`).
"""


def build_finance_campaign_store(root: Path, *, observer: Observer | None = None) -> ToyStore:
    """Replay the M7 finance campaign into `root` (see `tests/m7_replay.py`).

    Outcomes: ASML.AS and SAP.DE are rejected at the price gate (stage[0]), VOD.L at the
    `metric_gate` pre-gate (stage[1]), HSBA.L at the quality gate (stage[2]: the lens abstains on
    banks) and BP.L is accepted (after review).
    """
    with offline_replay() as (_, clock):
        campaign = Campaign(root, clock, ScriptedModel())
        config = campaign.config()
        spec = config.campaign.model_dump(mode="json")
        spec["stages"][0]["gate"] = {
            "name": "lens_gate",
            "params": {"lens": "price_behaviour", "reject_at_or_below": PRICE_GATE_REJECTS_AT_OR_BELOW},
        }
        raw = config.model_dump(mode="json") | {"campaign": spec}
        raw["nodes"] = {**raw["nodes"], "price_behaviour": {"weight_overrides": RISK_WEIGHTS}}
        result = asyncio.run(campaign.run(CampaignConfig.model_validate(raw), observer=observer))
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
