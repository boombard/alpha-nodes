"""Benchmark of the signal lab's `load_panel`: Postgres source store against the legacy DuckDB one.

One-off research script (TASK-245; see documentation/research/2026-12-14-panel-load-postgres.md).
It loads each market of a lab config offline, plus a "ALL" market that pins every symbol the store
holds prices for (the broadest universe the lab could be asked for), on both backends, and reports
cold and warm medians, where the time goes, and a prototype of a batched read.

Both backends read the same data: the Postgres side is a copy migrated by
`scripts/migrate_duckdb_to_postgres.py` into a scratch database (never the shared one), the DuckDB
side is a `DuckDBSourceStore` (offline) on a copy of the store root's `sources.duckdb`. Connection
settings come from the usual `LENSGRAPH_*` variables (`LENSGRAPH_PG_URL`, `LENSGRAPH_SOURCES_DB`,
`LENSGRAPH_STORE_ROOT`, `LENSGRAPH_RAW_BLOBS`), so point them at the scratch copy first.

    uv run python scripts/bench_panel_load.py --config runs/m9_lab.yaml --reps 5 \\
        --pg-restart-cmd "pg_ctl -D /path/to/pgdata -o '-p 54329' -w restart" --out bench.json

Definitions. *Cold*: a fresh Python process with a freshly opened store; for Postgres the server is
restarted first (empties `shared_buffers`; the OS page cache is not dropped, which needs root, so
"cold" here means a cold process and cold server cache, not cold disk). *Warm*: the median of
`--reps` repeats in one process after one discarded warm-up load.

The batched prototype lives only here: `BatchedStore` prefetches a dataset for many entities with one
`DISTINCT ON` query and serves `query` from memory, so `load_panel` runs unchanged on top of it.
The library is not touched.
"""

import json
import platform
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any, cast

import click
import duckdb
import pandas as pd
import sqlalchemy
from alpha_nodes.evaluation.models import LabSpec, MarketSpec
from alpha_nodes.evaluation.panel import load_panel
from lensgraph.cli import load_env, store_location
from lensgraph.config import load_object
from lensgraph.sources import (
    DuckDBSourceStore,
    PostgresSourceStore,
    ProviderContext,
    SourcesConfig,
    SourceStore,
    SystemClock,
    build_source_store,
)
from lensgraph.sources.models import FACT_META_COLUMNS, DateInterval, SourceSlice
from lensgraph.sources.pg_schema import quote_ident
from lensgraph.sources.pg_store import facts_table
from lensgraph.store.files import FileBlobStore
from sqlalchemy import event, text

SCRIPT = Path(__file__).resolve()
ALL_MARKET = "ALL"
"""Name of the synthetic market that pins every symbol with stored prices."""


# -- stores ----------------------------------------------------------------------------------


def _lab_config(path: Path) -> tuple[SourcesConfig, LabSpec]:
    """The `sources:` and `lab:` sections of the lab YAML."""
    from alpha_nodes.evaluation.report import load_lab_config

    config = load_lab_config(path)
    return config.sources, config.lab


def open_postgres(cfg: SourcesConfig) -> PostgresSourceStore:
    """The offline Postgres store of the settings' databases."""
    return build_source_store(cfg, store_location(None), offline=True)


def open_duckdb(cfg: SourcesConfig, root: Path) -> DuckDBSourceStore:
    """An offline `DuckDBSourceStore` on the clone `<root>/sources.duckdb` (writable: a population's `get` needs it, though offline never writes), with the config's providers."""
    catalog = load_object(cfg.catalog)
    clock = SystemClock()
    used = dict.fromkeys(p for chain in cfg.providers.values() for p in chain)
    built = {
        name: catalog.providers[name](
            ProviderContext(cache_dir=root / "provider_cache" / name, clock=clock)
        )
        for name in used
    }
    return DuckDBSourceStore(
        root / "sources.duckdb",
        FileBlobStore(root / "blobs"),
        {d: catalog.datasets[d] for d in cfg.providers},
        {d: [built[p] for p in chain] for d, chain in cfg.providers.items()},
        clock=clock,
        offline=True,
    )


