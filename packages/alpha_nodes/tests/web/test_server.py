"""The read-only web server: lists, source selection, cache, finance routes, glossary, static bundle.

See documentation/design/frontend.md, Server and Events log (which source wins). Stores are the
TASK-95 toy builders (with `EventSink` as observer where a log is needed) and a finance campaign
replayed with an observer; "log only" stores are copies whose run-index database is empty.
"""

import json
import shutil
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from alpha_nodes.glossary import FINANCE_GLOSSARY_DIR
from alpha_nodes.web import routes
from alpha_nodes.web.events import EventSink, campaign_log_path, last_activity
from alpha_nodes.web.finance.models import CampaignTable, CompanyView
from alpha_nodes.web.server import app as app_module
from alpha_nodes.web.server import generic as generic_module
from alpha_nodes.web.server.access import UnknownId, check_id
from alpha_nodes.web.server.app import create_app
from alpha_nodes.web.server.glossary import (
    GlossarySidecar,
    read_glossary_snapshot,
    write_glossary_snapshot,
)
from alpha_nodes.web.views import CampaignListItem, CampaignView, RunListItem, build_campaign_view
from alpha_nodes.web.views.models import STALL_AFTER
from fastapi.testclient import TestClient
from lensgraph.glossary import Glossary, GlossaryExport
from lensgraph.store.files import FileBlobStore
from lensgraph.store.location import StoreLocation
from lensgraph.store.pg_index import PostgresRunIndex
from pg_fixtures import clone_database, execute_sql, location_for

from ..conftest import ToyStore, build_toy_campaign_store, build_toy_run_store
from ..m7_replay import CAMPAIGN_ID

Clock = Callable[[], datetime]


def client_for(store: StoreLocation, clock: Clock | None = None) -> TestClient:
    """A test client over `create_app(store)`, optionally with a fake clock."""
    return TestClient(create_app(store, clock=clock) if clock else create_app(store))


def route(template: str, **ids: str) -> str:
    """Fill a `routes` path template."""
    return template.format(**ids)


def without_source(payload: Any) -> Any:
    """A JSON view minus its `source` note (log and index views differ only there)."""
    return {k: v for k, v in payload.items() if k != "source"}


StoreCopy = Callable[..., StoreLocation]


@pytest.fixture
def store_copy(pg_dsn_factory: Callable[[], str]) -> StoreCopy:
    """`store_copy(src, dst, index=True, logs=True)`: a copy of a store at `dst`, leaving out its index and/or events logs.

    Without the index the copy gets a new, empty run-index database (a "log only" store) over the same source database.
    """

    def copy(src: StoreLocation, dst: Path, *, index: bool = True, logs: bool = True) -> StoreLocation:
        skip = [] if logs else ["events.jsonl"]
        shutil.copytree(src.root, dst, ignore=shutil.ignore_patterns(*skip))
        if index:
            return location_for(dst, clone_database(src.index_dsn))
        return src.model_copy(update={"root": dst, "raw_blobs": dst / "raw", "index_dsn": pg_dsn_factory()})

    return copy


@pytest.fixture(scope="module")
def observed_toy(tmp_path_factory: pytest.TempPathFactory, pg_session_dsn_factory: Callable[[], str]) -> ToyStore:
    """One store holding a stand-alone toy run and a toy campaign, both with events logs."""
    location = location_for(tmp_path_factory.mktemp("server_toy"), pg_session_dsn_factory())
    run = build_toy_run_store(location, observer=EventSink(location.root))
    campaign = build_toy_campaign_store(location, observer=EventSink(location.root))
    return ToyStore(location=location, run_id=run.run_id, campaign_id=campaign.campaign_id)


@pytest.fixture
def observed_finance(finance_campaign_store: ToyStore) -> ToyStore:
    """The replayed M7 finance campaign with an events log (the session store, built with an `EventSink`)."""
    return finance_campaign_store


