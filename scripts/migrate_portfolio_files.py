"""One-off operator script: move the old portfolio-side files into the finance tables.

Reads the pre-Postgres layout under the store root (`portfolios/<campaign>/<portfolio_id>.json`,
`portfolios/<campaign>/orders/<ticket_id>.json`, `holdings/<time>.json` import provenance,
`campaigns/<id>/notices.jsonl`) plus the campaign config's old-style `portfolio:` block, its holdings YAML and the
`holdings_aliases.yaml` beside it, and writes them through `PortfolioStore`: the account, its import and migrated
holdings snapshots, aliases, portfolios, order tickets and notices. Ids are kept, so the stored portfolios and tickets
open unchanged. The old files record no link from a ticket to a holdings snapshot, so each ticket gets the latest
snapshot created before the ticket file was written (reported as a warning). Run it after
`migrate_duckdb_to_postgres.py`: portfolios reference the migrated campaigns, and a portfolio whose campaign is not in
the index is skipped with a warning. It is idempotent: a second run inserts nothing.

See documentation/operations.md, "Migrating the portfolio files", and documentation/design/finance/portfolio.md,
Accounts and storage.

Usage: `uv run python scripts/migrate_portfolio_files.py --config runs/mvp.yaml --account ig-uk [--dry-run]`
"""

import hashlib
import json
import uuid
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

import click
import yaml
from alpha_nodes.portfolio.accounts import AccountSettings, HoldingsSnapshot, ImportProvenance
from alpha_nodes.portfolio.build import campaign_config
from alpha_nodes.portfolio.models import Holding, OrderTicket, PortfolioError, PortfolioResult
from alpha_nodes.portfolio.pg_store import PortfolioStore
from alpha_nodes.portfolio.trades import load_holdings
from lensgraph.db.engine import make_engine
from lensgraph.store.location import StoreLocation
from pydantic import BaseModel, ValidationError
from sqlalchemy import text

DEFAULT_BROKER: Final = "ig_uk_share_dealing"
"""Broker recorded on a newly created account (the old files do not name one)."""

ALIASES_FILE: Final = "holdings_aliases.yaml"
"""Name of the old alias file (`name_shown: symbol`), kept beside the holdings YAML."""

KINDS: Final = ("accounts", "aliases", "snapshots", "portfolios", "tickets", "notices")
"""The kinds the report counts, in the order it prints them."""

_BROKER_KEYS: Final = ("base_currency", "cost", "min_trade_value", "execution")
"""Keys of the old `portfolio:` block that became account settings (as `account create --from-config` copies)."""

_ID_NAMESPACE: Final = uuid.UUID("5c1f3a52-7a0e-4e0f-9d43-0b6b2f4f0a11")
"""Namespace of the snapshot ids this script derives, so a second run meets the same ids."""


class PortfolioMigrationReport(BaseModel):
    """What the migration did (or, for a dry run, would do).

    Args:
        counts: rows inserted (would be inserted) per kind in `KINDS`; an existing row counts as nothing.
        warnings: skipped or guessed items: unknown campaigns, unreadable files, ticket-to-snapshot links.
    """

    counts: dict[str, int] = {k: 0 for k in KINDS}
    warnings: list[str] = []


def _mtime(path: Path) -> datetime:
    """The file's modification time as an aware UTC datetime."""
    return datetime.fromtimestamp(path.stat().st_mtime, UTC)


def _aware(when: datetime) -> datetime:
    """`when` as aware UTC (a naive timestamp in the old files was UTC)."""
    return when.replace(tzinfo=UTC) if when.tzinfo is None else when.astimezone(UTC)


def _snapshot_id(account_id: str, key: str) -> str:
    """A stable snapshot id for (account, source file or row content), so a re-run does not duplicate it."""
    return uuid.uuid5(_ID_NAMESPACE, f"{account_id}:{key}").hex


def _ids(engine: Any, sql: str, **params: Any) -> set[str]:
    """The first column of `sql` as a set of strings."""
    with engine.connect() as con:
        return {str(r[0]) for r in con.execute(text(sql), params)}


def _read_json_files(files: Iterable[Path], model: Any, what: str, report: PortfolioMigrationReport) -> list[tuple[Path, Any]]:
    """`(path, model instance)` for every file that validates; an unreadable one is a warning."""
    out = []
    for path in files:
        try:
            out.append((path, model.model_validate_json(path.read_text())))
        except (OSError, ValidationError) as exc:
            report.warnings.append(f"{what} {path} is unreadable and was skipped: {str(exc).splitlines()[0]}")
    return out