def priced_symbols(root: Path) -> list[str]:
    """Every entity with at least one stored `prices` fact, from the DuckDB file (sorted)."""
    con = duckdb.connect(str(root / "sources.duckdb"), read_only=True)
    try:
        return sorted(
            r[0] for r in con.execute("SELECT DISTINCT entity FROM facts_prices").fetchall()
        )
    finally:
        con.close()


def markets_of(spec: LabSpec, symbols: Sequence[str]) -> dict[str, MarketSpec]:
    """The config's markets by name, plus `ALL` (every priced symbol, the first market's calendar and cost)."""
    markets = {m.name: m for m in spec.markets}
    first = spec.markets[0]
    if not symbols:
        return markets
    markets[ALL_MARKET] = MarketSpec(
        name=ALL_MARKET, calendar_mic=first.calendar_mic, symbols=list(symbols), cost=first.cost
    )
    return markets


# -- timing ----------------------------------------------------------------------------------


class QueryProfile:
    """Seconds and call counts spent inside `store.query`, by dataset, and SQL statements on Postgres.

    Wraps the store's `query` on the instance. For a `PostgresSourceStore` it also hooks
    SQLAlchemy's cursor events to count statements and time them (the round trip: send, server work
    and fetch of the rows, excluding Python-side frame building).
    """

    def __init__(self, store: SourceStore) -> None:
        self.query_s: dict[str, float] = defaultdict(float)
        self.query_n: dict[str, int] = defaultdict(int)
        self.statements = 0
        self.statement_s = 0.0
        self.frame_s = 0.0
        self._t0: float | None = None
        inner = store.query

        def timed(dataset: str, *args: Any, **kwargs: Any) -> SourceSlice:
            t0 = time.perf_counter()
            try:
                return inner(dataset, *args, **kwargs)
            finally:
                self.query_s[dataset] += time.perf_counter() - t0
                self.query_n[dataset] += 1

        cast(Any, store).query = timed
        if isinstance(store, PostgresSourceStore):
            for engine in {store._engine}:  # pyright: ignore[reportPrivateUsage]
                event.listen(engine, "before_cursor_execute", self._before)
                event.listen(engine, "after_cursor_execute", self._after)
            frame = store._frame  # pyright: ignore[reportPrivateUsage]

            def timed_frame(*args: Any, **kwargs: Any) -> pd.DataFrame:
                t0 = time.perf_counter()
                try:
                    return frame(*args, **kwargs)
                finally:
                    self.frame_s += time.perf_counter() - t0

            cast(Any, store)._frame = timed_frame  # pyright: ignore[reportPrivateUsage]

    def reset(self) -> None:
        """Zero every counter (between repeats)."""
        self.query_s.clear()
        self.query_n.clear()
        self.statements = 0
        self.statement_s = 0.0
        self.frame_s = 0.0

    def _before(self, *_: Any) -> None:
        self._t0 = time.perf_counter()

    def _after(self, *_: Any) -> None:
        assert self._t0 is not None
        self.statements += 1
        self.statement_s += time.perf_counter() - self._t0

    def summary(self) -> dict[str, Any]:
        """Per-dataset query seconds and counts, plus Postgres statement count/seconds and frame seconds."""
        return {
            "query_s": dict(self.query_s),
            "query_n": dict(self.query_n),
            "statements": self.statements,
            "statement_s": self.statement_s,
            "frame_s": self.frame_s,
        }


async def timed_load(spec: LabSpec, market: MarketSpec, store: SourceStore) -> tuple[float, Any]:
    """Seconds of one offline `load_panel`, and its panel."""
    t0 = time.perf_counter()
    panel = await load_panel(spec, market, store, offline=True)
    return time.perf_counter() - t0, panel


# -- batched prototype -----------------------------------------------------------------------


