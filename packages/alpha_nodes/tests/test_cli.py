"""The `alpha-nodes` CLI: run, campaign and serve, driven in-process with `CliRunner`."""

import threading
from pathlib import Path
from typing import Any

import pydantic_ai.models
import pytest
import yaml
from alpha_nodes.cli import FinanceObserver, _open_when_listening, main
from alpha_nodes.glossary import FINANCE_GLOSSARY_DIR
from alpha_nodes.web.events import EventLogCampaignReader, EventLogRunReader
from alpha_nodes.web.events.reader import read_campaign_events
from alpha_nodes.web.events.sink import campaign_log_path
from alpha_nodes.web.server.glossary import read_glossary_snapshot
from click.testing import CliRunner
from lensgraph.glossary import Glossary
from lensgraph.sources import FakeClock
from lensgraph.store.duckdb_index import DuckDBRunIndex
from lensgraph.store.files import FileBlobStore
from toy.sources import FakeAssaySource  # pyright: ignore[reportMissingImports]

from .m7_replay import Campaign, ScriptedModel, install_universe, use_clock
from .web.conftest import TOY_RUN_YAML, build_toy_campaign_store
from .yf_replay import YFReplay

LENSGRAPH_TESTS = TOY_RUN_YAML.parents[1]
_CLI_SERVICES: dict[str, Any] = {}