def _old_block(config: Path) -> dict[str, Any]:
    """The `portfolio:` mapping of the old-style campaign config."""
    doc = yaml.safe_load(config.read_text())
    block = doc.get("portfolio") if isinstance(doc, dict) else None
    if not isinstance(block, dict):
        raise click.ClickException(f"{config} has no `portfolio:` block to create the account from")
    return block


def _holdings_file(config: Path, block: Mapping[str, Any], account_name: str) -> tuple[Path, bool]:
    """(the current holdings YAML, whether the config named it): `portfolio.holdings` beside the config, else `holdings/<account>.yaml`."""
    named = block.get("holdings")
    if named is not None:
        return config.parent / str(named), True
    return config.parent / "holdings" / f"{account_name}.yaml", False


def _import_snapshots(store_root: Path, account_id: str, report: PortfolioMigrationReport) -> list[HoldingsSnapshot]:
    """One `import` snapshot per provenance JSON in `<store>/holdings/`, oldest first."""
    snapshots = []
    for path in sorted((store_root / "holdings").glob("*.json")):
        try:
            record = json.loads(path.read_text())
            created = _aware(datetime.fromisoformat(record["created_at"]))
            provenance = ImportProvenance.model_validate({k: record[k] for k in ImportProvenance.model_fields if k in record})
            snapshots.append(
                HoldingsSnapshot(
                    snapshot_id=_snapshot_id(account_id, f"import:{path.name}"), account_id=account_id, as_of=created.date(),
                    created_at=created, holdings=provenance.confirmed, account_value=provenance.draft.account_value,
                    source="import", provenance=provenance,
                )
            )  # fmt: skip
        except (OSError, ValueError, KeyError, ValidationError) as exc:
            report.warnings.append(f"import record {path} is unreadable and was skipped: {str(exc).splitlines()[0]}")
    return sorted(snapshots, key=lambda s: s.created_at)


def _migrated_snapshot(
    path: Path, was_named: bool, account_id: str, latest_import: HoldingsSnapshot | None, report: PortfolioMigrationReport
) -> HoldingsSnapshot | None:
    """The current holdings YAML as a `migrated` snapshot dated by its mtime; None when it is absent, unreadable or equals the latest import."""
    if not path.is_file():
        if was_named:
            report.warnings.append(f"holdings file {path} named by the config does not exist")
        return None
    try:
        holdings = load_holdings(path)
    except (OSError, yaml.YAMLError, ValidationError, TypeError, AttributeError) as exc:
        report.warnings.append(f"holdings file {path} is unreadable and was skipped: {str(exc).splitlines()[0]}")
        return None
    rows = {h.symbol: h.shares for h in holdings}
    if latest_import is not None and rows == {h.symbol: h.shares for h in latest_import.holdings}:
        return None
    when = _mtime(path)
    key = "migrated:" + hashlib.sha256(json.dumps(sorted(rows.items())).encode()).hexdigest()
    try:
        return HoldingsSnapshot(
            snapshot_id=_snapshot_id(account_id, key), account_id=account_id, as_of=when.date(), created_at=when,
            holdings=[Holding(symbol=s, shares=n) for s, n in rows.items()], source="migrated",
        )  # fmt: skip
    except ValidationError as exc:
        report.warnings.append(f"holdings file {path} was skipped: {str(exc).splitlines()[0]}")
        return None


def _aliases_of(holdings_path: Path, report: PortfolioMigrationReport) -> dict[str, str]:
    """The old alias file beside the holdings YAML (empty when there is none)."""
    path = holdings_path.parent / ALIASES_FILE
    if not path.is_file():
        return {}
    try:
        raw = yaml.safe_load(path.read_text()) or {}
        return {str(k): str(v) for k, v in raw.items()}
    except (OSError, yaml.YAMLError, AttributeError) as exc:
        report.warnings.append(f"alias file {path} is unreadable and was skipped: {str(exc).splitlines()[0]}")
        return {}