def fetch_batch(
    store: PostgresSourceStore, dataset: str, entities: Sequence[str], interval: DateInterval | None
) -> pd.DataFrame:
    """Latest non-rejected version per key of `dataset` for many entities, in one query.

    Same semantics as `PostgresSourceStore.query` for a one-provider chain and default params:
    `DISTINCT ON (entity, <keys>)` by `version_seq DESC`, `rejected` dropped, then every entity's
    rows in key order. The result has an `entity` column and the canonical + meta columns.
    """
    ds = store._dataset(dataset)  # pyright: ignore[reportPrivateUsage]
    layout = store._layouts[dataset]  # pyright: ignore[reportPrivateUsage]
    provider = store._chains[dataset][0].name  # pyright: ignore[reportPrivateUsage]
    columns = [*layout.columns, *FACT_META_COLUMNS]
    select = ", ".join(quote_ident(c) for c in columns)
    keys = ", ".join(["entity", *(quote_ident(k) for k in ds.key_columns)])
    where = ["entity = ANY(:entities)", "provider = :provider", "params = '{}'"]
    args: dict[str, Any] = {"entities": list(entities), "provider": provider}
    if interval is not None and ds.axis_column:
        axis = quote_ident(ds.axis_column)
        where.append(f"{axis} >= :start AND {axis} < :end")
        args |= {"start": interval.start, "end": date.fromordinal(interval.end.toordinal() + 1)}
    sql = (
        f"SELECT {select} FROM (SELECT DISTINCT ON ({keys}) {select}, quality AS _q "
        f"FROM {facts_table(dataset)} WHERE {' AND '.join(where)} ORDER BY {keys}, version_seq DESC) AS latest "
        f"WHERE _q <> 'rejected' ORDER BY {keys}"
    )
    with store._engine_for(dataset).connect() as con:  # pyright: ignore[reportPrivateUsage]
        rows = con.execute(text(sql), args).all()
    return store._frame(ds, columns, rows)  # pyright: ignore[reportPrivateUsage]


class BatchedStore:
    """A `SourceStore` view that serves `query` of prefetched datasets from memory.

    `prefetch` runs one `fetch_batch` per dataset; `query(dataset, entity, interval)` then returns the
    entity's slice cut to the interval (a dataset not prefetched, or an entity absent from it, falls
    through to the real store). Everything else is delegated, so `load_panel` runs unchanged.
    """

    def __init__(self, inner: PostgresSourceStore) -> None:
        self._inner = inner
        self._frames: dict[str, dict[str, pd.DataFrame]] = {}

    def prefetch(
        self, dataset: str, entities: Sequence[str], interval: DateInterval | None
    ) -> float:
        """Fetch `dataset` for `entities` in one query; returns the seconds it took, frame building included."""
        t0 = time.perf_counter()
        frame = fetch_batch(self._inner, dataset, entities, interval)
        by_entity = {
            str(e): g.drop(columns="entity").reset_index(drop=True)
            for e, g in frame.groupby("entity", sort=False)
        }
        self._frames[dataset] = by_entity
        return time.perf_counter() - t0

    def query(
        self, dataset: str, entity: str, interval: DateInterval | None = None, **kwargs: Any
    ) -> SourceSlice:
        """The prefetched slice when held, else the inner store's."""
        held = self._frames.get(dataset, {}).get(entity)
        if held is None or kwargs:
            return self._inner.query(dataset, entity, interval, **kwargs)
        ds = self._inner._dataset(dataset)  # pyright: ignore[reportPrivateUsage]
        if interval is not None and ds.axis_column:
            axis = pd.to_datetime(held[ds.axis_column])
            held = held[
                (axis >= pd.Timestamp(interval.start)) & (axis <= pd.Timestamp(interval.end))
            ]
        provider = self._inner._chains[dataset][0]  # pyright: ignore[reportPrivateUsage]
        return SourceSlice(
            dataset=dataset,
            entity=entity,
            provider=provider.name,
            frame=cast(pd.DataFrame, held).reset_index(drop=True),
            pit_reliable=provider.capabilities.pit_reliable.get(dataset, False),
            empty=held.empty,
        )

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


# -- measurement -----------------------------------------------------------------------------


def _median(values: list[float]) -> float:
    return statistics.median(values)


