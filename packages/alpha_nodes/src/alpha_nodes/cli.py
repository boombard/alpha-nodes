"""The `alpha-nodes` command line (click): run, campaign, portfolio, orders, lab and serve.

`run` and `campaign` are the lensgraph commands (one implementation, `lensgraph.cli.execute_run` /
`execute_campaign`) with the events observer attached and a glossary snapshot written per run and
campaign, so the local app can show them live. They write no static report. `campaign` also builds
the portfolio when its YAML has a `portfolio:` block (the same helper as `portfolio`; lensgraph's own
`campaign` knows nothing of portfolios), `portfolio` builds one from a finished campaign and `orders` turns a stored one into the trading-day order ticket. `lab` runs a signal-lab
config and prints its text report (the evaluation package is imported only inside the command, so
`serve` does not load it). `serve` starts the app over a store. See
documentation/design/frontend.md, How campaigns get run with events.
"""

import asyncio
import socket
import tempfile
import threading
import time
import webbrowser
from datetime import date
from pathlib import Path
from typing import Any

import click
import uvicorn
import yaml
from lensgraph.campaign.models import CampaignRecord
from lensgraph.cli import CliError, execute_campaign, execute_run, load_env, store_root
from lensgraph.cli import main as lensgraph_main
from lensgraph.glossary import Glossary, GlossaryExport
from lensgraph.plangraph import PlanGraph
from lensgraph.records import RunInfo
from lensgraph.store.files import FileBlobStore

from .glossary import FINANCE_GLOSSARY_DIR
from .portfolio.config import (
    PortfolioBlock,
    PortfolioConfigError,
    check_draw,
    load_block,
    parse_block,
    read_document,
    read_holdings,
)
from .portfolio.models import PortfolioError, PortfolioSpec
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
        self.campaign_id: str | None = None  # the last campaign seen: the one an auto-build builds from
        self._glossary = glossary
        self._blobs = FileBlobStore(store_root / "blobs")

    def _snapshot(self, kind: Kind, id: str) -> None:
        write_glossary_snapshot(self._root, kind, id, self._glossary, self._blobs)

    def run_started(self, info: RunInfo, config: dict[str, Any], plan: PlanGraph) -> None:
        super().run_started(info, config, plan)
        self._snapshot("runs", info.run_id)

    def campaign_started(self, record: CampaignRecord) -> None:
        super().campaign_started(record)
        self.campaign_id = record.campaign_id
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
@click.option("--no-portfolio", is_flag=True, help="Do not build the portfolio even if the config has a `portfolio:` block.")
def campaign_command(
    config: Path, store: Path | None, profile: str | None, offline: bool, paths: tuple[Path, ...],
    no_portfolio: bool,
) -> None:
    """Run the YAML campaign CONFIG with live progress (no static report).

    A `portfolio:` block in CONFIG builds and stores the portfolio once the campaign finishes.
    """
    try:
        doc = read_document(config)
        block = parse_block(doc)
        if block is not None:
            check_draw(doc)  # before any fetch or LLM call
            read_holdings(block.holdings_path(config))  # a bad holdings file must not surface after the spend
    except PortfolioConfigError as exc:
        raise CliError(str(exc)) from exc
    root, observer = _observer(store)
    with tempfile.TemporaryDirectory() as tmp:
        run_config = config
        if block is not None:  # lensgraph's config forbids the key, so it gets the file without it
            run_config = Path(tmp) / config.name
            run_config.write_text(yaml.safe_dump({k: v for k, v in doc.items() if k != "portfolio"}))
        code = execute_campaign(
            run_config, store=store, profile=profile, offline=offline, paths=paths, observer=observer,
        )
    if code == 0 and block is not None and not no_portfolio and observer.campaign_id is not None:
        click.echo("")
        _portfolio_or_exit(config, observer.campaign_id, block.spec, block.holdings_path(config), root, offline, rebuild=True)
    _finish(code, root)


def _portfolio_or_exit(
    config: Path, campaign_id: str, spec: PortfolioSpec, holdings: Path | None, root: Path,
    offline: bool, *, rebuild: bool,
) -> None:
    """Build, store and print a portfolio (summary, then the JSON path last); the one path of both commands.

    A `PortfolioError` prints the message (plus, after a campaign, the exact rebuild command) and exits 2.
    """
    from .portfolio.build import (  # imported here: `serve` and `run` need no evaluation code
        build_and_save,
        render_summary,
    )

    try:
        saved = asyncio.run(
            build_and_save(config, campaign_id, spec, read_holdings(holdings), store_root=root, offline=offline)
        )
    except (PortfolioError, PortfolioConfigError) as exc:
        if not rebuild:
            raise CliError(str(exc)) from exc
        click.echo(f"Error: {exc}", err=True)
        click.echo(f"The campaign is stored. Rebuild the portfolio with: {_rebuild_command(config, campaign_id, root, holdings, offline)}")
        raise SystemExit(2) from exc
    click.echo(render_summary(saved))
    click.echo("")
    click.echo(str(saved.path))


