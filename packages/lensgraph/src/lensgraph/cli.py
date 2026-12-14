"""The `lensgraph` command line (click): run a YAML run config or campaign, inspect the source store.

See documentation/design/core/run-config.md, Run configuration (CLI usage) and Campaigns. Runs write no
report; the finance app serves run views (documentation/design/frontend.md).

Exit codes: 0 ok (failed nodes are data, not errors), 2 config or params error, 3 aborted run.
"""

import asyncio
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import click
import duckdb
import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError
from sqlalchemy.exc import OperationalError

from .ai import PROMPT_DUMP_SERVICE, AINode
from .campaign import (
    CampaignConfig,
    CampaignRegistry,
    acampaign,
    default_campaign_registry,
)
from .campaign.report import progress_line, render_campaign_text, write_campaign_json
from .config import RunConfig, RunWiring, Settings, load_object, load_sources_config
from .db.engine import make_engine
from .executor.base import RunAborted
from .glossary import Glossary, GlossaryError
from .graph import GraphError, ParamsError, resolve_classes
from .llm import MissingCredentialsError, ProfileRegistry
from .node import Node
from .observe import Observer
from .panel import Panel, panel_registry
from .plan import RunResult
from .registry import NodeRegistry
from .review import DossierReviewer
from .run import arun
from .sources.catalog import SourcesConfig, build_source_store
from .sources.coverage import CoverageState
from .sources.duckdb_store import DuckDBSourceStore
from .sources.pg_schema import SchemaNotAdditive
from .sources.pg_upgrade import catalog_datasets, plan_upgrade, upgrade_sources
from .store.duckdb_index import DuckDBRunIndex
from .store.files import FileBlobStore
from .store.location import StoreLocation

EXIT_OK, EXIT_CONFIG, EXIT_ABORTED = 0, 2, 3
MAX_FAILED_LINES = 20
_STATUS_ORDER = ("ok", "recovered", "failed", "skipped")


class CliError(click.ClickException):
    """A user-facing failure (bad config, params or run id): one line on stderr, exit code 2."""

    exit_code = EXIT_CONFIG


_STORE = click.option(
    "--store",
    type=click.Path(path_type=Path),
    help="Store root (default: LENSGRAPH_STORE_ROOT, else .lensgraph).",
)


_SOURCES_CONFIG = click.option(
    "--config", type=click.Path(path_type=Path),
    help="Any YAML with a `sources:` section (a run or a lab config); it names the catalog and providers.",
)


@click.group()
def main() -> None:
    """Run lens panels from YAML run configs and campaigns."""
    load_env()


@main.command("run")
@click.argument("config", type=click.Path(path_type=Path))
@_STORE
@click.option("--invalidate", "invalidate", multiple=True, metavar="NODE", help="Also invalidate NODE (repeatable).")
@click.option("--no-cache", is_flag=True, help="Ignore every cached output.")
@click.option("--profile", help="Force this model profile on every AI node.")
@click.option("--offline", is_flag=True, help="Never call a provider: serve the sources from the store only.")
@click.option(
    "--dump-prompts", type=click.Path(path_type=Path), metavar="DIR",
    help="Write each AI call's exact prompt, output schema and answer under DIR/<node>/<candidate>.* "
    "(only nodes that run: pair with --invalidate NODE to force cached ones).",
)
@click.option(
    "--path", "paths", multiple=True, type=click.Path(path_type=Path), metavar="DIR",
    help="Prepend DIR to sys.path before importing the registry/services refs (repeatable).",
)
def run_command(
    config: Path,
    store: Path | None,
    invalidate: tuple[str, ...],
    no_cache: bool,
    profile: str | None,
    offline: bool,
    dump_prompts: Path | None,
    paths: tuple[Path, ...],
) -> None:
    """Run the YAML run config CONFIG."""
    sys.exit(execute_run(
        config, store=store, invalidate=invalidate, no_cache=no_cache, profile=profile, offline=offline,
        dump_prompts=dump_prompts, paths=paths, 
    ))