@pytest.fixture(autouse=True)
def _empty_cwd(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run from an empty directory: the CLI loads `./.env`, which must never leak a real key into tests."""
    monkeypatch.chdir(tmp_path_factory.mktemp("cwd"))


def cli_services() -> dict[str, Any]:
    """Services factory the campaign config names (`services:`); filled by the `campaign_env` fixture."""
    return _CLI_SERVICES


@pytest.fixture(autouse=True)
def _offline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pydantic_ai.models, "ALLOW_MODEL_REQUESTS", False)


@pytest.fixture
def campaign_env(
    tmp_path: Path, clock: FakeClock, replay: YFReplay, monkeypatch: pytest.MonkeyPatch
) -> Campaign:
    """The offline M7 replay as a `Campaign` whose profiles the CLI reaches via `cli_services`."""
    install_universe(replay)
    use_clock(monkeypatch, clock)
    env = Campaign(tmp_path, clock, ScriptedModel())
    _CLI_SERVICES.clear()
    _CLI_SERVICES["profiles"] = env.profiles
    return env


def _toy_run(store: Path, *extra: str) -> Any:
    argv = ["run", str(TOY_RUN_YAML), "--path", str(LENSGRAPH_TESTS), "--store", str(store), *extra]
    return CliRunner().invoke(main, argv)


def test_lensgraph_cli_unchanged() -> None:
    """`lensgraph.cli` exposes the bodies as public functions with an observer; its click commands have none."""
    import inspect

    from lensgraph import cli

    for fn in (cli.execute_run, cli.execute_campaign):
        assert inspect.signature(fn).parameters["observer"].default is None
    for name in ("run", "campaign"):
        assert "observer" not in {p.name for p in cli.main.commands[name].params}


def test_alpha_nodes_run_writes_log_and_glossary_sidecar(tmp_path: Path) -> None:
    result = _toy_run(tmp_path)
    assert result.exit_code == 0, result.output
    fields = dict(ln.split(": ", 1) for ln in result.stdout.splitlines() if ": " in ln)
    run_id = fields["run id"]
    assert (tmp_path / "runs" / run_id / "events.jsonl").is_file()
    assert (tmp_path / "runs" / run_id / "glossary.json").is_file()
    assert not (tmp_path / "reports").exists()
    assert "report:" not in result.stdout
    assert result.stdout.splitlines()[-1] == f"view: alpha-nodes serve --store {tmp_path}"
    snapshot = read_glossary_snapshot(tmp_path, "runs", run_id, FileBlobStore(tmp_path / "blobs"))
    assert snapshot == Glossary.load(FINANCE_GLOSSARY_DIR).export()
    index = DuckDBRunIndex.open_read_only(tmp_path / "index.duckdb")
    try:
        reader = EventLogRunReader(tmp_path)
        assert reader.run_info(run_id) == index.run_info(run_id)
        assert reader.node_results(run_id) == index.node_results(run_id)
        assert reader.llm_calls(run_id) == index.llm_calls(run_id)
    finally:
        index.close()


def test_alpha_nodes_campaign_writes_logs(campaign_env: Campaign, tmp_path: Path) -> None:
    raw = campaign_env.config(quota=50).model_dump(mode="json", exclude_none=True)
    raw["services"] = f"{__name__}:cli_services"
    config = tmp_path / "campaign.yaml"
    config.write_text(yaml.safe_dump(raw))
    store = tmp_path / "cli_store"
    result = CliRunner().invoke(main, ["campaign", str(config), "--store", str(store)])
    assert result.exit_code == 0, result.output
    assert "reports" not in result.stdout and not (store / "reports").exists()
    assert result.stdout.splitlines()[-1] == f"view: alpha-nodes serve --store {store}"
    (campaign_dir,) = (store / "campaigns").iterdir()
    assert (campaign_dir / "events.jsonl").is_file() and (campaign_dir / "glossary.json").is_file()
    index = DuckDBRunIndex.open_read_only(store / "index.duckdb")
    try:
        cid = campaign_dir.name
        reader = EventLogCampaignReader(store)
        assert reader.campaign_record(cid) == index.campaign_record(cid)
        links = index.campaign_runs(cid)
        assert links and reader.campaign_runs(cid) == links
        for link in links:
            assert (store / "runs" / link.run_id / "events.jsonl").is_file()
            assert (store / "runs" / link.run_id / "glossary.json").is_file()
    finally:
        index.close()


def test_campaign_restart_truncates_log(tmp_path: Path) -> None:
    store = build_toy_campaign_store(tmp_path / "src")
    cid = store.campaign_id or ""
    index = DuckDBRunIndex.open_read_only(store.root / "index.duckdb")
    try:
        record = index.campaign_record(cid)
    finally:
        index.close()
    root = tmp_path / "out"
    observer = FinanceObserver(root, Glossary.load(FINANCE_GLOSSARY_DIR).export())
    for _ in range(2):
        observer.campaign_started(record)
        observer.draws_recorded(cid, [])
    events = read_campaign_events(campaign_log_path(root, cid))
    assert [(e.seq, e.kind) for e in events] == [(0, "campaign_started"), (1, "draws_recorded")]
    assert (root / "campaigns" / cid / "glossary.json").is_file()


def test_serve_builds_app_and_respects_no_open(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    served: list[dict[str, Any]] = []
    opened: list[str] = []
    browser_opened = threading.Event()

    def fake_open(url: str) -> bool:
        opened.append(url)
        browser_opened.set()
        return True

    def fake_run(app: Any, **kw: Any) -> None:
        served.append({"app": app, **kw})
        if kw["port"] == 8765:
            browser_opened.wait(5)  # keep "serving" until the opener thread has opened the browser

    monkeypatch.setattr("uvicorn.run", fake_run)
    monkeypatch.setattr("webbrowser.open", fake_open)
    monkeypatch.setattr("alpha_nodes.cli._port_open", lambda host, port: True)
    result = CliRunner().invoke(main, ["serve", "--store", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert served[0]["host"] == "127.0.0.1" and served[0]["port"] == 8765
    assert opened == ["http://127.0.0.1:8765"]
    opened.clear()
    result = CliRunner().invoke(main, ["serve", "--store", str(tmp_path), "--port", "9000", "--no-open"])
    assert result.exit_code == 0, result.output
    assert served[1]["port"] == 9000 and opened == []


def test_serve_store_root_from_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    created: list[Path] = []
    monkeypatch.setattr("alpha_nodes.cli.create_app", lambda root: created.append(root) or "app")
    monkeypatch.setattr("uvicorn.run", lambda app, **kw: None)
    monkeypatch.setenv("LENSGRAPH_STORE_ROOT", str(tmp_path / "env"))
    assert CliRunner().invoke(main, ["serve", "--no-open"]).exit_code == 0
    assert created == [tmp_path / "env"]


def test_exit_codes_match_lensgraph(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    missing = CliRunner().invoke(main, ["run", str(tmp_path / "missing.yaml"), "--store", str(tmp_path)])
    assert missing.exit_code == 2
    missing = CliRunner().invoke(main, ["campaign", str(tmp_path / "missing.yaml"), "--store", str(tmp_path)])
    assert missing.exit_code == 2

    from lensgraph.types import GlobalFailure

    def boom(self: Any, strain: str) -> Any:
        raise GlobalFailure("source down")

    monkeypatch.setattr(FakeAssaySource, "assays", boom)
    aborted = _toy_run(tmp_path / "aborted")
    assert aborted.exit_code == 3
    assert "aborted" in aborted.stderr


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """URLs passed to a patched `webbrowser.open`."""
    urls: list[str] = []
    monkeypatch.setattr("webbrowser.open", lambda url: urls.append(url) or True)
    return urls


def test_open_when_listening_never_opens_while_port_refuses(
    monkeypatch: pytest.MonkeyPatch, opened: list[str]
) -> None:
    monkeypatch.setattr("alpha_nodes.cli._port_open", lambda host, port: False)
    _open_when_listening("127.0.0.1", 8765, threading.Event(), timeout=0.3)
    assert opened == []


def test_open_when_listening_opens_once_after_port_comes_up(
    monkeypatch: pytest.MonkeyPatch, opened: list[str]
) -> None:
    calls: list[int] = []

    def port_open(host: str, port: int) -> bool:
        calls.append(1)
        return len(calls) > 3

    monkeypatch.setattr("alpha_nodes.cli._port_open", port_open)
    _open_when_listening("127.0.0.1", 8765, threading.Event(), timeout=5)
    assert opened == ["http://127.0.0.1:8765"] and len(calls) == 4


def test_open_when_listening_returns_when_stopped(monkeypatch: pytest.MonkeyPatch, opened: list[str]) -> None:
    monkeypatch.setattr("alpha_nodes.cli._port_open", lambda host, port: True)
    stop = threading.Event()
    stop.set()
    _open_when_listening("127.0.0.1", 8765, stop)
    assert opened == []
