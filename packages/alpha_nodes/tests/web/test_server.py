"""The read-only web server: lists, source selection, cache, finance routes, glossary, static bundle.

See documentation/design/frontend.md, Server and Events log (which source wins). Stores are the
TASK-95 toy builders (with `EventSink` as observer where a log is needed) and a finance campaign
replayed with an observer; "log only" stores are copies without `index.duckdb`.
"""

import json
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb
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
from lensgraph.store.duckdb_index import DuckDBRunIndex
from lensgraph.store.files import FileBlobStore

from ..m7_replay import CAMPAIGN_ID
from .conftest import (
    ToyStore,
    build_finance_campaign_store,
    build_toy_campaign_store,
    build_toy_run_store,
)

Clock = Callable[[], datetime]


def client_for(root: Path, clock: Clock | None = None) -> TestClient:
    """A test client over `create_app(root)`, optionally with a fake clock."""
    return TestClient(create_app(root, clock=clock) if clock else create_app(root))


def route(template: str, **ids: str) -> str:
    """Fill a `routes` path template."""
    return template.format(**ids)


def without_source(payload: Any) -> Any:
    """A JSON view minus its `source` note (log and index views differ only there)."""
    return {k: v for k, v in payload.items() if k != "source"}


def copy_store(src: Path, dst: Path, *, index: bool = True, logs: bool = True) -> Path:
    """Copy a store directory, leaving out the index and/or the events logs."""
    skip = [] if index else ["index.duckdb", "index.duckdb.wal"]
    skip += [] if logs else ["events.jsonl"]
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(*skip))
    return dst


@contextmanager
def holding(path: Path) -> Iterator[None]:
    """Another process holds `path` open for writing, as a running campaign holds the index."""
    holder = subprocess.Popen(
        [sys.executable, "-c",
         "import duckdb, sys, time; c = duckdb.connect(sys.argv[1]); print('ready', flush=True); time.sleep(60)",
         str(path)],
        stdout=subprocess.PIPE, text=True,
    )  # fmt: skip
    try:
        assert holder.stdout is not None and holder.stdout.readline().strip() == "ready"
        yield
    finally:
        holder.kill()
        holder.wait()


@pytest.fixture(scope="module")
def observed_toy(tmp_path_factory: pytest.TempPathFactory) -> ToyStore:
    """One store holding a stand-alone toy run and a toy campaign, both with events logs."""
    root = tmp_path_factory.mktemp("server_toy")
    run = build_toy_run_store(root, observer=EventSink(root))
    campaign = build_toy_campaign_store(root, observer=EventSink(root))
    return ToyStore(root=root, run_id=run.run_id, campaign_id=campaign.campaign_id)


@pytest.fixture(scope="module")
def observed_finance(tmp_path_factory: pytest.TempPathFactory) -> ToyStore:
    """The replayed M7 finance campaign with an events log."""
    root = tmp_path_factory.mktemp("server_finance")
    return build_finance_campaign_store(root, observer=EventSink(root))


def test_campaigns_and_runs_lists(observed_toy: ToyStore, tmp_path: Path) -> None:
    root = copy_store(observed_toy.root, tmp_path / "s", logs=False)
    client = client_for(root)

    campaigns = [CampaignListItem.model_validate(c) for c in client.get(routes.CAMPAIGNS).json()]
    runs = [RunListItem.model_validate(r) for r in client.get(routes.RUNS).json()]

    assert [c.campaign_id for c in campaigns] == [observed_toy.campaign_id]
    by_id = {r.run_id: r.campaign_id for r in runs}
    assert by_id[observed_toy.run_id or ""] is None
    campaign_runs = {run_id for run_id, cid in by_id.items() if cid == observed_toy.campaign_id}
    assert len(campaign_runs) >= 2 and set(by_id) == campaign_runs | {observed_toy.run_id}