def execute_run(
    config: Path,
    *,
    store: Path | None,
    invalidate: Sequence[str] = (),
    no_cache: bool = False,
    profile: str | None = None,
    offline: bool = False,
    dump_prompts: Path | None = None,
    paths: Sequence[Path] = (),
    observer: Observer | None = None,
) -> int:
    """The body of `run`: load, run, print the summary; returns the exit code (0 ok, 3 aborted).

    Raises `CliError` (exit 2) on a config or graph error. `observer` is passed to `arun`; the
    `lensgraph` command passes none, `alpha-nodes run` passes its events observer. See
    documentation/design/frontend.md, How campaigns get run with events.
    """
    cfg = _load_config(config, invalidate, no_cache, profile, offline)
    registry, services = _load_wiring(cfg, paths)
    _require_credentials(_run_ai_classes(cfg, registry), cfg.nodes, cfg.profile_override, services)
    if dump_prompts is not None:
        services = {**(services or {}), PROMPT_DUMP_SERVICE: dump_prompts}
    root = store_root(store)
    code = EXIT_OK
    try:
        result = asyncio.run(arun(cfg, registry, store_root=root, services=services, observer=observer))
    except RunAborted as exc:
        click.echo(f"Error: {exc}", err=True)
        result, code = exc.result, EXIT_ABORTED
    except GraphError as exc:
        raise CliError(str(exc)) from exc
    run_id = result.run_id
    click.echo(f"run id: {run_id}")
    click.echo(f"store: {root}")
    for line in _node_status_lines(result):
        click.echo(line)
    return code


def _node_status_lines(result: RunResult) -> list[str]:
    """The `nodes:` counts line plus one `failed:` line per failed node (see documentation/operations.md, CLI).

    Zero counts are omitted. Failed lines show the node key, `name[candidate]`, and the first line
    of its error, capped at `MAX_FAILED_LINES` with an `… and N more` tail. Skipped nodes are only
    counted.
    """
    counts = Counter(r.status for r in result.results.values())
    lines = []
    if counts:
        lines.append("nodes: " + ", ".join(f"{counts[s]} {s}" for s in _STATUS_ORDER if counts[s]))
    failed = [r for r in result.results.values() if r.status == "failed"]
    for r in failed[:MAX_FAILED_LINES]:
        message = (r.error or "").strip()
        lines.append(f"failed: {r.key}: {message.splitlines()[0] if message else 'no error recorded'}")
    if len(failed) > MAX_FAILED_LINES:
        lines.append(f"… and {len(failed) - MAX_FAILED_LINES} more")
    return lines


@main.command("campaign")
@click.argument("config", type=click.Path(path_type=Path))
@_STORE
@click.option("--profile", help="Force this model profile on every AI node.")
@click.option("--offline", is_flag=True, help="Never call a provider: serve the sources from the store only.")
@click.option(
    "--path", "paths", multiple=True, type=click.Path(path_type=Path), metavar="DIR",
    help="Prepend DIR to sys.path before importing the registry/services refs (repeatable).",
)
def campaign_command(
    config: Path, store: Path | None, profile: str | None, offline: bool,
    paths: tuple[Path, ...],
) -> None:
    """Run the YAML campaign CONFIG: progress per batch, then the text report and campaign.json.

    A shortfall is a result, not an error (exit 0); an aborted run exits 3 (design/core/campaigns.md, Campaigns).
    """
    sys.exit(execute_campaign(
        config, store=store, profile=profile, offline=offline, paths=paths, 
    ))