def test_campaigns_and_runs_lists(observed_toy: ToyStore, tmp_path: Path, store_copy) -> None:
    root = store_copy(observed_toy.location, tmp_path / "s", logs=False)
    client = client_for(root)

    campaigns = [CampaignListItem.model_validate(c) for c in client.get(routes.CAMPAIGNS).json()]
    runs = [RunListItem.model_validate(r) for r in client.get(routes.RUNS).json()]

    assert [c.campaign_id for c in campaigns] == [observed_toy.campaign_id]
    by_id = {r.run_id: r.campaign_id for r in runs}
    assert by_id[observed_toy.run_id or ""] is None
    campaign_runs = {run_id for run_id, cid in by_id.items() if cid == observed_toy.campaign_id}
    assert len(campaign_runs) >= 2 and set(by_id) == campaign_runs | {observed_toy.run_id}


def test_campaign_view_route_from_index(observed_toy: ToyStore, tmp_path: Path, store_copy) -> None:
    root = store_copy(observed_toy.location, tmp_path / "s", logs=False)
    cid = observed_toy.campaign_id or ""

    response = client_for(root).get(route(routes.CAMPAIGN, campaign_id=cid))

    assert response.status_code == 200
    view = CampaignView.model_validate(response.json())
    assert view.source.origin == "index" and not view.source.live and view.source.note is None
    index = PostgresRunIndex.open(root.index_dsn)
    try:
        expected = build_campaign_view(cid, index, index, FileBlobStore(root.blobs_dir), source=view.source)
    finally:
        index.close()
    assert view == expected


def test_views_from_log_equal_views_from_index(
    observed_toy: ToyStore, observed_finance: ToyStore, tmp_path: Path, store_copy
) -> None:
    pairs = [
        (observed_toy, [
            route(routes.CAMPAIGN, campaign_id=observed_toy.campaign_id or ""),
            route(routes.RUN, run_id=observed_toy.run_id or ""),
        ]),
        (observed_finance, [
            route(routes.CAMPAIGN, campaign_id=CAMPAIGN_ID),
            route(routes.CAMPAIGN_TABLE, campaign_id=CAMPAIGN_ID),
            route(routes.COMPANY, campaign_id=CAMPAIGN_ID, candidate="BP.L"),
            route(routes.COMPANY, campaign_id=CAMPAIGN_ID, candidate="ASML.AS"),
        ]),
    ]
    for n, (store, paths) in enumerate(pairs):
        from_index = client_for(store_copy(store.location, tmp_path / f"i{n}", logs=False))
        from_log = client_for(store_copy(store.location, tmp_path / f"l{n}", index=False))
        for path in paths:
            a, b = from_index.get(path), from_log.get(path)
            assert (a.status_code, b.status_code) == (200, 200), path
            assert a.json()["source"]["origin"] == "index" and b.json()["source"]["origin"] == "log"
            assert without_source(a.json()) == without_source(b.json()), path


def test_lists_include_campaigns_and_runs_known_only_from_logs(observed_toy: ToyStore, tmp_path: Path, store_copy) -> None:
    client = client_for(store_copy(observed_toy.location, tmp_path / "s", index=False))

    campaigns = client.get(routes.CAMPAIGNS).json()
    runs = client.get(routes.RUNS).json()

    assert [c["campaign_id"] for c in campaigns] == [observed_toy.campaign_id]
    assert {r["run_id"]: r["campaign_id"] for r in runs}[observed_toy.run_id or ""] is None
    assert any(r["campaign_id"] == observed_toy.campaign_id for r in runs)


def test_unknown_ids_are_404(observed_toy: ToyStore) -> None:
    client = client_for(observed_toy.location)

    assert client.get(route(routes.CAMPAIGN, campaign_id="nope")).status_code == 404
    assert client.get(route(routes.RUN, run_id="nope")).status_code == 404
    assert client.get(route(routes.CAMPAIGN_GLOSSARY, campaign_id="nope")).status_code == 404


def _set_running(store: StoreLocation) -> None:
    """Make the index say every campaign and run is still running."""
    execute_sql(store.index_dsn, "UPDATE campaigns SET status = 'running', finished_at = NULL, result_hash = NULL")
    execute_sql(store.index_dsn, "UPDATE runs SET status = 'running', finished_at = NULL")