def _rebuild_command(config: Path, campaign_id: str, root: Path, holdings: Path | None, offline: bool) -> str:
    """The `alpha-nodes portfolio ...` command line that repeats an auto-build."""
    parts = ["alpha-nodes", "portfolio", str(config), "--campaign", campaign_id, "--store", str(root)]
    if holdings is not None:
        parts += ["--holdings", str(holdings)]
    if offline:
        parts.append("--offline")
    return " ".join(parts)


@main.command("portfolio")
@click.argument("config", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--campaign", "campaign_id", required=True, help="Id of the finished campaign to build from.")
@click.option("--holdings", type=click.Path(exists=True, dir_okay=False, path_type=Path), help="Holdings YAML (overrides the config's `holdings`).")
@click.option(
    "--store", type=click.Path(path_type=Path),
    help="Store root (default: LENSGRAPH_STORE_ROOT, else .lensgraph).",
)
@click.option("--offline", is_flag=True, help="Never call a provider; use only what the store holds.")
def portfolio_command(config: Path, campaign_id: str, holdings: Path | None, store: Path | None, offline: bool) -> None:
    """Build and store the portfolio of a finished campaign from CONFIG's `portfolio:` block.

    Prints the summary and, last, the JSON path. Exit 2 with the message on a portfolio error.
    """
    try:
        block: PortfolioBlock = load_block(config)
    except PortfolioConfigError as exc:
        raise CliError(str(exc)) from exc
    _portfolio_or_exit(
        config, campaign_id, block.spec, holdings or block.holdings_path(config), store_root(store), offline,
        rebuild=False,
    )


@main.command("orders")
@click.argument("config", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--campaign", "campaign_id", required=True, help="Id of the finished campaign whose portfolio to trade.")
@click.option("--portfolio", "portfolio_id", help="Stored portfolio id (default: the campaign's latest).")
@click.option("--holdings", type=click.Path(exists=True, dir_okay=False, path_type=Path), help="Current holdings YAML (overrides the config's `holdings`).")
@click.option("--account-value", type=click.FloatRange(min=0, min_open=True), help="Account value for this ticket only (default: the portfolio's).")
@click.option("--as-of", type=click.DateTime(["%Y-%m-%d"]), help="Trading day, YYYY-MM-DD (default: today).")
@click.option(
    "--store", type=click.Path(path_type=Path),
    help="Store root (default: LENSGRAPH_STORE_ROOT, else .lensgraph).",
)
@click.option("--offline", is_flag=True, help="Never call a provider; use only what the store holds.")
def orders_command(
    config: Path, campaign_id: str, portfolio_id: str | None, holdings: Path | None,
    account_value: float | None, as_of: Any, store: Path | None, offline: bool,
) -> None:
    """Re-size a stored portfolio at the trading day's closes and print the order ticket.

    The portfolio's target weights stay fixed; trades are sized from closes on or before the trading day
    against your holdings, then limit orders are added (sells first). The ticket is stored and its JSON
    path printed last. Exit 2 with the message on a portfolio or config error.
    """
    from .portfolio import build
    from .portfolio.orders import build_orders, render_ticket
    from .portfolio.store import save_ticket

    root = store_root(store)
    try:
        block = load_block(config)
        held = read_holdings(holdings or block.holdings_path(config))
        sources = build.open_sources(config, root, offline=offline)
        try:
            ticket = asyncio.run(
                build_orders(
                    campaign_id, store_root=root, sources=sources, holdings=held, execution=block.execution,
                    as_of=as_of.date() if as_of is not None else date.today(), portfolio_id=portfolio_id,
                    account_value=account_value, offline=offline,
                )
            )
        finally:
            sources.close()  # pyright: ignore[reportAttributeAccessIssue]
    except (PortfolioError, PortfolioConfigError) as exc:
        raise CliError(str(exc)) from exc
    click.echo(render_ticket(ticket, block.base_currency))
    click.echo("")
    click.echo(str(save_ticket(root, ticket)))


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