def execute_campaign(
    config: Path,
    *,
    store: Path | None,
    profile: str | None = None,
    offline: bool = False,
    paths: Sequence[Path] = (),
    observer: Observer | None = None,
) -> int:
    """The body of `campaign`: run, print progress, the text report and campaign.json; returns the exit code.

    0 on a finished campaign (a shortfall included), 3 on an aborted run; `CliError` (exit 2) on a
    config or graph error. `observer` is passed to `acampaign`, as for `execute_run`.
    """
    cfg = _read_yaml_config(CampaignConfig.from_yaml, config)
    cfg = cfg.model_copy(update=_wiring_overrides(cfg, profile, offline))
    registry, services = _load_wiring(cfg, paths)
    _require_credentials(_campaign_ai_classes(cfg, registry), cfg.nodes, cfg.profile_override, services)
    campaigns = _load_campaign_registry(cfg)
    root = store_root(store)
    try:
        result = asyncio.run(acampaign(
            cfg, registry, campaigns, store_root=root, services=services,
            on_batch=lambda p: click.echo(progress_line(p)), observer=observer,
        ))
    except RunAborted as exc:
        click.echo(f"Error: {exc}", err=True)
        for line in _node_status_lines(exc.result):
            click.echo(line)
        return EXIT_ABORTED
    except GraphError as exc:
        raise CliError(str(exc)) from exc
    click.echo(f"store: {root}")
    click.echo(render_campaign_text(result))
    click.echo(f"campaign.json: {write_campaign_json(result, root / 'campaigns' / result.campaign_id)}")
    return EXIT_OK


def _load_campaign_registry(config: CampaignConfig) -> CampaignRegistry:
    """The registry named by `campaign_registry`, or the default one."""
    if config.campaign_registry is None:
        return default_campaign_registry()
    try:
        registry = load_object(config.campaign_registry)
    except (ImportError, AttributeError) as exc:
        raise CliError(str(exc)) from exc
    if not isinstance(registry, CampaignRegistry):
        raise CliError(f"campaign_registry {config.campaign_registry!r} is not a CampaignRegistry")
    return registry


@main.command("campaign-report")
@click.argument("campaign_id")
@_STORE
def campaign_report_command(campaign_id: str, store: Path | None) -> None:
    """Re-render the text report of CAMPAIGN_ID from its stored result blob."""
    root = store_root(store)
    if not (root / "index.duckdb").exists():
        raise CliError(f"no run index in {root}")
    index = DuckDBRunIndex(root / "index.duckdb")
    try:
        result_hash = index.campaign_result_hash(campaign_id)
    finally:
        index.close()
    if result_hash is None:
        raise CliError(f"unknown or unfinished campaign {campaign_id!r} in {root}")
    result = FileBlobStore(root / "blobs").get(result_hash)
    click.echo(render_campaign_text(result))


@main.command("glossary")
@click.argument("directory", type=click.Path(path_type=Path, exists=True, file_okay=False))
def glossary_command(directory: Path) -> None:
    """Validate the glossary in DIRECTORY and list `status  id  fields`, drafts first.

    Exits 1 with the error on stderr when an entry is invalid (design/core/glossary-units.md, Glossary).
    """
    try:
        glossary = Glossary.load(directory)
    except GlossaryError as exc:
        click.echo(f"error: {exc}", err=True)
        sys.exit(1)
    rows = sorted(glossary.entries.values(), key=lambda e: (e.status != "draft", e.id))
    for entry in rows:
        click.echo("  ".join(part for part in (entry.status, entry.id, ", ".join(entry.fields)) if part))


@main.group("sources")
def sources_group() -> None:
    """Inspect the source store."""


@sources_group.command("status")
@_STORE
@click.option("--dataset", help="Only this dataset.")
@click.option("--suspect", is_flag=True, help="List suspect rows (entity, key, reasons).")
@_SOURCES_CONFIG
def sources_status_command(store: Path | None, dataset: str | None, suspect: bool, config: Path | None) -> None:
    """Per dataset and provider: entities, covered ranges, attempts by kind, suspect/rejected rows.

    Reads `<store>/sources.duckdb`; row counts cover every stored version of every fact, not
    just the latest, and the rows are also counted per `normaliser_version`. With `--config`
    the providers' current versions are loaded from its catalog and stale counts are flagged.
    """
    root = store_root(store)
    path = root / "sources.duckdb"
    if not path.exists():
        raise CliError(f"no source store in {root}")
    current = _current_versions(root, config) if config is not None else None
    con = duckdb.connect(str(path), read_only=True)
    try:
        if dataset is not None:
            available = sorted(
                r[0].removeprefix("facts_")
                for r in con.execute("SELECT table_name FROM information_schema.tables WHERE table_name LIKE 'facts\\_%' ESCAPE '\\'").fetchall()
            )
            if dataset not in available:
                raise CliError(f"unknown dataset {dataset!r}; available: {', '.join(available) or 'none'}")
        for line in _status_lines(con, dataset, suspect, current):
            click.echo(line)
    finally:
        con.close()


