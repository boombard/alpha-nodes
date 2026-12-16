"""The `alpha-nodes` command line (click): run, campaign, portfolio, orders, holdings import/load, account, lab, backtest and serve.

`run` and `campaign` are the lensgraph commands (one implementation, `lensgraph.cli.execute_run` /
`execute_campaign`) with the events observer attached and a glossary snapshot written per run and
campaign, so the local app can show them live. They write no static report. `campaign` also builds
the portfolio when its YAML has a `portfolio:` block (the same helper as `portfolio`; lensgraph's own
`campaign` knows nothing of portfolios), `portfolio` builds one from a finished campaign and `orders` turns a stored one into the trading-day order ticket and `holdings import` reads broker screenshots into the account's holdings (one guard-railed model call, then user confirmation) and `holdings load` records a holdings YAML. `lab` runs a signal-lab
config and prints its text report, and `backtest` runs a portfolio-backtest config the same way (the evaluation and
backtest packages are imported only inside the commands, so `serve` does not load them). `serve` starts the app over a store. See
documentation/design/frontend.md, How campaigns get run with events.
"""

import asyncio
import socket
import tempfile
import threading
import time
import webbrowser
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import click
import uvicorn
import yaml
from lensgraph.campaign.models import CampaignRecord
from lensgraph.cli import CliError, execute_campaign, execute_run, load_env, store_location
from lensgraph.cli import main as lensgraph_main
from lensgraph.glossary import Glossary, GlossaryExport
from lensgraph.plangraph import PlanGraph
from lensgraph.records import RunInfo
from lensgraph.store.files import FileBlobStore
from lensgraph.store.location import StoreLocation
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy.exc import IntegrityError

from .glossary import FINANCE_GLOSSARY_DIR
from .portfolio.accounts import AccountSettings, HoldingsSnapshot
from .portfolio.config import (
    PortfolioBlock,
    PortfolioConfigError,
    account_of,
    check_draw,
    compose_spec,
    load_block,
    parse_block,
    read_document,
    read_holdings,
)
from .portfolio.holdings_import import DEFAULT_VALUE_TOLERANCE
from .portfolio.models import CostModel, ExecutionSpec, PortfolioError
from .portfolio.pg_store import PortfolioStore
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


class _OldBlock(BaseModel):
    """The broker-side fields of an old-style `portfolio:` block (what `account create --from-config` reads).

    Other keys of the block (and the `holdings` path) are ignored.
    """

    model_config = ConfigDict(extra="ignore")

    base_currency: str | None = None
    cost: CostModel | None = None
    min_trade_value: float | None = None
    execution: ExecutionSpec | None = None


class _RawBlock(BaseModel):
    """The old-block keys `account create --from-config` does not copy, only to report them."""

    model_config = ConfigDict(extra="ignore")

    account_value: float | None = None
    holdings: str | None = None


def _observer(store: Path | None) -> tuple[StoreLocation, FinanceObserver]:
    """The store (root from `--store`, else `LENSGRAPH_STORE_ROOT`, else `.lensgraph`) and its observer."""
    location = store_location(store)
    return location, FinanceObserver(location.root, Glossary.load(FINANCE_GLOSSARY_DIR).export())


STORE_OPTION = click.option(
    "--store", type=click.Path(path_type=Path), help="Store root (default: LENSGRAPH_STORE_ROOT, else .lensgraph)."
)


@contextmanager
def _open_store(location: StoreLocation) -> Iterator[PortfolioStore]:
    """The `PortfolioStore` of `location`, closed afterwards; an unknown account (`KeyError`) becomes a `CliError`."""
    opened = PortfolioStore.open(location)
    try:
        yield opened
    except KeyError as exc:
        raise CliError(f"no account {exc.args[0]!r}: see `alpha-nodes account list`") from exc
    finally:
        opened.close()