def test_running_campaign_without_log_note(observed_toy: ToyStore, tmp_path: Path, store_copy) -> None:
    root = store_copy(observed_toy.location, tmp_path / "s", logs=False)
    _set_running(root)
    cid = observed_toy.campaign_id or ""

    response = client_for(root).get(route(routes.CAMPAIGN, campaign_id=cid))

    assert response.status_code == 200
    source = response.json()["source"]
    assert (source["origin"], source["live"], source["note"]) == ("index", False, "running, no live data")
    assert response.json()["status"] == "running"


def log_only_running(store: ToyStore, tmp_path: Path, store_copy: StoreCopy) -> StoreLocation:
    """A log-only copy whose campaign log lacks its finish event (the campaign is still running)."""
    root = store_copy(store.location, tmp_path / "running", index=False)
    path = campaign_log_path(root.root, store.campaign_id or "")
    lines = path.read_text().splitlines()
    assert json.loads(lines[-1])["kind"] == "campaign_finished"
    path.write_text("\n".join(lines[:-1]) + "\n")
    return root


def test_stalled_flag(observed_toy: ToyStore, tmp_path: Path, store_copy: StoreCopy) -> None:
    root = log_only_running(observed_toy, tmp_path, store_copy)
    cid = observed_toy.campaign_id or ""
    last = last_activity(campaign_log_path(root.root, cid))
    assert last is not None
    url = route(routes.CAMPAIGN, campaign_id=cid)

    fresh = client_for(root, lambda: last + timedelta(seconds=5)).get(url).json()["source"]
    stale = client_for(root, lambda: last + STALL_AFTER + timedelta(seconds=1)).get(url).json()["source"]

    assert (fresh["origin"], fresh["live"], fresh["stalled"]) == ("log", True, False)
    assert (stale["origin"], stale["live"], stale["stalled"]) == ("log", True, True)
    assert datetime.fromisoformat(stale["last_activity"]) == last.astimezone(UTC)


def test_finished_views_cached(observed_toy: ToyStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, store_copy) -> None:
    root = store_copy(observed_toy.location, tmp_path / "s", logs=False)
    calls: list[str] = []
    real = generic_module.build_campaign_view

    def counting(*args: Any, **kwargs: Any) -> CampaignView:
        calls.append(args[0])
        return real(*args, **kwargs)

    monkeypatch.setattr(generic_module, "build_campaign_view", counting)
    client = client_for(root)
    url = route(routes.CAMPAIGN, campaign_id=observed_toy.campaign_id or "")

    first, second = client.get(url), client.get(url)

    assert first.json() == second.json()
    assert calls == [observed_toy.campaign_id]


def test_running_views_not_cached(
    observed_toy: ToyStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, store_copy: StoreCopy
) -> None:
    root = log_only_running(observed_toy, tmp_path, store_copy)
    calls: list[str] = []
    real = generic_module.build_campaign_view

    def counting(*args: Any, **kwargs: Any) -> CampaignView:
        calls.append(args[0])
        return real(*args, **kwargs)

    monkeypatch.setattr(generic_module, "build_campaign_view", counting)
    client = client_for(root)
    url = route(routes.CAMPAIGN, campaign_id=observed_toy.campaign_id or "")

    client.get(url)
    client.get(url)

    assert len(calls) == 2


def test_table_and_company_routes(observed_finance: ToyStore) -> None:
    client = client_for(observed_finance.location)

    table = client.get(route(routes.CAMPAIGN_TABLE, campaign_id=CAMPAIGN_ID))
    company = client.get(route(routes.COMPANY, campaign_id=CAMPAIGN_ID, candidate="BP.L"))
    unknown = client.get(route(routes.COMPANY, campaign_id=CAMPAIGN_ID, candidate="NOPE.X"))
    unknown_campaign = client.get(route(routes.CAMPAIGN_TABLE, campaign_id="nope"))

    assert table.status_code == 200 and company.status_code == 200
    assert {r.candidate for r in CampaignTable.model_validate(table.json()).rows} >= {"BP.L", "ASML.AS"}
    assert CompanyView.model_validate(company.json()).source.origin == "index"
    assert unknown.status_code == 404 and unknown_campaign.status_code == 404