def _status_lines(
    con: duckdb.DuckDBPyConnection,
    only: str | None,
    suspect: bool,
    current: dict[tuple[str, str], str] | None = None,
) -> list[str]:
    """The `sources status` report as lines (see `sources_status_command`).

    `current` maps (dataset, provider) to the provider's current normaliser version.
    """
    tables = {r[0] for r in con.execute("SELECT table_name FROM information_schema.tables").fetchall()}
    datasets = sorted(t.removeprefix("facts_") for t in tables if t.startswith("facts_"))
    lines: list[str] = []
    for ds in datasets:
        if only is not None and ds != only:
            continue
        facts = '"facts_' + ds.replace('"', '""') + '"'
        providers = sorted(
            {r[0] for r in con.execute("SELECT provider FROM attempts WHERE dataset=?", [ds]).fetchall()}
            | {r[0] for r in con.execute("SELECT provider FROM coverage WHERE dataset=?", [ds]).fetchall()}
        )
        lines.append(f"dataset {ds}")
        for provider in providers:
            ranges = [
                (entity, CoverageState.model_validate_json(state).settled)
                for entity, state in con.execute(
                    "SELECT entity, state FROM coverage WHERE dataset=? AND provider=? ORDER BY entity",
                    [ds, provider],
                ).fetchall()
            ]
            kinds = con.execute(
                "SELECT kind, count(*) FROM attempts WHERE dataset=? AND provider=? GROUP BY kind ORDER BY kind",
                [ds, provider],
            ).fetchall()
            counts = dict(
                con.execute(
                    f"SELECT quality, count(*) FROM {facts} WHERE provider=? GROUP BY quality", [provider]
                ).fetchall()
            )
            entities = con.execute(
                f"SELECT count(DISTINCT entity) FROM {facts} WHERE provider=?", [provider]
            ).fetchone()
            lines.append(f"  provider {provider}")
            lines.append(f"    entities: {entities[0] if entities else 0}")
            for entity, settled in ranges:
                covered = ", ".join(f"{i.start}..{i.end}" for i in settled.intervals) or "none"
                lines.append(f"    covered {entity}: {covered}")
            lines.append("    attempts: " + (" ".join(f"{k}={n}" for k, n in kinds) or "none"))
            lines.append(f"    rows: suspect={counts.get('suspect', 0)} rejected={counts.get('rejected', 0)}")
            versions = con.execute(
                f"SELECT normaliser_version, count(*) FROM {facts} WHERE provider=? GROUP BY 1 ORDER BY 1",
                [provider],
            ).fetchall()
            now = (current or {}).get((ds, provider))
            done = now is not None and con.execute(
                "SELECT count(*) FROM renormalisations WHERE dataset=? AND provider=? AND normaliser_version=?",
                [ds, provider, now],
            ).fetchone() != (0,)
            lines.append(_versions_line(versions, now, renormalised=done))
            if suspect:
                lines.extend(_suspect_lines(con, facts, provider))
    return lines


def _versions_line(versions: Sequence[tuple[str, int]], current: str | None, renormalised: bool) -> str:
    """`versions: v=count ...` for one provider, with its current version and stale count when known.

    Rows whose key was unchanged by a `renormalise` keep their old stamp, so once a run at the
    current version is logged (`renormalised`) nothing counts as stale.
    """
    text = "    versions: " + (" ".join(f"{v}={n}" for v, n in versions) or "none")
    if current is None:
        return text
    stale = 0 if renormalised else sum(n for v, n in versions if v != current)
    return f"{text} (current {current}" + (f", STALE {stale} rows: run `sources renormalise`)" if stale else ", stale 0)")


