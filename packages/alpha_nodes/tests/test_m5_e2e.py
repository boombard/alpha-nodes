"""M5 demo gate offline: `runs/m5_price_behaviour.yaml` replayed from the recorded yfinance fixtures."""

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from alpha_nodes.providers.yfinance.history import YFHistoryPayload
from alpha_nodes.registry import build_registry
from alpha_nodes.web.views import RunView, SourceNote, build_run_view
from lensgraph import RunConfig, arun
from lensgraph.plan import NodeKey, RunResult
from lensgraph.sources import FakeClock, build_source_store
from lensgraph.store.files import FileBlobStore
from lensgraph.store.location import StoreLocation
from lensgraph.store.pg_index import PostgresRunIndex
from lensgraph.types import CandidateRef
from pg_fixtures import location_for, restore_store

from .conftest import YF_FIXTURES
from .m7_replay import StoreRun, install_peer_screens, offline_replay, peer_nodes
from .yf_replay import YFReplay

RUN_YAML = Path(__file__).parents[3] / "runs" / "m5_price_behaviour.yaml"
SYMBOLS = ["BP.L", "HSBA.L", "VOD.L", "ASML.AS", "SAP.DE", "MC.PA", "NESN.SW", "NOVO-B.CO"]
TEN_YEAR = ["SAP.DE", "MC.PA"]
NO_PROFILE = {"MC.PA"}  # no recorded profile, so no listing country to rank in
UNKNOWN = "NOSUCH.L"
COMPONENTS = {"momentum"}
CALC_NODES = {"total_return", "momentum", "price_chart"}
PEERS = {  # recorded symbols with profiles and prices, by listing country: the only peers a replay can offer
    "GB": ["BP.L", "HSBA.L", "VOD.L"], "NL": ["ASML.AS"], "DE": ["SAP.DE"], "CH": ["NESN.SW"], "DK": ["NOVO-B.CO"],
}  # fmt: skip

Runner = Callable[..., Any]

pytestmark = pytest.mark.e2e


def make_config(
    symbols: list[str], thresholds: list[float] | None = None, days: int = 700
) -> RunConfig:
    """The shipped config over `symbols`, with a price lookback that fits the 2-year fixtures."""
    cfg = RunConfig.from_yaml(RUN_YAML)
    nodes = {**peer_nodes(cfg.nodes), "prices": {"lookback_days": days}}
    if thresholds is not None:
        nodes["price_behaviour"] = {"thresholds": thresholds}
    return cfg.model_copy(
        update={"candidates": [CandidateRef(id=s) for s in symbols], "nodes": nodes}
    )


def prepare_replay(replay: YFReplay) -> None:
    """SAP.DE and MC.PA replay their 10-year recordings; the peer screens list the recorded `PEERS` only."""
    install_peer_screens(replay, PEERS)
    for symbol in TEN_YEAR:
        replay.histories[symbol] = YFHistoryPayload.model_validate_json(
            (YF_FIXTURES / f"prices_{symbol}_10y.json").read_text()
        )


@pytest.fixture
def ten_year(replay: YFReplay) -> None:
    """The ten-year recordings for the function-scoped `replay`."""
    prepare_replay(replay)


async def _run_config(
    store: StoreLocation,
    clock: FakeClock,
    symbols: list[str] = [*SYMBOLS, UNKNOWN],  # noqa: B006
    thresholds: list[float] | None = None,
    days: int = 700,
) -> RunResult:
    """Run the shipped config over `symbols` on the fake clock into `store` (the same store every call)."""
    cfg = make_config(symbols, thresholds, days)
    assert cfg.sources is not None
    sources = build_source_store(cfg.sources, store, clock=clock)
    try:
        return await arun(cfg, build_registry(), store=store, services={"sources": sources})
    finally:
        sources.close()


@pytest.fixture
def run_once(store_location: StoreLocation, clock: FakeClock, replay: YFReplay, ten_year: None) -> Runner:
    """Run the config on the fake clock into `store_location` (the same store every call)."""

    async def run(
        symbols: list[str] = [*SYMBOLS, UNKNOWN],  # noqa: B006
        thresholds: list[float] | None = None,
        days: int = 700,
    ) -> RunResult:
        return await _run_config(store_location, clock, symbols, thresholds, days)

    return run


@pytest.fixture(scope="module")
def default_run(tmp_path_factory: pytest.TempPathFactory, pg_session_dsn_factory: Callable[[], str]) -> StoreRun:
    """The default run, replayed once; read-only tests share it and re-run tests copy its store."""
    location = location_for(tmp_path_factory.mktemp("m5_default"), pg_session_dsn_factory())
    with offline_replay() as (replay, clock):
        prepare_replay(replay)
        return StoreRun(location=location, result=asyncio.run(_run_config(location, clock)))