async def warm_runs(
    spec: LabSpec, market: MarketSpec, store: SourceStore, reps: int
) -> dict[str, Any]:
    """One discarded warm-up load, then `reps` timed loads; the timings and the profile of the last one."""
    await timed_load(spec, market, store)
    profile = QueryProfile(store)
    times: list[float] = []
    summaries: list[dict[str, Any]] = []
    panel = None
    for _ in range(reps):
        profile.reset()
        elapsed, panel = await timed_load(spec, market, store)
        times.append(elapsed)
        summaries.append(profile.summary())
    assert panel is not None
    return {
        "times": times,
        "median": _median(times),
        "profile": summaries[times.index(sorted(times)[len(times) // 2])],
        "symbols": panel.coverage.with_prices,
        "bars": int(panel.tr.shape[0]),
    }


async def warm_batched(
    spec: LabSpec, market: MarketSpec, pg: PostgresSourceStore, reps: int, datasets: Sequence[str]
) -> dict[str, Any]:
    """Warm timings of `load_panel` over a `BatchedStore` that prefetches `datasets`, batch fetch included."""
    symbols = list(market.symbols or [])
    if (
        not symbols
    ):  # a population market: the pinned universe is the load_panel one, taken from a normal load
        _, panel = await timed_load(spec, market, pg)
        symbols = list(panel.tr.columns)
    today = pg.clock.now().date()
    interval = DateInterval(start=spec.history_start, end=today)
    times: list[float] = []
    fetch_times: list[float] = []
    equal = True
    reference = (await timed_load(spec, market, pg))[1]
    for rep in range(reps + 1):  # the first is a discarded warm-up
        batched = BatchedStore(pg)
        t0 = time.perf_counter()
        fetch_s = 0.0
        for dataset in datasets:
            fetch_s += batched.prefetch(
                dataset, symbols, None if dataset == "profile" else interval
            )
        panel_market = (
            market
            if market.symbols is not None
            else market.model_copy(update={"population": None, "symbols": symbols})
        )
        panel = await load_panel(spec, panel_market, cast(SourceStore, batched), offline=True)
        elapsed = time.perf_counter() - t0
        if rep == 0:
            equal = bool(panel.tr.equals(reference.tr) and panel.close.equals(reference.close))
            continue
        times.append(elapsed)
        fetch_times.append(fetch_s)
    return {
        "times": times,
        "median": _median(times),
        "fetch_median": _median(fetch_times),
        "identical_panel": equal,
    }


def explain(pg: PostgresSourceStore, symbol: str, dataset: str = "prices") -> dict[str, str]:
    """`EXPLAIN (ANALYZE, BUFFERS)` of the existence check and the version read for one entity.

    The statements are the ones `query` runs (captured from the cursor events), so the plans are
    the real ones.
    """
    captured: list[tuple[str, Any]] = []

    def grab(_con: Any, _cur: Any, statement: str, parameters: Any, *_: Any) -> None:
        captured.append((statement, parameters))

    engine = pg._engine_for(dataset)  # pyright: ignore[reportPrivateUsage]
    event.listen(engine, "before_cursor_execute", grab)
    try:
        pg.query(dataset, symbol, DateInterval(start=date(1993, 6, 1), end=pg.clock.now().date()))
    finally:
        event.remove(engine, "before_cursor_execute", grab)
    wanted = [(s, p) for s, p in captured if f"FROM {facts_table(dataset)}" in s]
    plans: dict[str, str] = {}
    with engine.connect() as con:
        for label, (statement, parameters) in zip(
            ("existence check (_has_facts)", "version read (_read)"), wanted, strict=False
        ):
            rows = con.exec_driver_sql(f"EXPLAIN (ANALYZE, BUFFERS) {statement}", parameters).all()
            plans[label] = "\n".join(r[0] for r in rows)
    return plans


def explain_batched(pg: PostgresSourceStore, symbols: Sequence[str], spec: LabSpec) -> str:
    """`EXPLAIN (ANALYZE, BUFFERS)` of the batched prototype's price query over `symbols`."""
    ds = pg._dataset("prices")  # pyright: ignore[reportPrivateUsage]
    layout = pg._layouts["prices"]  # pyright: ignore[reportPrivateUsage]
    columns = [*layout.columns, *FACT_META_COLUMNS]
    select = ", ".join(quote_ident(c) for c in columns)
    keys = ", ".join(["entity", *(quote_ident(k) for k in ds.key_columns)])
    sql = (
        f"SELECT {select} FROM (SELECT DISTINCT ON ({keys}) {select}, quality AS _q "
        f"FROM {facts_table('prices')} WHERE entity = ANY(:entities) AND provider = :provider AND params = '{{}}' "
        f"AND {quote_ident(ds.axis_column or 'date')} >= :start ORDER BY {keys}, version_seq DESC) AS latest "
        f"WHERE _q <> 'rejected' ORDER BY {keys}"
    )
    with pg._engine_for("prices").connect() as con:  # pyright: ignore[reportPrivateUsage]
        rows = con.execute(
            text(f"EXPLAIN (ANALYZE, BUFFERS) {sql}"),
            {
                "entities": list(symbols),
                "provider": pg._chains["prices"][0].name,
                "start": spec.history_start,
            },  # pyright: ignore[reportPrivateUsage]
        ).all()
    return "\n".join(r[0] for r in rows)


def environment(pg: PostgresSourceStore, root: Path) -> dict[str, Any]:
    """Machine, versions and data sizes to record with the numbers."""
    with pg._engine.connect() as con:  # pyright: ignore[reportPrivateUsage]
        version = con.execute(text("select version()")).scalar_one()
        settings = {
            k: con.execute(text(f"show {k}")).scalar_one()
            for k in ("shared_buffers", "work_mem", "max_parallel_workers_per_gather")
        }
        sizes = {
            r[0]: (r[1], r[2], r[3])
            for r in con.execute(
                text(
                    "SELECT c.relname, c.reltuples::bigint, pg_total_relation_size(c.oid), pg_relation_size(c.oid) FROM pg_class c "
                    "JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND c.relkind = 'r' "
                    "ORDER BY pg_total_relation_size(c.oid) DESC LIMIT 6"
                )
            ).all()
        }
        counts = {
            t: con.execute(text(f"SELECT count(*) FROM {facts_table(t)}")).scalar_one()
            for t in ("prices", "profile", "listings")
        }
    return {
        "machine": f"{platform.platform()} {platform.processor() or platform.machine()}",
        "python": platform.python_version(),
        "pandas": pd.__version__,
        "duckdb": duckdb.__version__,
        "sqlalchemy": sqlalchemy.__version__,
        "postgres": version,
        "postgres_settings": settings,
        "postgres_tables": sizes,
        "fact_rows": counts,
        "sources_duckdb_bytes": (root / "sources.duckdb").stat().st_size,
    }


# -- drivers ---------------------------------------------------------------------------------


async def cold_once(config: Path, root: Path, backend: str, market_name: str) -> float:
    """In this fresh process: open `backend`'s store and time one offline load of `market_name`."""
    cfg, spec = _lab_config(config)
    markets = markets_of(spec, priced_symbols(root) if market_name == ALL_MARKET else [])
    store: SourceStore = open_postgres(cfg) if backend == "postgres" else open_duckdb(cfg, root)
    try:
        t0 = time.perf_counter()
        await load_panel(spec, markets[market_name], store, offline=True)
        return time.perf_counter() - t0
    finally:
        cast(Any, store).close()


def cold_runs(
    config: Path, root: Path, backend: str, market: str, reps: int, restart: str | None
) -> list[float]:
    """`reps` cold loads, each in a new process (and, for Postgres, after `restart`)."""
    times: list[float] = []
    for _ in range(reps):
        if backend == "postgres" and restart:
            subprocess.run(restart, shell=True, check=True, capture_output=True)
        out = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--config",
                str(config),
                "--root",
                str(root),
                "--cold-once",
                f"{backend}:{market}",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        times.append(float(out.stdout.strip().splitlines()[-1]))
    return times


def _fmt(values: Sequence[float]) -> str:
    return " ".join(f"{v:.3f}" for v in values)


@click.command()
@click.option(
    "--config",
    type=click.Path(path_type=Path, exists=True),
    default=Path("runs/m9_lab.yaml"),
    show_default=True,
)
@click.option(
    "--root",
    type=click.Path(path_type=Path, exists=True),
    default=None,
    help="Store root with sources.duckdb (default: LENSGRAPH_STORE_ROOT).",
)
@click.option(
    "--reps", default=5, show_default=True, help="Repeats per measurement; the median is reported."
)
@click.option(
    "--pg-restart-cmd",
    default=None,
    help="Shell command restarting the Postgres server (cold Postgres runs).",
)
@click.option(
    "--cold-once",
    "cold_once_arg",
    default=None,
    help="Internal: `backend:market`, print one cold load time and exit.",
)
@click.option(
    "--markets",
    default=None,
    help="Comma-separated market names to run (default: all, including ALL).",
)
@click.option(
    "--cold-cache",
    type=click.Path(path_type=Path),
    default=None,
    help="JSON file: reuse cold times from it when present, else write them there (cold runs take most of the time).",
)
@click.option(
    "--out",
    type=click.Path(path_type=Path),
    default=None,
    help="Also write the results as JSON here.",
)
def main(
    config: Path,
    root: Path | None,
    reps: int,
    pg_restart_cmd: str | None,
    cold_once_arg: str | None,
    markets: str | None,
    cold_cache: Path | None,
    out: Path | None,
) -> None:
    """Time `load_panel` on both backends (cold, warm), profile it, and try a batched read."""
    import asyncio

    load_env()
    root = root or store_location(None).root
    if cold_once_arg:
        backend, _, market = cold_once_arg.partition(":")
        print(asyncio.run(cold_once(config, root, backend, market)))
        return
    results = asyncio.run(_measure(config, root, reps, pg_restart_cmd, markets, cold_cache))
    if out:
        out.write_text(json.dumps(results, indent=2, default=str))


async def _measure(
    config: Path,
    root: Path,
    reps: int,
    restart: str | None,
    only: str | None,
    cold_cache: Path | None,
) -> dict[str, Any]:
    cfg, spec = _lab_config(config)
    symbols = priced_symbols(root)
    markets = markets_of(spec, symbols)
    if only:
        markets = {k: v for k, v in markets.items() if k in only.split(",")}
    cold: dict[
        tuple[str, str], list[float]
    ] = {}  # before the stores open: DuckDB allows one writer process
    cached = json.loads(cold_cache.read_text()) if cold_cache and cold_cache.exists() else {}
    for name in markets:
        for backend in ("duckdb", "postgres"):
            key = f"{backend}:{name}"
            cold[backend, name] = (
                cached[key]
                if key in cached
                else cold_runs(config, root, backend, name, reps, restart)
            )
            cached[key] = cold[backend, name]
            if cold_cache:
                cold_cache.write_text(json.dumps(cached))
    pg = open_postgres(cfg)
    duck = open_duckdb(cfg, root)
    results: dict[str, Any] = {
        "environment": environment(pg, root),
        "priced_symbols": len(symbols),
        "markets": {},
    }
    print(json.dumps(results["environment"], indent=1, default=str))
    try:
        for name, market in markets.items():
            entry: dict[str, Any] = {}
            for backend, store in (("duckdb", duck), ("postgres", pg)):
                cold_times = cold[backend, name]
                warm = await warm_runs(spec, market, store, reps)
                entry[backend] = {
                    "cold": cold_times,
                    "cold_median": _median(cold_times),
                    **{f"warm_{k}": v for k, v in warm.items()},
                }
                print(
                    f"{name:4} {backend:9} cold {_fmt(cold_times)} (median {_median(cold_times):.3f})  warm {_fmt(warm['times'])} (median {warm['median']:.3f})"
                    f"  symbols {warm['symbols']} bars {warm['bars']}"
                )
                print(f"     profile: {json.dumps(warm['profile'], default=float)}")
            entry["postgres_batched_prices"] = await warm_batched(
                spec, market, pg, reps, ["prices"]
            )
            entry["postgres_batched_prices_profile"] = await warm_batched(
                spec, market, pg, reps, ["prices", "profile"]
            )
            for key in ("postgres_batched_prices", "postgres_batched_prices_profile"):
                b = entry[key]
                print(
                    f"{name:4} {key}: warm {_fmt(b['times'])} (median {b['median']:.3f}, fetch {b['fetch_median']:.3f}) identical panel: {b['identical_panel']}"
                )
            results["markets"][name] = entry
        probe = symbols[len(symbols) // 2]
        results["explain_symbol"] = probe
        results["explain"] = explain(pg, probe)
        results["explain_batched"] = explain_batched(pg, symbols, spec)
        for label, plan in results["explain"].items():
            print(f"\n== EXPLAIN {label} for {probe}\n{plan}")
        print(
            f"\n== EXPLAIN batched prices query over {len(symbols)} symbols\n{results['explain_batched']}"
        )
    finally:
        pg.close()
        duck.close()
    return results


if __name__ == "__main__":
    main()