def _suspect_lines(con: duckdb.DuckDBPyConnection, facts: str, provider: str) -> list[str]:
    """One line per suspect fact row: entity, its canonical columns (the key), and the reasons."""
    cursor = con.execute(f"SELECT * FROM {facts} WHERE provider=? AND quality='suspect'", [provider])
    names = [d[0] for d in cursor.description]
    canonical = names[: names.index("entity")]  # canonical columns come first, then entity and the meta
    out = []
    for row in sorted(cursor.fetchall(), key=lambda r: (r[names.index("entity")], str(r[:1]))):
        rec = dict(zip(names, row, strict=True))
        key = " ".join(f"{c}={_plain(rec[c])}" for c in canonical)
        out.append(f"    suspect {rec['entity']} {key} reasons={','.join(rec['quality_reasons'])}")
    return out


def _open_source_store(root: Path, config: Path) -> tuple[DuckDBSourceStore, SourcesConfig]:
    """Parse `config` once and build the source store offline from its `sources:` section.

    Returns the store and that section; `CliError` on any problem.
    """
    sources = _read_yaml_config(load_sources_config, config)
    try:
        store = build_source_store(sources, root, FileBlobStore(root / "blobs"), offline=True)
    except (ParamsError, duckdb.Error) as exc:
        raise CliError(str(exc)) from exc
    return store, sources


def _current_versions(root: Path, config: Path) -> dict[tuple[str, str], str]:
    """(dataset, provider) -> current normaliser version, for the providers `config` wires."""
    store, sources = _open_source_store(root, config)
    try:
        return {
            (ds, p): store.current_normaliser_version(ds, p)
            for ds, chain in sources.providers.items()
            for p in chain
        }
    finally:
        store.close()


@sources_group.command("renormalise")
@click.argument("dataset")
@click.argument("provider")
@click.option(
    "--retract",
    is_flag=True,
    help="Also delete fact keys that no stored raw response produces under the current normaliser.",
)
@_STORE
@_SOURCES_CONFIG
def sources_renormalise_command(
    dataset: str, provider: str, retract: bool, store: Path | None, config: Path | None
) -> None:
    """Rebuild DATASET facts from PROVIDER's stored raw responses, offline.

    Stamps the provider's current normaliser version on the rewritten rows; see design/core/source-store.md, Source
    store; `--retract` is the opt-in, logged exception to append-only facts. Needs `--config`
    (any YAML with a `sources:` section) to build the providers.
    """
    root = store_root(store)
    if not (root / "sources.duckdb").exists():
        raise CliError(f"no source store in {root}")
    if config is None:
        raise CliError("sources renormalise needs --config YAML (any YAML with a `sources:` section builds the providers)")
    source_store, _ = _open_source_store(root, config)
    try:
        written = source_store.renormalise(dataset, provider, retract=retract)
        record = source_store.renormalisations()[-1]
    except ValueError as exc:
        raise CliError(str(exc)) from exc
    finally:
        source_store.close()
    click.echo(f"renormalised {dataset} {provider}")
    click.echo(f"normaliser version: {record.normaliser_version}")
    click.echo(f"raw responses read: {record.raw_responses_read}")
    click.echo(f"rows written: {written}")
    if retract:
        click.echo(f"rows retracted: {record.rows_retracted}")


@sources_group.command("expire")
@click.argument("dataset")
@click.argument("provider")
@click.argument("entities", nargs=-1)
@click.option(
    "--entities-file", type=click.Path(path_type=Path, exists=True, dir_okay=False),
    help="File with one entity per line (blank lines ignored); added to the ENTITY arguments.",
)
@_STORE
@_SOURCES_CONFIG
def sources_expire_command(
    dataset: str, provider: str, entities: tuple[str, ...], entities_file: Path | None,
    store: Path | None, config: Path | None,
) -> None:
    """Expire stored snapshots of DATASET from PROVIDER so the next run fetches them again.

    Only snapshot datasets (no date axis) can expire. Raw responses and fact versions are kept;
    see design/core/source-store.md, Source store. At least one entity is required, so nothing expires by accident.
    Needs `--config` (any YAML with a `sources:` section) to know the datasets. Fails if
    another process holds the DuckDB file.
    """
    names = list(entities)
    if entities_file is not None:
        names += [line.strip() for line in entities_file.read_text().splitlines() if line.strip()]
    if not names:
        raise CliError("sources expire needs at least one ENTITY (arguments or --entities-file)")
    root = store_root(store)
    if not (root / "sources.duckdb").exists():
        raise CliError(f"no source store in {root}")
    if config is None:
        raise CliError("sources expire needs --config YAML (any YAML with a `sources:` section names the datasets)")
    source_store, _ = _open_source_store(root, config)
    try:
        expired = source_store.expire(dataset, provider, names)
        unknown = source_store.expirations()[-1].unknown
    except ValueError as exc:
        raise CliError(str(exc)) from exc
    finally:
        source_store.close()
    click.echo(f"expired {dataset} {provider}")
    click.echo(f"expired: {expired}")
    click.echo(f"unknown: {', '.join(unknown) or 'none'}")


