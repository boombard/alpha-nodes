"""The `alpha-nodes` command line (click): run, campaign, lab and serve.

`run` and `campaign` are the lensgraph commands (one implementation, `lensgraph.cli.execute_run` /
`execute_campaign`) with the events observer attached and a glossary snapshot written per run and
campaign, so the local app can show them live. They write no static report. `lab` runs a signal-lab
config and prints its text report (the evaluation package is imported only inside the command, so
`serve` does not load it). `serve` starts the app over a store. See
documentation/design/frontend.md, How campaigns get run with events.
"""

import socket
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any

import click
import uvicorn
from lensgraph.campaign.models import CampaignRecord
from lensgraph.cli import execute_campaign, execute_run, load_env, store_root
from lensgraph.cli import main as lensgraph_main
from lensgraph.glossary import Glossary, GlossaryExport
from lensgraph.plangraph import PlanGraph
from lensgraph.records import RunInfo
from lensgraph.store.files import FileBlobStore

from .glossary import FINANCE_GLOSSARY_DIR
from .web.events.sink import EventSink
from .web.server.app import create_app
from .web.server.glossary import Kind, write_glossary_snapshot

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765


class FinanceObserver(EventSink):
    """The events sink that also snapshots the finance glossary for each run and campaign it sees.

    The snapshot (blob plus `glossary.json` sidecar; see frontend.md, Glossary, F12) lets the app
    show the definitions a run used even after the glossary changes. Restarting a campaign id
    truncates its log (the sink) and rewrites its sidecar.
    """

    def __init__(self, store_root: Path, glossary: GlossaryExport) -> None:
        super().__init__(store_root)
        self._glossary = glossary
        self._blobs = FileBlobStore(store_root / "blobs")

    def _snapshot(self, kind: Kind, id: str) -> None:
        write_glossary_snapshot(self._root, kind, id, self._glossary, self._blobs)

    def run_started(self, info: RunInfo, config: dict[str, Any], plan: PlanGraph) -> None:
        super().run_started(info, config, plan)
        self._snapshot("runs", info.run_id)

    def campaign_started(self, record: CampaignRecord) -> None:
        super().campaign_started(record)
        self._snapshot("campaigns", record.campaign_id)


def _observer(store: Path | None) -> tuple[Path, FinanceObserver]:
    """The store root (`--store`, else `LENSGRAPH_STORE_ROOT`, else `.lensgraph`) and its observer."""
    root = store_root(store)
    return root, FinanceObserver(root, Glossary.load(FINANCE_GLOSSARY_DIR).export())


def _copy_options(command: click.Command, drop: set[str]) -> list[click.Parameter]:
    """The lensgraph command's parameters minus `drop`, so both CLIs take the same arguments."""
    return [p for p in command.params if p.name not in drop]


@click.group()
def main() -> None:
    """Run lens panels with live progress and serve the local app over the store."""
    load_env()


def _finish(code: int, root: Path) -> None:
    """Print the `view:` hint, then exit with `code` (0 ok, 3 aborted)."""
    click.echo(f"view: alpha-nodes serve --store {root}")
    raise SystemExit(code)


@main.command("run", params=_copy_options(lensgraph_main.commands["run"], {"no_report"}))
def run_command(
    config: Path, store: Path | None, invalidate: tuple[str, ...], no_cache: bool, profile: str | None,
    offline: bool, dump_prompts: Path | None, paths: tuple[Path, ...],
) -> None:
    """Run the YAML run config CONFIG with live progress (no static report)."""
    root, observer = _observer(store)
    code = execute_run(
        config, store=store, invalidate=invalidate, no_cache=no_cache, profile=profile, offline=offline,
        dump_prompts=dump_prompts, paths=paths, observer=observer,
    )
    _finish(code, root)


@main.command("campaign", params=_copy_options(lensgraph_main.commands["campaign"], {"no_report"}))
def campaign_command(
    config: Path, store: Path | None, profile: str | None, offline: bool, paths: tuple[Path, ...],
) -> None:
    """Run the YAML campaign CONFIG with live progress (no static report)."""
    root, observer = _observer(store)
    code = execute_campaign(
        config, store=store, profile=profile, offline=offline, paths=paths,
        observer=observer,
    )
    _finish(code, root)


@main.command("lab")
@click.argument("config", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--store", type=click.Path(path_type=Path),
    help="Store root (default: LENSGRAPH_STORE_ROOT, else .lensgraph).",
)
@click.option(
    "--out", type=click.Path(path_type=Path),
    help="Where to write the LabReport JSON (default: <store>/lab/<config stem>-<UTC time>.json).",
)
@click.option("--offline", is_flag=True, help="Never call a provider; use only what the store holds.")
def lab_command(config: Path, store: Path | None, out: Path | None, offline: bool) -> None:
    """Run the signal-lab YAML CONFIG: print the text report, save the JSON, print its path last."""
    import asyncio

    import yaml
    from lensgraph.cli import CliError
    from lensgraph.graph import ParamsError
    from lensgraph.sources import build_source_store
    from pydantic import ValidationError

    from .evaluation.report import load_lab_config, render_text
    from .evaluation.run import run_lab

    try:
        lab_config = load_lab_config(config)
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise CliError(f"{config}: {exc}".replace("\n", " ")) from exc
    root = store_root(store)
    try:
        source_store = build_source_store(
            lab_config.sources, root, FileBlobStore(root / "blobs"), offline=offline or None
        )
    except ParamsError as exc:
        raise CliError(str(exc)) from exc
    try:
        report = asyncio.run(run_lab(lab_config.lab, source_store, offline=offline or lab_config.sources.offline))
    finally:
        source_store.close()
    click.echo(f"config: {config}")
    click.echo(render_text(report))
    path = out or root / "lab" / f"{config.stem}-{report.created_at:%Y%m%dT%H%M%SZ}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report.model_dump_json(indent=2))
    click.echo("")
    click.echo(str(path))


@main.command("serve")
@click.option(
    "--store", type=click.Path(path_type=Path),
    help="Store root (default: LENSGRAPH_STORE_ROOT, else .lensgraph).",
)
@click.option("--host", default=DEFAULT_HOST, show_default=True, help="Interface to bind.")
@click.option("--port", default=DEFAULT_PORT, show_default=True, type=int, help="Port to listen on.")
@click.option("--no-open", is_flag=True, help="Do not open the browser.")
def serve_command(store: Path | None, host: str, port: int, no_open: bool) -> None:
    """Serve the local app over the store (read-only) and open it in the browser once it is up."""
    app = create_app(store_root(store))
    stop = threading.Event()
    opener = None
    if not no_open:
        opener = threading.Thread(target=_open_when_listening, args=(host, port, stop), daemon=True)
        opener.start()
    try:
        uvicorn.run(app, host=host, port=port)
    finally:
        stop.set()
        if opener is not None:
            opener.join()


def _port_open(host: str, port: int) -> bool:
    """Whether something accepts connections on host:port."""
    try:
        with socket.create_connection((host, port), timeout=0.2):
            return True
    except OSError:
        return False


def _open_when_listening(host: str, port: int, stop: threading.Event, timeout: float = 15.0) -> None:
    """Open the browser at the app URL once the server accepts connections; give up on `stop` or `timeout`."""
    deadline = time.monotonic() + timeout
    while not stop.is_set() and time.monotonic() < deadline:
        if _port_open(host, port):
            webbrowser.open(f"http://{host}:{port}")
            return
        stop.wait(0.1)


if __name__ == "__main__":
    main()