def _portfolio_store(store: Path | None) -> AbstractContextManager[PortfolioStore]:
    """`_open_store` of the `--store` root (default: LENSGRAPH_STORE_ROOT, else .lensgraph)."""
    return _open_store(store_location(store))


ACCOUNT_OPTION = click.option(
    "--account", "account_name",
    help="Name of the account to use (default: the `portfolio:` block's `account:`).",
)


def _copy_options(command: click.Command, drop: set[str]) -> list[click.Parameter]:
    """The lensgraph command's parameters minus `drop`, so both CLIs take the same arguments."""
    return [p for p in command.params if p.name not in drop]


@click.group()
def main() -> None:
    """Run lens panels with live progress and serve the local app over the store."""
    load_env()


def _finish(code: int, location: StoreLocation) -> None:
    """Print the `view:` hint, then exit with `code` (0 ok, 3 aborted)."""
    click.echo(f"view: alpha-nodes serve --store {location.root}")
    raise SystemExit(code)


@main.command("run", params=_copy_options(lensgraph_main.commands["run"], {"no_report"}))
def run_command(
    config: Path, store: Path | None, invalidate: tuple[str, ...], no_cache: bool, profile: str | None,
    offline: bool, dump_prompts: Path | None, paths: tuple[Path, ...],
) -> None:
    """Run the YAML run config CONFIG with live progress (no static report)."""
    location, observer = _observer(store)
    code = execute_run(
        config, store=store, invalidate=invalidate, no_cache=no_cache, profile=profile, offline=offline,
        dump_prompts=dump_prompts, paths=paths, observer=observer,
    )
    _finish(code, location)


@main.command("campaign", params=_copy_options(lensgraph_main.commands["campaign"], {"no_report"}))
@click.option("--no-portfolio", is_flag=True, help="Do not build the portfolio even if the config has a `portfolio:` block.")
@ACCOUNT_OPTION
def campaign_command(
    config: Path, store: Path | None, profile: str | None, offline: bool, paths: tuple[Path, ...],
    no_portfolio: bool, account_name: str | None,
) -> None:
    """Run the YAML campaign CONFIG with live progress (no static report).

    A `portfolio:` block in CONFIG builds and stores the portfolio once the campaign finishes, from the
    account's latest holdings snapshot.
    """
    location, observer = _observer(store)
    block: PortfolioBlock | None = None
    try:
        doc = read_document(config)
        block = parse_block(doc)
        if block is not None:
            check_draw(doc)  # before any fetch or LLM call
            with _open_store(location) as opened:
                account_of(opened, account_name or block.account)  # a missing account must not surface after the spend
    except PortfolioConfigError as exc:
        raise CliError(str(exc)) from exc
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
        _portfolio_or_exit(config, observer.campaign_id, block, account_name, location, offline, rebuild=True)
    _finish(code, location)


def _portfolio_or_exit(
    config: Path, campaign_id: str, block: PortfolioBlock, account_name: str | None, location: StoreLocation,
    offline: bool, *, rebuild: bool,
) -> None:
    """Build, store and print a portfolio (summary, then the stored ids last); the one path of both commands.

    The account is `account_name`, else the block's. A `PortfolioError` prints the message (plus, after a
    campaign, the exact rebuild command) and exits 2.
    """
    from .portfolio.build import (  # imported here: `serve` and `run` need no evaluation code
        build_and_save,
        render_summary,
    )

    try:
        with _open_store(location) as opened:
            account = account_of(opened, account_name or block.account)
            saved = asyncio.run(
                build_and_save(
                    config, campaign_id, compose_spec(block, account), account, opened, store=location, offline=offline
                )
            )
    except (PortfolioError, PortfolioConfigError) as exc:
        if not rebuild:
            raise CliError(str(exc)) from exc
        click.echo(f"Error: {exc}", err=True)
        click.echo(f"The campaign is stored. Rebuild the portfolio with: {_rebuild_command(config, campaign_id, location.root, account_name, offline)}")
        raise SystemExit(2) from exc
    click.echo(render_summary(saved))
    click.echo("")
    click.echo(f"Stored portfolio {saved.result.portfolio_id} (campaign {campaign_id}, account {account.name})")