@sources_group.command("upgrade")
@click.option("--config", required=True, type=click.Path(path_type=Path), help="Any YAML with a `sources:` section; it names the datasets.")
@click.option("--dry-run", is_flag=True, help="Only report what would change.")
def sources_upgrade_command(config: Path, dry_run: bool) -> None:
    """Bring the shared source database to this checkout's dataset schemas (run on main).

    Runs the Alembic upgrade, then creates missing facts tables and adds new columns, updating the
    stored schema hashes, in one transaction. A non-additive change aborts with nothing changed.
    Prints one line per dataset. Connects with the sources DSN from the settings.
    """
    sources = _read_yaml_config(load_sources_config, config)
    try:
        datasets = catalog_datasets(sources)
    except ParamsError as exc:
        raise CliError(str(exc)) from exc
    engine = make_engine(StoreLocation.from_settings(Settings()).sources_dsn)
    try:
        actions = plan_upgrade(engine, datasets) if dry_run else upgrade_sources(engine, datasets)
    except SchemaNotAdditive as exc:
        raise CliError(f"not an additive change, nothing changed: {exc}") from exc
    except OperationalError as exc:
        raise CliError(f"cannot reach the source database: {exc.orig}") from exc
    finally:
        engine.dispose()
    verbs = (
        {"created": "would create", "unchanged": "unchanged", "columns_added": "would add columns"}
        if dry_run
        else {"created": "created", "unchanged": "unchanged", "columns_added": "added columns"}
    )
    for action in actions:
        click.echo(f"{action.dataset}: {verbs[action.action]} {', '.join(action.columns)}".rstrip())


def _plain(value: Any) -> str:
    """A cell for display: timestamps as their date when at midnight."""
    text = str(value)
    return text.removesuffix(" 00:00:00")


def store_root(arg: Path | None) -> Path:
    """`--store`, else `LENSGRAPH_STORE_ROOT`, else the `Settings` default; shared with `alpha-nodes`."""
    return arg if arg is not None else Settings().store_root


def _load_config(
    path: Path, invalidate: Sequence[str], no_cache: bool, profile: str | None, offline: bool = False
) -> RunConfig:
    """Load the YAML run config and apply the command-line overrides; `CliError` on any problem."""
    config = _read_yaml_config(RunConfig.from_yaml, path)
    update: dict[str, Any] = {"invalidate": [*config.invalidate, *invalidate]}
    if no_cache:
        update["no_cache"] = True
    return config.model_copy(update={**update, **_wiring_overrides(config, profile, offline)})


def _read_yaml_config[C: BaseModel](load: Callable[[Path], C], path: Path) -> C:
    """Load a YAML config with `load` (a `from_yaml`); every failure becomes a one-line `CliError`."""
    try:
        return load(path)
    except OSError as exc:
        raise CliError(f"cannot read config {path}: {exc.strerror or exc}") from exc
    except yaml.YAMLError as exc:
        raise CliError(f"{path} is not valid YAML: {exc}".replace("\n", " ")) from exc
    except ValidationError as exc:
        raise CliError(_one_line(exc)) from exc
    except ValueError as exc:  # e.g. `load_sources_config` on a file without `sources:`
        raise CliError(str(exc)) from exc