def _latest_snapshot_before(snapshots: list[tuple[datetime, str]], when: datetime) -> tuple[str, bool] | None:
    """(snapshot id, whether it is the earliest-snapshot fallback): the newest snapshot created at or before `when`.

    None when there are no snapshots at all.
    """
    if not snapshots:
        return None
    ordered = sorted(snapshots)
    prior = [s for s in ordered if s[0] <= when]
    return (prior[-1][1], False) if prior else (ordered[0][1], True)


def migrate_portfolio_files(
    store_root: Path, location: StoreLocation, config: Path, account_name: str, *, dry_run: bool = False,
    broker: str = DEFAULT_BROKER,
) -> PortfolioMigrationReport:
    """Move the old files under `store_root` into the finance tables of `location`'s run-index database.

    `config` is the campaign YAML whose old-style `portfolio:` block creates the account `account_name` (with
    `broker`) unless it exists, and names the holdings YAML. See the module docstring for the rules; with
    `dry_run` nothing is written and the counts say what a run would insert (finance migrations are still applied).
    """
    report = PortfolioMigrationReport()
    block = _old_block(config)
    store = PortfolioStore.open(location)
    engine = make_engine(location.index_dsn)
    write = not dry_run
    try:
        try:
            account_id = store.get_account(account_name).account_id
            known = True
        except KeyError:
            settings = AccountSettings.model_validate({k: block[k] for k in _BROKER_KEYS if k in block})
            known = False
            account_id = "dry-run"
            report.counts["accounts"] = 1
            if write:
                account_id = store.create_account(account_name, broker, settings).account_id
                known = True

        # holdings: imports, the current YAML, aliases
        holdings_path, named = _holdings_file(config, block, account_name)
        imports = _import_snapshots(store_root, account_id, report)
        current = _migrated_snapshot(holdings_path, named, account_id, imports[-1] if imports else None, report)
        have = _ids(engine, "SELECT snapshot_id FROM holdings_snapshots WHERE account_id = :a", a=account_id) if known else set()
        snapshots = [(s.created_at, s.snapshot_id) for s in imports + ([current] if current else [])]
        for snapshot in imports + ([current] if current else []):
            if snapshot.snapshot_id in have:
                continue
            report.counts["snapshots"] += 1
            if write:
                store.save_holdings(snapshot)
        stored = store.aliases(account_id) if known else {}
        new_aliases = {n: s for n, s in _aliases_of(holdings_path, report).items() if n not in stored}
        report.counts["aliases"] = len(new_aliases)
        if write and new_aliases:
            store.set_aliases(account_id, new_aliases)
        if known:
            with engine.connect() as con:
                rows = con.execute(text("SELECT created_at, snapshot_id FROM holdings_snapshots WHERE account_id = :a"), {"a": account_id})
                snapshots += [(_aware(r[0]), r[1]) for r in rows if r[1] not in {s[1] for s in snapshots}]

        # portfolios and tickets
        campaigns: dict[str, dict[str, Any] | None] = {}

        def config_of(campaign_id: str) -> dict[str, Any] | None:
            if campaign_id not in campaigns:
                try:
                    campaigns[campaign_id] = campaign_config(location, campaign_id)
                except PortfolioError:
                    campaigns[campaign_id] = None
            return campaigns[campaign_id]

        portfolio_files = sorted(p for p in (store_root / "portfolios").glob("*/*.json"))
        portfolios = _read_json_files(portfolio_files, PortfolioResult, "portfolio", report)
        portfolio_ids = _ids(engine, "SELECT portfolio_id FROM portfolios")
        for path, result in portfolios:
            cfg = config_of(result.campaign_id)
            if cfg is None:
                report.warnings.append(f"portfolio {result.portfolio_id} skipped: campaign {result.campaign_id} is not in the index")
                continue
            if result.portfolio_id not in portfolio_ids:
                report.counts["portfolios"] += 1
                portfolio_ids.add(result.portfolio_id)
                if write:
                    store.save_portfolio(result, account_id, cfg)

        ticket_files = sorted((store_root / "portfolios").glob("*/orders/*.json"))
        ticket_ids = _ids(engine, "SELECT ticket_id FROM order_tickets")
        for path, ticket in _read_json_files(ticket_files, OrderTicket, "order ticket", report):
            if ticket.ticket_id in ticket_ids:
                continue
            if ticket.portfolio_id not in portfolio_ids:
                report.warnings.append(f"ticket {ticket.ticket_id} skipped: its portfolio {ticket.portfolio_id} was not migrated")
                continue
            linked = _latest_snapshot_before(snapshots, _mtime(path))
            if linked is None:
                report.warnings.append(f"ticket {ticket.ticket_id} skipped: the account has no holdings snapshot to link it to")
                continue
            snapshot_id, fallback = linked
            if fallback or len(snapshots) > 1:
                how = "the earliest snapshot, as none was older" if fallback else "the latest snapshot older than the file"
                report.warnings.append(
                    f"ticket {ticket.ticket_id} linked to holdings snapshot {snapshot_id} by file time ({how}); the old files recorded no link"
                )
            report.counts["tickets"] += 1
            if write:
                with engine.begin() as con:
                    con.execute(
                        text(
                            "INSERT INTO order_tickets (ticket_id, portfolio_id, snapshot_id, account_id, as_of, created_at,"
                            " account_value, ticket) VALUES (:id, :portfolio, :snapshot, :account, :as_of, :created, :value,"
                            " CAST(:ticket AS JSONB)) ON CONFLICT (ticket_id) DO NOTHING"
                        ),
                        {
                            "id": ticket.ticket_id, "portfolio": ticket.portfolio_id, "snapshot": snapshot_id, "account": account_id,
                            "as_of": ticket.as_of, "created": _mtime(path), "value": ticket.account_value,
                            "ticket": json.dumps(ticket.model_dump(mode="json")),
                        },
                    )  # fmt: skip

        # notices
        for path in sorted((store_root / "campaigns").glob("*/notices.jsonl")):
            campaign_id = path.parent.name
            if config_of(campaign_id) is None:
                report.warnings.append(f"notices of campaign {campaign_id} skipped: the campaign is not in the index")
                continue
            have_keys = {_notice_key(n.kind, n.at, n.fields) for n in store.notices(campaign_id)}
            for kind, at, fields in _read_notices(path, report):
                key = _notice_key(kind, at, fields)
                if key in have_keys:
                    continue
                have_keys.add(key)
                report.counts["notices"] += 1
                if write:
                    store.append_notice(campaign_id, kind, at, **fields)
    finally:
        engine.dispose()
        store.close()
    return report