def test_campaign_view_route_from_index(observed_toy: ToyStore, tmp_path: Path) -> None:
    root = copy_store(observed_toy.root, tmp_path / "s", logs=False)
    cid = observed_toy.campaign_id or ""

    response = client_for(root).get(route(routes.CAMPAIGN, campaign_id=cid))

    assert response.status_code == 200
    view = CampaignView.model_validate(response.json())
    assert view.source.origin == "index" and not view.source.live and view.source.note is None
    index = DuckDBRunIndex.open_read_only(root / "index.duckdb")
    try:
        expected = build_campaign_view(cid, index, index, FileBlobStore(root / "blobs"), source=view.source)
    finally:
        index.close()
    assert view == expected


def test_views_from_log_equal_views_from_index(
    observed_toy: ToyStore, observed_finance: ToyStore, tmp_path: Path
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
        from_index = client_for(copy_store(store.root, tmp_path / f"i{n}", logs=False))
        from_log = client_for(copy_store(store.root, tmp_path / f"l{n}", index=False))
        for path in paths:
            a, b = from_index.get(path), from_log.get(path)
            assert (a.status_code, b.status_code) == (200, 200), path
            assert a.json()["source"]["origin"] == "index" and b.json()["source"]["origin"] == "log"
            assert without_source(a.json()) == without_source(b.json()), path


def test_lists_include_campaigns_and_runs_known_only_from_logs(observed_toy: ToyStore, tmp_path: Path) -> None:
    client = client_for(copy_store(observed_toy.root, tmp_path / "s", index=False))

    campaigns = client.get(routes.CAMPAIGNS).json()
    runs = client.get(routes.RUNS).json()

    assert [c["campaign_id"] for c in campaigns] == [observed_toy.campaign_id]
    assert {r["run_id"]: r["campaign_id"] for r in runs}[observed_toy.run_id or ""] is None
    assert any(r["campaign_id"] == observed_toy.campaign_id for r in runs)


def test_locked_index_serves_from_log(observed_toy: ToyStore, tmp_path: Path) -> None:
    cid = observed_toy.campaign_id or ""
    with_logs = copy_store(observed_toy.root, tmp_path / "with_logs")
    without_logs = copy_store(observed_toy.root, tmp_path / "without_logs", logs=False)

    with holding(with_logs / "index.duckdb"):
        ok = client_for(with_logs).get(route(routes.CAMPAIGN, campaign_id=cid))
        run = client_for(with_logs).get(route(routes.RUN, run_id=observed_toy.run_id or ""))
    with holding(without_logs / "index.duckdb"):
        busy = client_for(without_logs).get(route(routes.CAMPAIGN, campaign_id=cid))

    assert ok.status_code == 200 and ok.json()["source"]["origin"] == "log"
    assert run.status_code == 200 and run.json()["source"]["origin"] == "log"
    assert busy.status_code == 503
    assert busy.headers["Retry-After"] == "2" and busy.json() == {"detail": "store busy"}


def test_unknown_ids_are_404(observed_toy: ToyStore) -> None:
    client = client_for(observed_toy.root)

    assert client.get(route(routes.CAMPAIGN, campaign_id="nope")).status_code == 404
    assert client.get(route(routes.RUN, run_id="nope")).status_code == 404
    assert client.get(route(routes.CAMPAIGN_GLOSSARY, campaign_id="nope")).status_code == 404


def _set_running(root: Path) -> None:
    """Make the index say every campaign and run is still running."""
    con = duckdb.connect(str(root / "index.duckdb"))
    try:
        con.execute("UPDATE campaigns SET status = 'running', finished_at = NULL, result_hash = NULL")
        con.execute("UPDATE runs SET status = 'running', finished_at = NULL")
    finally:
        con.close()


def test_running_campaign_without_log_note(observed_toy: ToyStore, tmp_path: Path) -> None:
    root = copy_store(observed_toy.root, tmp_path / "s", logs=False)
    _set_running(root)
    cid = observed_toy.campaign_id or ""

    response = client_for(root).get(route(routes.CAMPAIGN, campaign_id=cid))

    assert response.status_code == 200
    source = response.json()["source"]
    assert (source["origin"], source["live"], source["note"]) == ("index", False, "running, no live data")
    assert response.json()["status"] == "running"


def log_only_running(store: ToyStore, tmp_path: Path) -> Path:
    """A log-only copy whose campaign log lacks its finish event (the campaign is still running)."""
    root = copy_store(store.root, tmp_path / "running", index=False)
    path = campaign_log_path(root, store.campaign_id or "")
    lines = path.read_text().splitlines()
    assert json.loads(lines[-1])["kind"] == "campaign_finished"
    path.write_text("\n".join(lines[:-1]) + "\n")
    return root


def test_stalled_flag(observed_toy: ToyStore, tmp_path: Path) -> None:
    root = log_only_running(observed_toy, tmp_path)
    cid = observed_toy.campaign_id or ""
    last = last_activity(campaign_log_path(root, cid))
    assert last is not None
    url = route(routes.CAMPAIGN, campaign_id=cid)

    fresh = client_for(root, lambda: last + timedelta(seconds=5)).get(url).json()["source"]
    stale = client_for(root, lambda: last + STALL_AFTER + timedelta(seconds=1)).get(url).json()["source"]

    assert (fresh["origin"], fresh["live"], fresh["stalled"]) == ("log", True, False)
    assert (stale["origin"], stale["live"], stale["stalled"]) == ("log", True, True)
    assert datetime.fromisoformat(stale["last_activity"]) == last.astimezone(UTC)


def test_finished_views_cached(observed_toy: ToyStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = copy_store(observed_toy.root, tmp_path / "s", logs=False)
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


def test_running_views_not_cached(observed_toy: ToyStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = log_only_running(observed_toy, tmp_path)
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
    client = client_for(observed_finance.root)

    table = client.get(route(routes.CAMPAIGN_TABLE, campaign_id=CAMPAIGN_ID))
    company = client.get(route(routes.COMPANY, campaign_id=CAMPAIGN_ID, candidate="BP.L"))
    unknown = client.get(route(routes.COMPANY, campaign_id=CAMPAIGN_ID, candidate="NOPE.X"))
    unknown_campaign = client.get(route(routes.CAMPAIGN_TABLE, campaign_id="nope"))

    assert table.status_code == 200 and company.status_code == 200
    assert {r.candidate for r in CampaignTable.model_validate(table.json()).rows} >= {"BP.L", "ASML.AS"}
    assert CompanyView.model_validate(company.json()).source.origin == "index"
    assert unknown.status_code == 404 and unknown_campaign.status_code == 404


def test_glossary_routes(observed_toy: ToyStore, tmp_path: Path) -> None:
    root = copy_store(observed_toy.root, tmp_path / "s")
    cid = observed_toy.campaign_id or ""
    current = Glossary.load(FINANCE_GLOSSARY_DIR).export()
    snapshot = GlossaryExport(
        schema_version=current.schema_version, content_hash="snapshot-hash", entries=current.entries[:2]
    )
    client = client_for(root)

    now = client.get(routes.GLOSSARY)
    before = client.get(route(routes.CAMPAIGN_GLOSSARY, campaign_id=cid))
    sidecar = write_glossary_snapshot(root, "campaigns", cid, snapshot, FileBlobStore(root / "blobs"))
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


def test_run_glossary_route(observed_toy: ToyStore, tmp_path: Path) -> None:
    root = copy_store(observed_toy.root, tmp_path / "s")
    rid = observed_toy.run_id or ""
    current = Glossary.load(FINANCE_GLOSSARY_DIR).export()
    snapshot = GlossaryExport(
        schema_version=current.schema_version, content_hash="run-snapshot", entries=current.entries[:2]
    )
    client = client_for(root)

    before = client.get(route(routes.RUN_GLOSSARY, run_id=rid))
    write_glossary_snapshot(root, "runs", rid, snapshot, FileBlobStore(root / "blobs"))
    after = client.get(route(routes.RUN_GLOSSARY, run_id=rid))
    unknown = client.get(route(routes.RUN_GLOSSARY, run_id="nope"))

    assert before.headers["X-Glossary-Origin"] == "current"
    assert GlossaryExport.model_validate(before.json()) == current
    assert after.headers["X-Glossary-Origin"] == "snapshot"
    assert GlossaryExport.model_validate(after.json()) == snapshot
    assert unknown.status_code == 404


def test_root_serves_bundle_or_503(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bundle = tmp_path / "index.html"
    monkeypatch.setattr(app_module, "BUNDLE", bundle)
    client = client_for(tmp_path / "store")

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