def test_glossary_routes(observed_toy: ToyStore, tmp_path: Path, store_copy) -> None:
    root = store_copy(observed_toy.location, tmp_path / "s")
    cid = observed_toy.campaign_id or ""
    current = Glossary.load(FINANCE_GLOSSARY_DIR).export()
    snapshot = GlossaryExport(
        schema_version=current.schema_version, content_hash="snapshot-hash", entries=current.entries[:2]
    )
    client = client_for(root)

    now = client.get(routes.GLOSSARY)
    before = client.get(route(routes.CAMPAIGN_GLOSSARY, campaign_id=cid))
    sidecar = write_glossary_snapshot(root.root, "campaigns", cid, snapshot, FileBlobStore(root.blobs_dir))
    after = client.get(route(routes.CAMPAIGN_GLOSSARY, campaign_id=cid))
    by_hash = client.get(route(routes.GLOSSARY_SNAPSHOT, content_hash="snapshot-hash"))
    missing = client.get(route(routes.GLOSSARY_SNAPSHOT, content_hash="no-such-hash"))

    assert GlossaryExport.model_validate(now.json()) == current
    assert before.headers["X-Glossary-Origin"] == "current"
    assert GlossaryExport.model_validate(before.json()) == current
    assert sidecar == GlossarySidecar(content_hash="snapshot-hash", blob_hash=sidecar.blob_hash)
    assert after.headers["X-Glossary-Origin"] == "snapshot"
    assert GlossaryExport.model_validate(after.json()) == snapshot
    assert GlossaryExport.model_validate(by_hash.json()) == snapshot
    assert missing.status_code == 404


def test_run_glossary_route(observed_toy: ToyStore, tmp_path: Path, store_copy) -> None:
    root = store_copy(observed_toy.location, tmp_path / "s")
    rid = observed_toy.run_id or ""
    current = Glossary.load(FINANCE_GLOSSARY_DIR).export()
    snapshot = GlossaryExport(
        schema_version=current.schema_version, content_hash="run-snapshot", entries=current.entries[:2]
    )
    client = client_for(root)

    before = client.get(route(routes.RUN_GLOSSARY, run_id=rid))
    write_glossary_snapshot(root.root, "runs", rid, snapshot, FileBlobStore(root.blobs_dir))
    after = client.get(route(routes.RUN_GLOSSARY, run_id=rid))
    unknown = client.get(route(routes.RUN_GLOSSARY, run_id="nope"))

    assert before.headers["X-Glossary-Origin"] == "current"
    assert GlossaryExport.model_validate(before.json()) == current
    assert after.headers["X-Glossary-Origin"] == "snapshot"
    assert GlossaryExport.model_validate(after.json()) == snapshot
    assert unknown.status_code == 404


def test_root_serves_bundle_or_503(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, store_location: StoreLocation) -> None:
    bundle = tmp_path / "index.html"
    monkeypatch.setattr(app_module, "BUNDLE", bundle)
    client = client_for(store_location)

    missing = client.get("/")
    bundle.write_text("<html>app</html>")
    served = client.get("/")

    assert missing.status_code == 503
    assert missing.json() == {
        "detail": "app bundle not built (run pnpm -C packages/alpha-nodes-ui bundle)"
    }
    assert served.status_code == 200 and served.text == "<html>app</html>"
    assert served.headers["content-type"].startswith("text/html")


@pytest.mark.parametrize("bad", ["", ".", "..", "a/b", "a\\b"])
def test_check_id_rejects_non_segments(bad: str) -> None:
    with pytest.raises(UnknownId):
        check_id(bad)


@pytest.mark.parametrize("bad", ["..", "a/b"])
def test_glossary_snapshot_paths_reject_bad_ids(tmp_path: Path, bad: str) -> None:
    blobs = FileBlobStore(tmp_path / "blobs")
    export = Glossary.load(FINANCE_GLOSSARY_DIR).export()

    with pytest.raises(UnknownId):
        read_glossary_snapshot(tmp_path, "campaigns", bad, blobs)
    with pytest.raises(UnknownId):
        write_glossary_snapshot(tmp_path, "runs", bad, export, blobs)