def node_results(result: RunResult, name: str) -> dict[str | None, Any]:
    """The `NodeResult` of node `name` by candidate."""
    return {k.candidate: r for k, r in result.results.items() if k.name == name}


def test_every_candidate_gets_a_price_behaviour_verdict(default_run: StoreRun) -> None:
    result = default_run.result
    assert result.status == "ok"
    dossiers = node_results(result, "dossier")
    assert set(dossiers) == {*SYMBOLS, UNKNOWN}
    assert all(r.status == "ok" for r in dossiers.values())
    for symbol in SYMBOLS:
        verdict = result.values[NodeKey(name="price_behaviour", candidate=symbol)]
        if symbol in NO_PROFILE:  # no recorded profile: no listing country, so no rank (never a placeholder)
            assert verdict.status == "abstained"
            assert verdict.error == "listing country unknown for exchange (none)"
            continue
        assert verdict.status == "ok"
        assert set(verdict.components) == COMPONENTS
        assert verdict.conviction == "low"
        assert verdict.stance in (-1, 0, 1)
    unknown = result.values[NodeKey(name="price_behaviour", candidate=UNKNOWN)]
    assert unknown.status != "ok"


@pytest.fixture(scope="module")
def ten_year_run(tmp_path_factory: pytest.TempPathFactory, pg_session_dsn_factory: Callable[[], str]) -> StoreRun:
    """`TEN_YEAR` over the full ten-year lookback: the 700-day `default_run` has no ten-year window."""
    location = location_for(tmp_path_factory.mktemp("m5_ten_year"), pg_session_dsn_factory())
    with offline_replay() as (replay, clock):
        prepare_replay(replay)
        return StoreRun(location=location, result=asyncio.run(_run_config(location, clock, TEN_YEAR, days=3653)))


def test_ten_year_symbols_get_a_full_verdict(ten_year_run: StoreRun) -> None:
    for symbol in set(TEN_YEAR) - NO_PROFILE:
        verdict = ten_year_run.result.values[NodeKey(name="price_behaviour", candidate=symbol)]
        assert verdict.status == "ok"
        assert set(verdict.components) == COMPONENTS


async def test_threshold_change_recomputes_only_lens_and_aggregator(
    run_once: Runner, replay: YFReplay, default_run: StoreRun, store_location: StoreLocation
) -> None:
    restore_store(default_run.location, store_location)  # re-run over the default run's store
    first = default_run.result
    second = await run_once(thresholds=[-0.3, -0.1, 0.1, 0.3])
    assert replay.calls == []
    for key, result in second.results.items():
        if key.name == "price_behaviour":
            assert not result.cache_hit, key  # its params are in the memo key
        elif key.name == "dossier":
            lens = second.results[NodeKey(name="price_behaviour", candidate=key.candidate)]
            changed = (
                lens.output_hash
                != first.results[
                    NodeKey(name="price_behaviour", candidate=key.candidate)
                ].output_hash
            )
            assert result.cache_hit != changed, key  # reruns exactly when its lens verdict changed
        else:
            # Calc nodes are deliberately not memoized (price_calcs docstring): they re-execute
            # but reproduce identical outputs, so nothing upstream of the lens is invalidated.
            assert result.output_hash == first.results[key].output_hash, key
    assert not any(r.cache_hit for k, r in second.results.items() if k.name in CALC_NODES)
    assert any(
        r.output_hash != first.results[k].output_hash
        for k, r in second.results.items()
        if k.name == "dossier"
    )
    # Same thresholds again: the lens and the aggregator are served from the memo cache.
    third = await run_once(thresholds=[-0.3, -0.1, 0.1, 0.3])
    assert all(
        r.cache_hit for k, r in third.results.items() if k.name in ("price_behaviour", "dossier")
    )


RUN_SOURCE = SourceNote(origin="index", live=False, stalled=False, last_activity=None, note=None)


@pytest.fixture
def run_view(default_run: StoreRun) -> RunView:
    """The `RunView` of the default run."""
    index = PostgresRunIndex.open(default_run.location.index_dsn)
    try:
        return build_run_view(
            default_run.result.run_id,
            index,
            FileBlobStore(default_run.location.blobs_dir),
            source=RUN_SOURCE,
        )
    finally:
        index.close()


def test_report_has_chart_and_metric_cites(run_view: RunView) -> None:
    candidate = next(c for c in run_view.candidates if c.id == "BP.L")
    cited = [
        {cite: run_view.cited[ref] for cite, ref in claim.cites.items() if ref is not None}
        for claim in candidate.claims
    ]
    momentum = next(c for c in cited if "momentum.total_return" in c)
    chart = next(v for cite, v in momentum.items() if cite.startswith("price_chart"))
    assert chart.kind == "chart"
    assert chart.chart is not None and len(chart.chart.x) > 100
    assert momentum["momentum.total_return"].kind == "field"