def _wiring_overrides(config: RunWiring, profile: str | None, offline: bool) -> dict[str, Any]:
    """Field updates for `--profile` and `--offline`, shared by `run` and `campaign`."""
    update: dict[str, Any] = {}
    if profile:
        update["profile_override"] = profile
    if offline:
        if config.sources is None:
            raise CliError("--offline needs a `sources:` section in the config")
        update["sources"] = config.sources.model_copy(update={"offline": True})
    return update


def _one_line(exc: ValidationError) -> str:
    """A validation error as one line naming each offending key."""
    parts = [f"{'.'.join(map(str, e['loc'])) or 'config'}: {e['msg']}" for e in exc.errors()]
    return "invalid config: " + "; ".join(parts)


def load_env() -> None:
    """Load `.env`, then `.env.local`, from the working directory into the environment.

    A variable that is already set is never overridden, so the shell wins, then `.env`, then
    `.env.local` (the untracked per-machine file).
    """
    for name in (".env", ".env.local"):
        path = Path.cwd() / name
        if path.is_file():
            load_dotenv(path, override=False)


def _run_ai_classes(config: RunConfig, registry: NodeRegistry) -> dict[str, type[Node]]:
    """The node classes a run config's plan contains (as `arun` resolves them), by name."""
    if config.panel is not None and config.panel.aggregator not in registry.names():
        registry = panel_registry(config.panel, registry)
    targets = config.targets or (config.panel.targets() if config.panel else [])
    return _resolve(targets, registry)


def _campaign_ai_classes(config: CampaignConfig, registry: NodeRegistry) -> dict[str, type[Node]]:
    """The node classes a campaign's stages and review run, by name (as the loop resolves them)."""
    spec = config.campaign
    classes: dict[str, type[Node]] = {}
    for k, stage in enumerate(spec.stages):
        if stage.nodes:
            classes |= _resolve(stage.nodes, registry)
        else:
            panel = Panel(lenses=spec.stage_lenses(k))
            classes |= _resolve(panel.targets(), panel_registry(panel, registry))
    if spec.review is not None:
        panel = Panel(lenses=spec.stage_lenses(len(spec.stages) - 1), reviewer=spec.review.reviewer)
        classes |= _resolve(panel.targets(), panel_registry(panel, registry))
    return classes


def _resolve(targets: Sequence[str], registry: NodeRegistry) -> dict[str, type[Node]]:
    """`resolve_classes`, with a graph error as a `CliError`."""
    try:
        return resolve_classes(targets, registry)
    except GraphError as exc:
        raise CliError(str(exc)) from exc


def _require_credentials(
    classes: Mapping[str, type[Node]], params: Mapping[str, Mapping[str, Any]], override: str | None, services: Any
) -> None:
    """Exit with a clear error, before any work, if an AI node's profile needs an unset provider key.

    A node's profile is `--profile` if given, else its `nodes.<name>.profile` param, else the
    class default. Offline-run services may inject model overrides, which need no key.
    """
    names = {
        override or params.get(name, {}).get("profile") or cls.model_fields["profile"].default
        for name, cls in classes.items() if issubclass(cls, AINode | DossierReviewer)
    }
    try:
        profiles: ProfileRegistry = (services or {}).get("profiles") or ProfileRegistry()
        profiles.require_credentials(names)
    except (MissingCredentialsError, KeyError, ValueError) as exc:
        raise CliError(str(exc.args[0]) if isinstance(exc, KeyError) else str(exc)) from exc


def _load_wiring(config: RunWiring, paths: Sequence[Path]) -> tuple[NodeRegistry, Any]:
    """Import the registry and services named in the config (after prepending `--path`)."""
    for path in reversed(list(paths)):
        sys.path.insert(0, str(path.resolve()))
    try:
        registry = load_object(config.registry)
        services = load_object(config.services) if config.services else None
    except (ImportError, AttributeError) as exc:
        raise CliError(str(exc)) from exc
    if not isinstance(registry, NodeRegistry):
        raise CliError(f"registry {config.registry!r} is not a NodeRegistry")
    return registry, services


if __name__ == "__main__":
    main()