def _notice_key(kind: str, at: datetime, fields: Mapping[str, Any]) -> tuple[str, str, str]:
    """What identifies a notice when checking whether it was copied already."""
    return kind, _aware(at).isoformat(), json.dumps(fields, sort_keys=True)


def _read_notices(path: Path, report: PortfolioMigrationReport) -> list[tuple[str, datetime, dict[str, Any]]]:
    """`(kind, at, fields)` of each line of a notices log, in file order; a bad line is a warning."""
    out = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
            at = _aware(datetime.fromisoformat(record.pop("at")))
            kind = record.pop("kind")
            record.pop("seq", None)
            out.append((kind, at, record))
        except (ValueError, KeyError, AttributeError) as exc:
            report.warnings.append(f"{path} line {number} is not a notice and was skipped: {exc}")
    return out


@click.command()
@click.option("--config", required=True, type=click.Path(path_type=Path, exists=True, dir_okay=False), help="Campaign YAML with the old-style `portfolio:` block.")
@click.option("--account", "account_name", required=True, help="Name of the account to create (or reuse) and attach everything to.")
@click.option("--store", type=click.Path(path_type=Path), default=None, help="Store root holding the old files (default: LENSGRAPH_STORE_ROOT, else .lensgraph).")
@click.option("--broker", default=DEFAULT_BROKER, show_default=True, help="Broker recorded on a newly created account.")
@click.option("--dry-run", is_flag=True, help="Only count what would be inserted.")
def main(config: Path, account_name: str, store: Path | None, broker: str, dry_run: bool) -> None:
    """Move the old portfolio files, tickets, holdings, aliases and notices into the finance tables.

    The databases come from the lensgraph settings (LENSGRAPH_PG_URL, LENSGRAPH_INDEX_DB, ...); run it after
    `migrate_duckdb_to_postgres.py`.
    """
    from lensgraph.cli import load_env, store_location

    load_env()
    location = store_location(store)
    report = migrate_portfolio_files(location.root, location, config, account_name, dry_run=dry_run, broker=broker)
    for kind in KINDS:
        click.echo(f"{kind}: {'would insert' if dry_run else 'inserted'} {report.counts[kind]}")
    for warning in report.warnings:
        click.echo(f"WARNING: {warning}", err=True)


if __name__ == "__main__":
    main()