def _rebuild_command(config: Path, campaign_id: str, root: Path, account_name: str | None, offline: bool) -> str:
    """The `alpha-nodes portfolio ...` command line that repeats an auto-build."""
    parts = ["alpha-nodes", "portfolio", str(config), "--campaign", campaign_id, "--store", str(root)]
    if account_name is not None:
        parts += ["--account", account_name]
    if offline:
        parts.append("--offline")
    return " ".join(parts)


@main.command("portfolio")
@click.argument("config", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--campaign", "campaign_id", required=True, help="Id of the finished campaign to build from.")
@ACCOUNT_OPTION
@STORE_OPTION
@click.option("--offline", is_flag=True, help="Never call a provider; use only what the store holds.")
def portfolio_command(config: Path, campaign_id: str, account_name: str | None, store: Path | None, offline: bool) -> None:
    """Build and store the portfolio of a finished campaign from CONFIG's `portfolio:` block.

    Starts from the account's latest holdings snapshot (none: a fresh account). Prints the summary and, last,
    the stored portfolio id. Exit 2 with the message on a portfolio error.
    """
    location = store_location(store)
    try:
        block = load_block(config)
    except PortfolioConfigError as exc:
        raise CliError(str(exc)) from exc
    _portfolio_or_exit(config, campaign_id, block, account_name, location, offline, rebuild=False)


@main.command("orders")
@click.argument("config", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--campaign", "campaign_id", required=True, help="Id of the finished campaign whose portfolio to trade.")
@click.option("--portfolio", "portfolio_id", help="Stored portfolio id (default: the campaign's latest).")
@ACCOUNT_OPTION
@click.option("--account-value", type=click.FloatRange(min=0, min_open=True), help="Account value for this ticket (default: the one recorded on the holdings snapshot).")
@click.option("--as-of", type=click.DateTime(["%Y-%m-%d"]), help="Trading day, YYYY-MM-DD (default: today).")
@STORE_OPTION
@click.option("--offline", is_flag=True, help="Never call a provider; use only what the store holds.")
def orders_command(
    config: Path, campaign_id: str, portfolio_id: str | None, account_name: str | None,
    account_value: float | None, as_of: Any, store: Path | None, offline: bool,
) -> None:
    """Re-size a stored portfolio at the trading day's closes and print the order ticket.

    The portfolio's target weights stay fixed; trades are sized from closes on or before the trading day
    against the account's latest holdings snapshot (`holdings import` or `holdings load`), then limit orders are
    added (sells first). The ticket is stored and its id printed last. Exit 2 with the message on a portfolio or config error.
    """
    from .portfolio.orders import build_orders, render_ticket

    location = store_location(store)
    try:
        with _open_store(location) as opened:
            account = account_of(opened, account_name or load_block(config).account)
            ticket, snapshot = asyncio.run(
                build_orders(
                    opened, location, campaign_id, account=account.account_id, portfolio_id=portfolio_id,
                    account_value=account_value, as_of=as_of.date() if as_of is not None else date.today(), offline=offline,
                )
            )  # fmt: skip
            opened.save_ticket(ticket, snapshot.snapshot_id, account.account_id)
    except (PortfolioError, PortfolioConfigError) as exc:
        raise CliError(str(exc)) from exc
    click.echo(render_ticket(ticket, account.settings.base_currency))
    click.echo("")
    click.echo(f"Stored ticket {ticket.ticket_id} (portfolio {ticket.portfolio_id}, account {account.name}, holdings as of {snapshot.as_of})")


@main.group("holdings")
def holdings_group() -> None:
    """Record an account's holdings: `import` from broker screenshots or `load` from a YAML."""


@holdings_group.command("load")
@click.argument("path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--account", "account_name", required=True, help="Name of the account the holdings belong to.")
@click.option("--as-of", type=click.DateTime(["%Y-%m-%d"]), help="Date of the holdings, YYYY-MM-DD (default: today).")
@click.option("--account-value", type=click.FloatRange(min=0, min_open=True), help="Account value to record with the snapshot (used by `orders` unless it is given there).")
@STORE_OPTION
def holdings_load_command(path: Path, account_name: str, as_of: Any, account_value: float | None, store: Path | None) -> None:
    """Record the holdings YAML PATH (a list of `{symbol, shares}`) as the account's latest `manual` snapshot."""
    import uuid

    try:
        held = read_holdings(path)
        with _portfolio_store(store) as opened:
            account = opened.get_account(account_name)
            snapshot = HoldingsSnapshot(
                snapshot_id=uuid.uuid4().hex, account_id=account.account_id, created_at=datetime.now(UTC),
                as_of=as_of.date() if as_of is not None else date.today(), holdings=held, account_value=account_value,
                source="manual",
            )  # fmt: skip
            opened.save_holdings(snapshot)
    except (PortfolioConfigError, ValidationError) as exc:
        raise CliError(str(exc).replace("\n", " ")) from exc
    click.echo(f"Recorded {len(held)} holdings for account {account.name} as of {snapshot.as_of} (snapshot {snapshot.snapshot_id}, manual)")


@holdings_group.command("import")
@click.argument("images", nargs=-1, required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--config", "config", required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path), help="Campaign YAML with a `portfolio:` block.")
@click.option("--campaign", "campaign_id", required=True, help="Id of the finished campaign whose screen members the names are matched to.")
@ACCOUNT_OPTION
@click.option("--profile", default="dev", show_default=True, help="LLM profile of the screenshot read.")
@STORE_OPTION
@click.option("--offline", is_flag=True, help="Never call a price provider; use only what the store holds.")
@click.option("--yes", is_flag=True, help="Save without asking; refused while any row is not ok.")
@click.option("--value-tolerance", type=click.FloatRange(min=0), default=DEFAULT_VALUE_TOLERANCE, show_default=True, help="Allowed gap between a printed value and quantity x latest close.")
@click.option("--as-of", type=click.DateTime(["%Y-%m-%d"]), help="Date of the closes, YYYY-MM-DD (default: today).")
def holdings_import_command(
    images: tuple[Path, ...], config: Path, campaign_id: str, account_name: str | None, profile: str,
    store: Path | None, offline: bool, yes: bool, value_tolerance: float, as_of: Any,
) -> None:
    """Read IMAGES (screenshots of the broker's positions screen) into the account's holdings.

    One guard-railed model call transcribes the rows; matching to symbols and the value cross-check are
    deterministic. You are asked for each unmatched name (a symbol, or `skip`) and then to confirm; nothing
    is stored without a yes. The confirmed rows become the account's latest `import` snapshot, with the account
    value when it can be worked out; the names you typed are remembered as the account's aliases.
    """
    from lensgraph.ai import AICallFailed
    from lensgraph.llm import MissingCredentialsError

    from .portfolio import build
    from .portfolio import holdings_import as hi

    location = store_location(store)
    day = as_of.date() if as_of is not None else date.today()
    try:
        with _open_store(location) as opened:
            account = account_of(opened, account_name or load_block(config).account)
            spec = compose_spec(load_block(config), account)
            latest = opened.latest_holdings(account.account_id)
            previous = latest.holdings if latest is not None else []
            aliases = hi.read_aliases(opened, account)
            members = hi.campaign_members(location, campaign_id)
            registry = hi.default_registry()
            try:
                registry.require_credentials([profile])
            except (MissingCredentialsError, KeyError, ValueError) as exc:
                raise CliError(str(exc.args[0]) if isinstance(exc, KeyError) else str(exc)) from exc
            loaded = hi.load_images(list(images))
            try:
                screen, meta = asyncio.run(hi.read_positions(loaded, registry=registry, profile=profile))
            except AICallFailed as exc:
                raise CliError(f"the screenshot read failed, nothing written: {exc}") from exc
            draft = hi.match_positions(screen, {s: n for s, (n, _) in members.items()}, previous, aliases)
            edits: dict[str, str | None] = {}
            if yes and not draft.all_ok:
                click.echo(hi.render_draft(draft))
                raise CliError("--yes refused: some rows are not ok; nothing written. Run without --yes to resolve them")
            for row in draft.rows:
                if row.status == "unmatched":
                    answer = click.prompt(f"Symbol for {row.name_shown!r} ({row.note}); `skip` to leave it out", type=str).strip()
                    edits[row.name_shown] = None if answer.casefold() == "skip" else answer
            resolved = hi.apply_edits(draft, edits)
            countries = {s: c for s, (_, c) in members.items() if c is not None}
            sources = build.open_sources(config, location, offline=offline)
            try:
                quotes = asyncio.run(hi.fetch_quotes(resolved, countries, sources, spec, offline=offline, as_of=day))
            finally:
                sources.close()  # pyright: ignore[reportAttributeAccessIssue]
            checked = hi.cross_check(resolved, quotes, value_tolerance, base_currency=spec.base_currency)
            click.echo(hi.render_draft(checked))
            if yes and not checked.all_ok:
                raise CliError("--yes refused: some rows are not ok; nothing written. Run without --yes to review them")
            if not yes and not click.confirm(f"Save {len(checked.rows)} holdings to account {account.name}?", default=False):
                click.echo("Nothing written.")
                raise SystemExit(1)
            held = hi.confirm(checked, {})
            value, value_note = hi.account_value_of(checked, held, quotes, spec.base_currency)
            snapshot = hi.save_import(
                opened, account, draft=checked, edits=edits, holdings=held, as_of=day, image_hashes=hi.image_hashes(loaded),
                meta=meta, when=datetime.now(UTC), account_value=value,
            )  # fmt: skip
    except (PortfolioError, PortfolioConfigError, hi.HoldingsImportError) as exc:
        raise CliError(str(exc)) from exc
    click.echo(f"Saved {len(held)} holdings for account {account.name} (snapshot {snapshot.snapshot_id})")
    if value is not None:
        click.echo(f"Account value: {value:,.2f} {spec.base_currency} (recorded; `alpha-nodes orders` uses it unless you pass --account-value)")
    elif value_note == hi.NO_ACCOUNT_VALUE_NOTE:
        click.echo("Account value not shown on the screens: pass --account-value to `alpha-nodes orders`")
    else:
        click.echo(f"Account value not worked out ({value_note}); pass --account-value to `alpha-nodes orders` yourself.")


@main.group("account")
def account_group() -> None:
    """Manage broker accounts: the broker-side settings a `portfolio:` block's `account:` names."""


def _read_model[M: BaseModel](model: type[M], path: Path, key: str | None = None) -> M:
    """`model` read from the YAML file `path` (from its `key` mapping when given); `CliError` on any problem."""
    try:
        raw = yaml.safe_load(path.read_text())
        raw = raw.get(key) if key is not None and isinstance(raw, dict) else raw
        return model.model_validate(raw)
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise CliError(f"{path}: {exc}".replace("\n", " ")) from exc


def _old_block_notes(config: Path) -> list[str]:
    """Notes on keys of an old-style block that are not account settings and so were not copied."""
    raw = _read_model(_RawBlock, config, "portfolio")
    notes = []
    if raw.account_value is not None:
        notes.append("note: account_value is not an account setting; pass --account-value to `alpha-nodes orders`")
    if raw.holdings is not None:
        notes.append("note: holdings is not an account setting; record holdings with `alpha-nodes holdings load PATH --account NAME`")
    return notes


@account_group.command("create")
@click.argument("name")
@click.option("--broker", required=True, help="Broker the account is with, e.g. ig_uk_share_dealing.")
@click.option(
    "--from-config", "from_config", type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Campaign YAML with an old-style `portfolio:` block: its base_currency, cost, min_trade_value and execution become the account's.",
)
@click.option(
    "--cost-file", type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="YAML `CostModel` for the account (replaces the config's `cost`; e.g. runs/accounts/ig-uk-cost.yaml).",
)
@STORE_OPTION
def account_create_command(name: str, broker: str, from_config: Path | None, cost_file: Path | None, store: Path | None) -> None:
    """Create the account NAME from `--from-config` (the upgrade path for existing configs) and/or `--cost-file`."""
    old = _read_model(_OldBlock, from_config, "portfolio") if from_config is not None else _OldBlock()
    cost = _read_model(CostModel, cost_file) if cost_file is not None else old.cost
    if cost is None:
        raise CliError("the account needs a cost model: pass --from-config <campaign YAML with a `portfolio.cost` block> or --cost-file")
    settings = AccountSettings.model_validate({**old.model_dump(exclude_none=True), "cost": cost.model_dump()})
    if from_config is not None:
        for note in _old_block_notes(from_config):
            click.echo(note, err=True)
    with _portfolio_store(store) as opened:
        try:
            account = opened.create_account(name, broker, settings)
        except IntegrityError as exc:
            raise CliError(f"an account named {name!r} already exists") from exc
    click.echo(f"Created account {account.name} ({account.account_id})")


@account_group.command("list")
@STORE_OPTION
def account_list_command(store: Path | None) -> None:
    """List the accounts: name, broker, base currency."""
    with _portfolio_store(store) as opened:
        accounts = opened.list_accounts()
    for a in accounts:
        click.echo(f"{a.name}  {a.broker}  {a.settings.base_currency}")
    if not accounts:
        click.echo("no accounts: create one with `alpha-nodes account create`")


@account_group.command("show")
@click.argument("name", required=False)
@STORE_OPTION
def account_show_command(name: str | None, store: Path | None) -> None:
    """Show one account's settings and aliases (NAME may be omitted when there is only one account)."""
    with _portfolio_store(store) as opened:
        if name is None:
            names = [a.name for a in opened.list_accounts()]
            if len(names) != 1:
                raise CliError("name the account: " + (", ".join(names) or "there are none"))
            name = names[0]
        account = opened.get_account(name)
        aliases = opened.aliases(account.account_id)
    shown = {
        "name": account.name, "broker": account.broker, "account_id": account.account_id,
        "created_at": account.created_at.isoformat(), "updated_at": account.updated_at.isoformat(),
        "settings": account.settings.model_dump(mode="json"), "aliases": aliases,
    }  # fmt: skip
    click.echo(yaml.safe_dump(shown, sort_keys=False).rstrip())


@account_group.command("set")
@click.argument("name")
@click.option("--base-currency", help="ISO currency code of the account.")
@click.option("--min-trade-value", type=click.FloatRange(min=0), help="Smallest trade, in the base currency.")
@click.option("--cost-file", type=click.Path(exists=True, dir_okay=False, path_type=Path), help="YAML `CostModel` replacing the account's.")
@click.option("--execution-file", type=click.Path(exists=True, dir_okay=False, path_type=Path), help="YAML `ExecutionSpec` replacing the account's.")
@STORE_OPTION
def account_set_command(
    name: str, base_currency: str | None, min_trade_value: float | None, cost_file: Path | None,
    execution_file: Path | None, store: Path | None,
) -> None:
    """Change the account NAME's settings; fields not given stay as they are."""
    changes: dict[str, Any] = {}
    if base_currency is not None:
        changes["base_currency"] = base_currency
    if min_trade_value is not None:
        changes["min_trade_value"] = min_trade_value
    if cost_file is not None:
        changes["cost"] = _read_model(CostModel, cost_file)
    if execution_file is not None:
        changes["execution"] = _read_model(ExecutionSpec, execution_file)
    if not changes:
        raise CliError("nothing to change: pass at least one of --base-currency, --min-trade-value, --cost-file, --execution-file")
    with _portfolio_store(store) as opened:
        account = opened.get_account(name)
        opened.update_account(account.account_id, settings=account.settings.model_copy(update=changes))
    click.echo(f"Updated account {name}: {', '.join(changes)}")


@account_group.command("alias")
@click.argument("name")
@click.argument("name_shown")
@click.argument("symbol")
@STORE_OPTION
def account_alias_command(name: str, name_shown: str, symbol: str, store: Path | None) -> None:
    """Map the instrument name the broker shows (NAME_SHOWN) to SYMBOL for the account NAME."""
    with _portfolio_store(store) as opened:
        account = opened.get_account(name)
        opened.set_aliases(account.account_id, {name_shown: symbol})
    click.echo(f"{name}: {name_shown!r} -> {symbol}")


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
    location = store_location(store)
    try:
        source_store = build_source_store(lab_config.sources, location, offline=offline or None)
    except ParamsError as exc:
        raise CliError(str(exc)) from exc
    try:
        report = asyncio.run(run_lab(lab_config.lab, source_store, offline=offline or lab_config.sources.offline))
    finally:
        source_store.close()
    click.echo(f"config: {config}")
    click.echo(render_text(report))
    path = out or location.root / "lab" / f"{config.stem}-{report.created_at:%Y%m%dT%H%M%SZ}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report.model_dump_json(indent=2))
    click.echo("")
    click.echo(str(path))


@main.command("backtest")
@click.argument("config", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--store", type=click.Path(path_type=Path),
    help="Store root (default: LENSGRAPH_STORE_ROOT, else .lensgraph).",
)
@click.option(
    "--out", type=click.Path(path_type=Path),
    help="Where to write the BacktestReport JSON (default: <store>/backtest/<config stem>-<UTC time>.json).",
)
@click.option("--offline", is_flag=True, help="Never call a provider; use only what the store holds.")
def backtest_command(config: Path, store: Path | None, out: Path | None, offline: bool) -> None:
    """Run the portfolio-backtest YAML CONFIG: print the text report, save the JSON, print its id and path last.

    The report is saved with `backtest.storage` under the store root, or at `--out`. Exit 2 with the message on a
    config or wiring error.
    """
    import asyncio

    import yaml
    from lensgraph.cli import CliError
    from lensgraph.graph import ParamsError
    from lensgraph.sources import build_source_store
    from pydantic import ValidationError

    from .backtest.report import render_text
    from .backtest.run import load_backtest_config, run_backtest
    from .backtest.storage import save_backtest

    try:
        backtest_config = load_backtest_config(config)
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise CliError(f"{config}: {exc}".replace("\n", " ")) from exc
    location = store_location(store)
    try:
        source_store = build_source_store(backtest_config.sources, location, offline=offline or None)
    except ParamsError as exc:
        raise CliError(str(exc)) from exc
    try:
        report = asyncio.run(
            run_backtest(backtest_config.backtest, source_store, offline=offline or backtest_config.sources.offline)
        )
    except ValueError as exc:
        raise CliError(str(exc)) from exc
    finally:
        source_store.close()
    report = report.model_copy(update={"config_name": config.stem})
    click.echo(f"config: {config}")
    click.echo(render_text(report))
    if out is None:
        path = save_backtest(report, location.root)
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(report.model_dump_json(indent=2))
        path = out
    click.echo("")
    click.echo(f"id: {report.id}")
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
    """Serve the local app over the store and open it in the browser once it is up.

    Read-only, except the Portfolio tab's two actions (they call the model and fetch closes, as
    `alpha-nodes holdings import` and `alpha-nodes orders` do) and the account update. They need no config
    file: the campaign's config is stored in the run index, the rest in the account.
    """
    app = create_app(store_location(store))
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
