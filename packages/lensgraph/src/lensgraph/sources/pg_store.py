"""Postgres point-in-time source store (layer 1 cache): open, read and write side.

`PostgresSourceStore` implements `SourceStore` (base.py) over one shared Postgres database
(SQLAlchemy Core, psycopg 3) and a `BlobStore` for the verbatim raw payloads. This module holds the
schema handling on open (including the per-dataset `local_copy` routing to the checkout's own
database), every read and the write side (`ensure`, `get`, `expire`, `renormalise`).
See documentation/design/core/source-store.md, Storage (Postgres); the fixed tables are
Alembic-owned (db/alembic/sources), the per-dataset `facts_<dataset>` tables are built here from
`frame_schema` (pg_schema.py).

Writes: one transaction per persisted outcome (raw row, attempts, coverage, facts). Facts are COPYed
into a `CREATE TEMP TABLE ... ON COMMIT DROP` staging table, then one `INSERT ... SELECT` keeps the
rows whose key is new or whose values or labels are `IS DISTINCT FROM` the key's latest version;
`coverage` is an `INSERT ... ON CONFLICT DO UPDATE`. The transaction first takes a transaction
advisory lock on (dataset, entity, provider, params), so two stores persisting the same entity
queue up instead of both adding the same version, and reads the coverage state under that lock.
Reads honour the `SourceStore` `as_of` rule and return fixed frame dtypes. The
latest version per key is picked with `DISTINCT ON (keys) ... ORDER BY keys, version_seq DESC`. On a
10k-row, 3k-key toy table (EXPLAIN ANALYZE) both that and the `ROW_NUMBER` form scan the
(entity, provider, params, keys, version_seq DESC) index with no sort; `DISTINCT ON` ran in 2.9 ms
against 9.1 ms, so it is used (a snapshot dataset has no key and takes `ORDER BY version_seq DESC LIMIT 1`).
"""

import json
import math
import uuid
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Connection, Engine, text

from ..db.migrate import upgrade
from ..store.base import BlobStore
from .base import Clock, Provider, SourceStore, SourceUnavailable
from .clock import SystemClock
from .coverage import CoverageState, apply_outcome, plan_gaps
from .models import (
    FACT_META_COLUMNS,
    AttemptKind,
    Dataset,
    DateInterval,
    ExpirationRecord,
    FetchAttempt,
    FetchOutcome,
    IntervalSet,
    ProviderCapabilities,
    RateLimitPolicy,
    RawResponse,
    RenormalisationRecord,
    SourceSlice,
    WorkItem,
)
from .pg_schema import (
    FactsSchema,
    SourceSchemaMismatch,
    additive_diff,
    create_facts_table_sql,
    facts_schema,
    quote_ident,
)
from .scheduler import ProviderLimiter, run_items

_ONE_DAY = timedelta(days=1)
_LABELS = ("repairs", "quality", "quality_reasons")  # compared, with canonical values, for versions
_MAX_PASSES = 2  # a restatement replans once: the first pass plus one more
_LIST_COLUMNS = ("repairs", "quality_reasons")  # the `text[]` meta columns
_NUMERIC_SQL = ("DOUBLE PRECISION", "BIGINT", "BOOLEAN")  # column types whose frame dtype is not object
_RAW_COLUMNS = [
    "raw_id", "provider", "dataset", "entity", "params", "interval_start", "interval_end",
    "settled_through", "payload_hash", "fetched_at", "library_version", "seq",
]  # fmt: skip
_ATTEMPT_COLUMNS = [
    "provider", "dataset", "entity", "params", "interval_start", "interval_end", "kind",
    "attempted_at", "message", "seq",
]  # fmt: skip


class _NormaliseError(Exception):
    """A normalisation step failed for one item; `_persist` turns it into an entity error."""


class _PolicyOverride:
    """A `Provider` that delegates to another but declares a replacement rate-limit policy.

    The scheduler reads `capabilities.rate_limit` for retries and backoff as well as for the
    limiter, so the override has to be visible on the provider itself.
    """

    def __init__(self, inner: Provider, policy: RateLimitPolicy) -> None:
        self._inner = inner
        self.name = inner.name
        self.library_version = inner.library_version
        self.capabilities: ProviderCapabilities = inner.capabilities.model_copy(
            update={"rate_limit": policy}
        )

    def normaliser_version(self, dataset: str) -> str:
        return self._inner.normaliser_version(dataset)

    def fetch(self, dataset: Dataset, items: list[WorkItem]) -> list[FetchOutcome]:
        return self._inner.fetch(dataset, items)

    def normalise(self, dataset: Dataset, raw: RawResponse, payload: Any) -> pd.DataFrame:
        return self._inner.normalise(dataset, raw, payload)


def _params_key(params: Mapping[str, str]) -> str:
    """The canonical JSON key for provider params."""
    return json.dumps(dict(sorted(params.items())))


def _settled_only(ds: Dataset, frame: pd.DataFrame, settled_through: date | None) -> pd.DataFrame:
    """Drop rows after `settled_through` (date axis): a live tail is never a fact."""
    if ds.axis != "date" or settled_through is None or ds.axis_column not in frame.columns:
        return frame
    days = pd.to_datetime(frame[ds.axis_column]).dt.date
    return pd.DataFrame(frame.loc[days <= settled_through])


def facts_table(dataset: str) -> str:
    """The quoted SQL name of a dataset's facts table (`facts_<dataset>`)."""
    return quote_ident(f"facts_{dataset}")


def _utc(value: datetime) -> datetime:
    """An aware datetime as UTC (Postgres returns `timestamptz` in the session's zone)."""
    return value.astimezone(UTC)


def _cut(interval: DateInterval, sql_type: str) -> tuple[datetime, datetime]:
    """Half-open bounds [start, end + 1 day) of a closed day interval, typed for the axis column."""
    bounds = (
        datetime.combine(interval.start, datetime.min.time()),
        datetime.combine(interval.end + _ONE_DAY, datetime.min.time()),
    )
    return (
        (bounds[0].replace(tzinfo=UTC), bounds[1].replace(tzinfo=UTC))
        if sql_type == "TIMESTAMPTZ"
        else bounds
    )


class FactsSummaryRow(BaseModel):
    """Stored fact rows of one (dataset, provider, normaliser version), for `lensgraph sources status`.

    Args:
        rows: every stored version of every fact, not just the latest.
        suspect: how many of those rows have quality `suspect`.
        rejected: how many have quality `rejected`.
        routing: which database holds the dataset (`local` after a schema divergence).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    dataset: str
    provider: str
    normaliser_version: str
    rows: int
    suspect: int
    rejected: int
    routing: Literal["shared", "local"]


class PostgresSourceStore(SourceStore):
    """Point-in-time source store over a shared Postgres database and a `BlobStore`.

    Implements the `SourceStore` protocol (documentation/design/core/source-store.md, Storage
    (Postgres)). Opening creates a missing facts table and records its schema hash, and never alters
    an existing one. Many stores (processes) may write one database at once.

    Args:
        engine: the shared source-store database.
        raw_blobs: where verbatim provider payloads go (content-addressed).
        datasets: every dataset the store serves, by name.
        providers: per dataset, the fallback chain, primary first. A provider name must refer to
            one provider object across datasets.
        local_engine: the checkout's own database, used by `divergence="local_copy"`.
        divergence: what a facts layout that differs from the shared one does: `fail` raises
            `SourceSchemaMismatch`; `local_copy` serves and writes that dataset entirely through
            `local_engine`, after copying its shared rows there once (`ValueError` without
            `local_engine`). Either raises `SchemaNotAdditive` for a non-additive difference.
        clock: time source; default `SystemClock`.
        offline: never call a provider; a gap raises `SourceUnavailable`.
        policy_overrides: provider name to `RateLimitPolicy` replacing the declared one.
    """

    def __init__(
        self,
        engine: Engine,
        raw_blobs: BlobStore,
        datasets: Mapping[str, Dataset],
        providers: Mapping[str, Sequence[Provider]],
        *,
        local_engine: Engine | None = None,
        divergence: Literal["fail", "local_copy"] = "fail",
        clock: Clock | None = None,
        offline: bool = False,
        policy_overrides: Mapping[str, RateLimitPolicy] = {},
    ) -> None:
        if divergence == "local_copy" and local_engine is None:
            raise ValueError("divergence='local_copy' needs a local_engine")
        self._engine = engine
        self._local_engine = local_engine
        self._divergence = divergence
        self._routes: dict[str, Literal["shared", "local"]] = {}
        self._raw_blobs = raw_blobs
        self._datasets = dict(datasets)
        self._clock: Clock = clock or SystemClock()
        self._offline = offline
        self._providers: dict[str, Provider] = {}
        self._chains: dict[str, list[Provider]] = {}
        for name in self._datasets:
            chain = list(providers.get(name, ()))
            if not chain:
                raise ValueError(f"dataset {name!r} has no providers")
            self._chains[name] = [self._register(p, policy_overrides) for p in chain]
        self._limiters = {
            n: ProviderLimiter(n, p.capabilities.rate_limit, self._clock)
            for n, p in self._providers.items()
        }
        self._layouts = {n: facts_schema(ds) for n, ds in self._datasets.items()}
        for name in self._datasets:
            self._routes[name] = self._open_dataset(name)

    @property
    def clock(self) -> Clock:
        """The store's clock; fetch nodes take "today" from it."""
        return self._clock

    @property
    def offline(self) -> bool:
        """True when the store never calls a provider; a node whose output depends on fetch success keys its memo on it."""
        return self._offline

    def routing(self) -> dict[str, Literal["shared", "local"]]:
        """Per dataset, which database serves it: `shared`, or `local` after a schema divergence."""
        return dict(self._routes)

    @property
    def _split(self) -> bool:
        """True when some dataset is local, so cross-dataset logs come from two databases and are merged by time."""
        return "local" in self._routes.values()

    def _engine_for(self, dataset: str) -> Engine:
        """The engine of the database that holds `dataset` (its facts, coverage, raw rows, attempts and logs)."""
        if self._routes[dataset] == "local":
            assert self._local_engine is not None
            return self._local_engine
        return self._engine

    def _scopes(self, dataset: str | None) -> list[tuple[Engine, str, dict[str, Any]]]:
        """The (engine, SQL condition on `dataset`, bind values) to query for one dataset, or for all.

        For all datasets the shared database answers for the shared ones and the local database for
        the diverged ones; callers merge the pieces.
        """
        if dataset is not None:
            return [
                (self._engine_for(dataset), "dataset = :scope_dataset", {"scope_dataset": dataset})
            ]
        local = sorted(n for n, r in self._routes.items() if r == "local")
        if not local:
            return [(self._engine, "true", {})]
        assert self._local_engine is not None
        args = {"scope_local": local}
        return [
            (self._engine, "dataset <> ALL(CAST(:scope_local AS text[]))", args),
            (self._local_engine, "dataset = ANY(CAST(:scope_local AS text[]))", args),
        ]

    def close(self) -> None:
        """Release the pooled connections (the engines stay usable; their owner disposes them)."""
        self._engine.dispose()
        if self._local_engine is not None:
            self._local_engine.dispose()

    # -- setup ---------------------------------------------------------------------------

    def _register(self, provider: Provider, overrides: Mapping[str, RateLimitPolicy]) -> Provider:
        known = self._providers.get(provider.name)
        if known is not None:
            inner = getattr(known, "_inner", known)
            if inner is not provider:
                raise ValueError(f"two different providers are named {provider.name!r}")
            return known
        wrapped: Provider = (
            _PolicyOverride(provider, overrides[provider.name])
            if provider.name in overrides
            else provider
        )
        self._providers[provider.name] = wrapped
        return wrapped

    def _open_dataset(self, dataset: str) -> Literal["shared", "local"]:
        """Create or check one dataset's shared facts table; never alters an existing one; return its route.

        No `dataset_schemas` row: create the table and record the layout. Equal hash: shared.
        Different hash: `SchemaNotAdditive` if it is not an additive change, else `divergence`
        decides (documentation/design/core/source-store.md, Schema hash and divergence): `fail`
        raises `SourceSchemaMismatch`, `local_copy` routes the dataset to the local database.
        """
        layout = self._layouts[dataset]
        with self._engine.begin() as con:
            con.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": f"facts:{dataset}"}
            )
            stored = self._stored_layout(con, dataset)
            if stored is None:
                for statement in create_facts_table_sql(layout, f"facts_{dataset}"):
                    con.exec_driver_sql(statement)
                con.execute(
                    text(
                        "INSERT INTO dataset_schemas (dataset, schema_hash, columns, updated_at) "
                        "VALUES (:d, :h, CAST(:c AS jsonb), now())"
                    ),
                    {"d": dataset, "h": layout.schema_hash, "c": layout.model_dump_json()},
                )
                return "shared"
        if stored.schema_hash == layout.schema_hash:
            return "shared"
        additive_diff(stored, layout)  # raises SchemaNotAdditive for anything but added columns
        if self._divergence == "fail":
            raise SourceSchemaMismatch(dataset, stored.schema_hash, layout.schema_hash)
        self._open_local(dataset, stored)
        return "local"

    def _open_local(self, dataset: str, shared: FactsSchema) -> None:
        """Make the local database hold `dataset` with the branch layout, copying the shared rows once.

        Runs in one local transaction under the dataset's advisory lock. A local `dataset_schemas`
        row with the branch's hash means an earlier open already copied: nothing happens. A missing
        row, or one with another hash (a copy left by a different branch schema), is rebuilt:
        the local table and that dataset's local rows are dropped and the shared ones copied
        again. The shared side is read in one REPEATABLE READ transaction, so the copy is a single
        snapshot. Afterwards `fact_version_seq` and `log_seq` are set past the copied maxima.
        """
        assert self._local_engine is not None
        if self._local_engine.url == self._engine.url:
            raise ValueError("local_engine must be a different database from the shared engine")
        layout = self._layouts[dataset]
        upgrade(self._local_engine, "sources")
        with self._local_engine.begin() as local:
            local.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": f"facts:{dataset}"}
            )
            have = local.execute(
                text("SELECT schema_hash FROM dataset_schemas WHERE dataset = :d"), {"d": dataset}
            ).scalar()
            if have == layout.schema_hash:
                return
            table = f"facts_{dataset}"
            local.exec_driver_sql(f"DROP TABLE IF EXISTS {quote_ident(table)}")
            for log in ("coverage", "raw_responses", "attempts", "renormalisations", "expirations"):
                local.execute(text(f"DELETE FROM {log} WHERE dataset = :d"), {"d": dataset})
            local.execute(text("DELETE FROM dataset_schemas WHERE dataset = :d"), {"d": dataset})
            for statement in create_facts_table_sql(layout, table):
                local.exec_driver_sql(statement)
            local.execute(
                text(
                    "INSERT INTO dataset_schemas (dataset, schema_hash, columns, updated_at) "
                    "VALUES (:d, :h, CAST(:c AS jsonb), now())"
                ),
                {"d": dataset, "h": layout.schema_hash, "c": layout.model_dump_json()},
            )
            self._copy_dataset(dataset, shared, local)

    def _copy_dataset(self, dataset: str, shared: FactsSchema, local: Connection) -> None:
        """COPY the shared facts, coverage, raw responses and attempts of `dataset` into `local`.

        Streams COPY TO STDOUT into COPY FROM STDIN. Facts take the columns both layouts have
        (the branch's new columns stay NULL); `version_seq` and `seq` are kept, so versions and
        logs keep their order, then the local sequences move past them.
        """
        meta = [*FACT_META_COLUMNS, "params", "version_seq"]
        common = [quote_ident(c) for c in (*shared.columns, *meta)]
        copies = [
            (f"facts_{dataset}", common, "true"),
            ("coverage", ["dataset", "entity", "provider", "params", "state"], "dataset = %s"),
            ("raw_responses", _RAW_COLUMNS, "dataset = %s"),
            ("attempts", _ATTEMPT_COLUMNS, "dataset = %s"),
        ]
        dst = local.connection.driver_connection
        assert dst is not None
        with self._engine.connect().execution_options(isolation_level="REPEATABLE READ") as source:
            src = source.connection.driver_connection
            assert src is not None
            for table, columns, where in copies:
                listed = ", ".join(columns)
                query = f"SELECT {listed} FROM {quote_ident(table)} WHERE {where}"
                args = (dataset,) if "%s" in where else None
                with (
                    src.cursor() as reader,
                    dst.cursor() as writer,
                    reader.copy(f"COPY ({query}) TO STDOUT", args) as out,
                    writer.copy(f"COPY {quote_ident(table)} ({listed}) FROM STDIN") as into,
                ):
                    for chunk in out:
                        into.write(chunk)
        local.execute(
            text(
                "SELECT setval('fact_version_seq', greatest(1, "
                f"(SELECT coalesce(max(version_seq), 0) FROM {facts_table(dataset)}), "
                "(SELECT CASE WHEN is_called THEN last_value ELSE 0 END FROM fact_version_seq)))"
            )
        )
        local.execute(
            text(
                "SELECT setval('log_seq', greatest(1, "
                "(SELECT coalesce(max(seq), 0) FROM raw_responses), "
                "(SELECT coalesce(max(seq), 0) FROM attempts), "
                "(SELECT CASE WHEN is_called THEN last_value ELSE 0 END FROM log_seq)))"
            )
        )

    @staticmethod
    def _stored_layout(con: Connection, dataset: str) -> FactsSchema | None:
        """The layout recorded in `dataset_schemas` for `dataset`, or None."""
        row = con.execute(
            text("SELECT columns FROM dataset_schemas WHERE dataset = :d"), {"d": dataset}
        ).scalar()
        return None if row is None else FactsSchema.model_validate(row)

    def _dataset(self, name: str) -> Dataset:
        try:
            return self._datasets[name]
        except KeyError:
            raise ValueError(f"unknown dataset {name!r}") from None

    # -- coverage and logs -----------------------------------------------------------------

    def coverage(
        self, dataset: str, entity: str, provider: str, params: Mapping[str, str] = {}
    ) -> IntervalSet:
        """Requested ranges successfully fetched (settled) for this (entity, dataset, provider, params)."""
        return self._state(None, dataset, entity, provider, _params_key(params)).settled

    def _state(
        self, con: Connection | None, dataset: str, entity: str, provider: str, params_key: str
    ) -> CoverageState:
        """The stored `CoverageState` of a (dataset, entity, provider, params), or an empty one.

        Reads on `con` (a persist transaction, under its advisory lock) or, with None, on its own.
        """
        sql = text(
            "SELECT state FROM coverage WHERE dataset = :d AND entity = :e "
            "AND provider = :p AND params = :k"
        )
        args = {"d": dataset, "e": entity, "p": provider, "k": params_key}
        if con is None:
            with self._engine_for(dataset).connect() as own:
                state = own.execute(sql, args).scalar()
        else:
            state = con.execute(sql, args).scalar()
        return CoverageState() if state is None else CoverageState.model_validate(state)

    def attempts(self, dataset: str | None = None, entity: str | None = None) -> list[FetchAttempt]:
        """The fetch-attempt log in the order attempts finished, optionally filtered."""
        found: list[FetchAttempt] = []
        scopes = self._scopes(dataset)
        for engine, scope, args in scopes:
            clause = f"{scope} AND entity = :entity" if entity is not None else scope
            with engine.connect() as con:
                rows = con.execute(
                    text(
                        "SELECT provider, dataset, entity, params, interval_start, interval_end, kind, "
                        f"attempted_at, message FROM attempts WHERE {clause} ORDER BY seq"
                    ),
                    {**args, "entity": entity},
                ).all()
            found += [
                FetchAttempt(
                    provider=p,
                    dataset=d,
                    entity=e,
                    interval=DateInterval(start=s, end=en) if s else None,
                    params=json.loads(pk),
                    kind=k,
                    at=_utc(at),
                    message=m,
                )
                for p, d, e, pk, s, en, k, at, m in rows
            ]
        return sorted(found, key=lambda a: a.at) if len(scopes) > 1 else found

    def raw_responses(self, dataset: str, provider: str) -> list[RawResponse]:
        """Stored raw responses for a (dataset, provider), oldest first."""
        with self._engine_for(dataset).connect() as con:
            rows = con.execute(
                text(
                    "SELECT raw_id, entity, params, interval_start, interval_end, payload_hash, "
                    "fetched_at, library_version FROM raw_responses "
                    "WHERE dataset = :d AND provider = :p ORDER BY seq"
                ),
                {"d": dataset, "p": provider},
            ).all()
        return [
            RawResponse(
                raw_id=rid,
                provider=provider,
                dataset=dataset,
                entity=e,
                interval=DateInterval(start=s, end=en) if s else None,
                params=json.loads(pk),
                payload_hash=h,
                fetched_at=_utc(fa),
                library_version=lv,
            )
            for rid, e, pk, s, en, h, fa, lv in rows
        ]

    def revision(self, datasets: Sequence[str]) -> str:
        """Memo-salt token: the latest `renormalisations` and `expirations` log `seq` per dataset.

        Ordinary fetches write neither log, so the token is stable across them; a renormalise
        (with or without retract) or an expire changes it for the dataset touched only. See
        design/core/nodes.md, Memoization. Raises `ValueError` for an unknown dataset.
        """
        state: dict[str, list[int | None]] = {}
        for name in sorted(set(datasets)):
            self._dataset(name)
            with self._engine_for(name).connect() as con:
                state[name] = [
                    con.execute(
                        text(f"SELECT max(seq) FROM {table} WHERE dataset = :d"), {"d": name}
                    ).scalar()
                    for table in ("renormalisations", "expirations")
                ]
        return json.dumps(state, sort_keys=True)

    def renormalisations(self) -> list[RenormalisationRecord]:
        """The `renormalise` run log, oldest first."""
        found: list[RenormalisationRecord] = []
        for engine, scope, args in self._scopes(None):
            with engine.connect() as con:
                rows = con.execute(
                    text(
                        "SELECT dataset, provider, normaliser_version, started_at, finished_at, "
                        "raw_responses_read, rows_written, rows_retracted FROM renormalisations "
                        f"WHERE {scope} ORDER BY seq"
                    ),
                    args,
                ).all()
            found += [
                RenormalisationRecord(
                    dataset=d,
                    provider=p,
                    normaliser_version=nv,
                    started_at=_utc(sa),
                    finished_at=_utc(fa),
                    raw_responses_read=n,
                    rows_written=w,
                    rows_retracted=r,
                )
                for d, p, nv, sa, fa, n, w, r in rows
            ]
        return sorted(found, key=lambda r: r.started_at) if self._split else found

    def expirations(self) -> list[ExpirationRecord]:
        """The `expire` call log, oldest first."""
        found: list[ExpirationRecord] = []
        for engine, scope, args in self._scopes(None):
            with engine.connect() as con:
                rows = con.execute(
                    text(
                        "SELECT dataset, provider, expired_at, expired, unknown FROM expirations "
                        f"WHERE {scope} ORDER BY seq"
                    ),
                    args,
                ).all()
            found += [
                ExpirationRecord(dataset=d, provider=p, at=_utc(at), expired=n, unknown=tuple(u))
                for d, p, at, n, u in rows
            ]
        return sorted(found, key=lambda r: r.at) if self._split else found

    def facts_summary(self) -> list[FactsSummaryRow]:
        """Row counts per (dataset, provider, normaliser version) over every dataset the store serves.

        Ordered by dataset, provider and version. Counts cover all stored versions of all facts.
        """
        found: list[FactsSummaryRow] = []
        for name in sorted(self._datasets):
            with self._engine_for(name).connect() as con:
                rows = con.execute(
                    text(
                        "SELECT provider, normaliser_version, count(*), "
                        "count(*) FILTER (WHERE quality = 'suspect'), "
                        "count(*) FILTER (WHERE quality = 'rejected') "
                        f"FROM {facts_table(name)} GROUP BY provider, normaliser_version "
                        "ORDER BY provider, normaliser_version"
                    )
                ).all()
            found += [
                FactsSummaryRow(
                    dataset=name, provider=p, normaliser_version=v, rows=n, suspect=s, rejected=r,
                    routing=self._routes[name],
                )
                for p, v, n, s, r in rows
            ]
        return found

    def suspect_facts(self, dataset: str, provider: str, limit: int = 20) -> pd.DataFrame:
        """Up to `limit` stored fact rows of `provider` with quality `suspect` (any version), by entity and key.

        Canonical columns, then the meta columns. Raises `ValueError` for an unknown dataset.
        """
        ds = self._dataset(dataset)
        columns = [*self._layouts[dataset].columns, *FACT_META_COLUMNS]
        select = ", ".join(quote_ident(c) for c in columns)
        order = ", ".join(["entity", *(quote_ident(k) for k in ds.key_columns), "version_seq"])
        with self._engine_for(dataset).connect() as con:
            rows = con.execute(
                text(
                    f"SELECT {select} FROM {facts_table(dataset)} "
                    f"WHERE provider = :p AND quality = 'suspect' ORDER BY {order} LIMIT :n"
                ),
                {"p": provider, "n": limit},
            ).all()
        return self._frame(ds, columns, rows)

    # -- reading -----------------------------------------------------------------------------

    def _where(
        self,
        ds: Dataset,
        entity: str,
        provider: str,
        params_key: str,
        interval: DateInterval | None,
    ) -> tuple[list[str], dict[str, Any]]:
        """WHERE clauses and bind values selecting one provider's facts for an entity and interval."""
        where = ["entity = :entity", "provider = :provider", "params = :params"]
        args: dict[str, Any] = {"entity": entity, "provider": provider, "params": params_key}
        if interval is not None and ds.axis_column:
            start, end = _cut(interval, self._layouts[ds.name].columns[ds.axis_column])
            axis = quote_ident(ds.axis_column)
            where.append(f"{axis} >= :start AND {axis} < :end")
            args |= {"start": start, "end": end}
        return where, args

    def _read(
        self,
        ds: Dataset,
        entity: str,
        provider: str,
        params_key: str,
        interval: DateInterval | None,
        as_of: date | None,
        include_rejected: bool,
    ) -> pd.DataFrame:
        """Latest version per key of one provider's facts, canonical + meta columns."""
        where, args = self._where(ds, entity, provider, params_key, interval)
        if as_of is not None:
            where.append("known_at < :as_of")
            args["as_of"] = datetime.combine(as_of + _ONE_DAY, datetime.min.time(), tzinfo=UTC)
        keys = ", ".join(quote_ident(k) for k in ds.key_columns)
        columns = [*self._layouts[ds.name].columns, *FACT_META_COLUMNS]
        select = ", ".join(quote_ident(c) for c in columns)
        distinct = f"DISTINCT ON ({keys})" if keys else ""
        order = f"{keys + ', ' if keys else ''}version_seq DESC"
        latest = (
            f"SELECT {distinct} {select}, quality AS _q FROM {facts_table(ds.name)} "
            f"WHERE {' AND '.join(where)} ORDER BY {order}"
        )
        if not keys:
            latest += " LIMIT 1"  # a snapshot has no key: its latest version is the whole row set
        rejected = "" if include_rejected else "WHERE _q <> 'rejected'"
        with self._engine_for(ds.name).connect() as con:
            rows = con.execute(
                text(
                    f"SELECT {select} FROM ({latest}) AS latest {rejected} ORDER BY {keys or 'entity'}"
                ),
                args,
            ).all()
        return self._frame(ds, columns, rows)

    def _frame(self, ds: Dataset, columns: list[str], rows: Sequence[Any]) -> pd.DataFrame:
        """A frame of `rows` with the store's fixed dtypes (UTC meta times, list labels)."""
        frame = pd.DataFrame([tuple(r) for r in rows], columns=columns)
        for column in ("repairs", "quality_reasons"):
            frame[column] = pd.Series(
                [list(v or ()) for v in frame[column]], index=frame.index, dtype=object
            )
        for column in ("first_seen_at", "known_at"):
            frame[column] = pd.to_datetime(frame[column], utc=True).astype("datetime64[ns, UTC]")
        schema = ds.frame_schema.to_schema().columns
        for name, sql in self._layouts[ds.name].columns.items():
            declared = schema[name].dtype
            if sql == "DATE":
                frame[name] = pd.to_datetime(frame[name])
            elif declared is not None and (
                pd.api.types.pandas_dtype(declared.type).kind == "M"
                or (frame.empty and sql != "TEXT")
                or (frame[name].dtype == object and sql in _NUMERIC_SQL)  # an all-NULL column arrives as object
            ):
                frame[name] = frame[name].astype(pd.api.types.pandas_dtype(declared.type))
        return frame

    def _has_facts(
        self,
        ds: Dataset,
        entity: str,
        provider: str,
        params_key: str,
        interval: DateInterval | None,
    ) -> bool:
        """True when `provider` holds any fact version for the entity in the interval."""
        where, args = self._where(ds, entity, provider, params_key, interval)
        with self._engine_for(ds.name).connect() as con:
            row = con.execute(
                text(f"SELECT 1 FROM {facts_table(ds.name)} WHERE {' AND '.join(where)} LIMIT 1"),
                args,
            ).first()
        return row is not None

    def history_limit(self, dataset: str) -> int | None:
        """Largest `max_history` declared over the dataset's provider chain; None when unknown.

        `query` may serve from any provider in the chain, so the bound that is always true is the
        largest declared limit; one undeclared provider makes it unknown. Raises `ValueError`
        for an unknown dataset.
        """
        self._dataset(dataset)
        limits = [p.capabilities.max_history.get(dataset) for p in self._chains[dataset]]
        return None if any(v is None for v in limits) else max(v for v in limits if v is not None)

    def current_normaliser_version(self, dataset: str, provider: str) -> str:
        """The `normaliser_version` that `provider` would stamp on `dataset` rows now.

        Stored rows with another version are stale. Raises `ValueError` for an unknown dataset
        or provider.
        """
        self._dataset(dataset)
        try:
            return self._providers[provider].normaliser_version(dataset)
        except KeyError:
            raise ValueError(f"unknown provider {provider!r}") from None

    def query(
        self,
        dataset: str,
        entity: str,
        interval: DateInterval | None = None,
        *,
        as_of: date | None = None,
        params: Mapping[str, str] = {},
        include_rejected: bool = False,
    ) -> SourceSlice:
        """Read what is stored, never fetching.

        Serves the first provider in the dataset's chain that holds any fact for the entity
        and interval (one provider only, no mixing), whatever `as_of` or the quality filter
        then leave of it: a filtered-out primary yields an empty frame, never the fallback's
        rows. Per key the latest version known before the end of the `as_of` day (UTC) wins;
        `as_of=None` means the latest. `rejected` rows are left out unless `include_rejected`;
        `suspect` rows are served with their reasons.
        """
        ds = self._dataset(dataset)
        params_key = _params_key(params)
        for provider in self._chains[dataset]:
            if self._has_facts(ds, entity, provider.name, params_key, interval):
                frame = self._read(
                    ds, entity, provider.name, params_key, interval, as_of, include_rejected
                )
                return SourceSlice(
                    dataset=dataset,
                    entity=entity,
                    provider=provider.name,
                    frame=frame,
                    pit_reliable=provider.capabilities.pit_reliable.get(dataset, False),
                    empty=False,
                )
        frame = self._read(
            ds, entity, self._chains[dataset][0].name, params_key, interval, as_of, include_rejected
        )
        return SourceSlice(
            dataset=dataset,
            entity=entity,
            provider=None,
            frame=frame,
            pit_reliable=False,
            empty=True,
        )

    # -- writing -----------------------------------------------------------------------------

    @staticmethod
    def _lock(con: Connection, dataset: str, entity: str, provider: str, params_key: str) -> None:
        """Take the transaction advisory lock of one (dataset, entity, provider, params).

        Held to the end of `con`'s transaction; other entities are not blocked. See
        documentation/design/core/source-store.md, Storage (Postgres), Concurrency.
        """
        con.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"{dataset}\x1f{entity}\x1f{provider}\x1f{params_key}"},
        )

    @staticmethod
    def _stage(
        con: Connection,
        ds: Dataset,
        kind: str,
        columns: Sequence[str],
        rows: Iterable[tuple[Any, ...]],
    ) -> str:
        """COPY `rows` into this transaction's empty temp staging table of `ds` and return its quoted name.

        The table (`LIKE` the facts table, dropped at commit) is created once per transaction and
        emptied on every call, so a loop over many groups reuses it. `kind` keeps the fact and key
        staging tables apart. psycopg's text-format COPY sends `None` as NULL, lists as `text[]`
        and datetimes with their zone.
        """
        name = quote_ident(f"_stage_{kind}_{ds.name}")
        con.exec_driver_sql(
            f"CREATE TEMP TABLE IF NOT EXISTS {name} (LIKE {facts_table(ds.name)}) ON COMMIT DROP"
        )
        con.exec_driver_sql(f"TRUNCATE {name}")
        driver = con.connection.driver_connection
        assert driver is not None
        listed = ", ".join(quote_ident(c) for c in columns)
        with driver.cursor() as cursor, cursor.copy(f"COPY {name} ({listed}) FROM STDIN") as copy:
            for row in rows:
                copy.write_row(row)
        return name

    def _append_versions(
        self,
        con: Connection,
        ds: Dataset,
        provider: str,
        entity: str,
        params_key: str,
        frame: pd.DataFrame,
        fetch_id: str,
        normaliser_version: str,
        now: datetime,
    ) -> int:
        """Append a version for each row that is new, or differs in value or labels from its key's latest.

        Bookkeeping columns (`fetch_id`, `first_seen_at`, `normaliser_version`) are not compared.
        Runs on `con`'s transaction (the caller holds the entity's advisory lock). Returns the
        number of rows written.
        """
        canonical = list(self._layouts[ds.name].columns)
        missing = [c for c in (*canonical, *_LABELS) if c not in frame.columns]
        if missing:
            raise ValueError(f"{provider}.normalise({ds.name}) lacks columns {missing}")
        if frame.empty:
            return 0
        frame = frame.reset_index(drop=True)
        if ds.key_columns:
            dupes = pd.DataFrame(frame.loc[frame.duplicated(list(ds.key_columns), keep=False)])
            if not dupes.empty:
                keys = sorted(
                    {
                        tuple(str(dupes[k].iloc[i]) for k in ds.key_columns)
                        for i in range(len(dupes))
                    }
                )
                raise ValueError(
                    f"{provider}.normalise({ds.name}) returned duplicate keys "
                    f"{list(ds.key_columns)}: {keys[:5]}"
                )
        elif len(frame) > 1:
            raise ValueError(
                f"{ds.name} is a keyless snapshot: normalise must return one row, got {len(frame)}"
            )
        known = pd.Series(pd.Timestamp(now), index=frame.index)
        if "known_at" in frame.columns:
            known = pd.to_datetime(frame["known_at"], utc=True).fillna(pd.Timestamp(now))
        fetch_ids = frame["fetch_id"] if "fetch_id" in frame.columns else [fetch_id] * len(frame)
        columns: dict[str, Iterable[Any]] = {c: frame[c] for c in canonical}
        columns |= {
            "entity": [entity] * len(frame),
            "provider": [provider] * len(frame),
            "params": [params_key] * len(frame),
            "fetch_id": fetch_ids,
            "first_seen_at": [now] * len(frame),
            "known_at": known,
            "normaliser_version": [normaliser_version] * len(frame),
            "repairs": frame["repairs"],
            "quality": frame["quality"].astype(str),
            "quality_reasons": frame["quality_reasons"],
        }
        names = list(columns)
        stage = self._stage(
            con,
            ds,
            "facts",
            names,
            zip(*(_cells(columns[n], n in _LIST_COLUMNS) for n in names), strict=True),
        )
        table = facts_table(ds.name)
        keys = ", ".join(quote_ident(k) for k in ds.key_columns)
        latest = (
            f"SELECT DISTINCT ON ({keys}) * FROM {table} WHERE {{where}} ORDER BY {keys}, version_seq DESC"
            if keys
            else f"SELECT * FROM {table} WHERE {{where}} ORDER BY version_seq DESC LIMIT 1"
        ).format(where="entity = :entity AND provider = :provider AND params = :params")
        join = (
            " AND ".join(
                f"i.{quote_ident(k)} IS NOT DISTINCT FROM l.{quote_ident(k)}"
                for k in ds.key_columns
            )
            or "true"
        )
        compared = [c for c in canonical if c not in ds.key_columns] + list(_LABELS)
        changed = " OR ".join(
            f"i.{quote_ident(c)} IS DISTINCT FROM l.{quote_ident(c)}" for c in compared
        )
        result = con.execute(
            text(
                f"WITH l AS ({latest}) INSERT INTO {table} ({', '.join(quote_ident(n) for n in names)}) "
                f"SELECT {', '.join('i.' + quote_ident(n) for n in names)} FROM {stage} i "
                f"LEFT JOIN l ON {join} WHERE l.entity IS NULL OR {changed}"
            ),
            {"entity": entity, "provider": provider, "params": params_key},
        )
        return result.rowcount

    def _persist(self, provider: Provider, ds: Dataset, outcome: FetchOutcome) -> str | None:
        """Persist one final outcome atomically: raw response, attempt(s), coverage, facts.

        An `ok` outcome whose normalisation (or settled cut, or version append) raises is not
        a crash: the transaction rolls back (no raw-response row, coverage or facts; the blob
        may stay), an `error` attempt `normalise: <type>: <message> (payload <hash>)` is
        logged in a transaction of its own, and that message is returned so `_pass` can raise
        `SourceUnavailable` once the provider level is done. Returns None otherwise.
        """
        item, now = outcome.item, self._clock.now()
        params_key = _params_key(item.params)
        payload_hash = ""
        try:
            raw: RawResponse | None = None
            frame: pd.DataFrame | None = None
            if outcome.kind == "ok":
                payload_hash = self._raw_blobs.put(outcome.payload)
                raw = RawResponse(
                    raw_id=uuid.uuid4().hex,
                    provider=provider.name,
                    dataset=ds.name,
                    entity=item.entity,
                    interval=item.interval,
                    params=item.params,
                    payload_hash=payload_hash,
                    fetched_at=now,
                    library_version=provider.library_version,
                )
                try:
                    frame = _settled_only(
                        ds, provider.normalise(ds, raw, outcome.payload), outcome.settled_through
                    )
                except Exception as exc:
                    raise _NormaliseError(exc) from exc
            with self._engine_for(ds.name).begin() as con:
                self._lock(con, ds.name, item.entity, provider.name, params_key)
                state = self._state(con, ds.name, item.entity, provider.name, params_key)
                new_state = apply_outcome(ds, state, outcome, now)
                attempts: list[tuple[AttemptKind, DateInterval | None, str]] = [
                    (outcome.kind, item.interval, outcome.message)
                ]
                interval, through = item.interval, outcome.settled_through
                if raw and frame is not None:
                    self._insert_raw(con, raw, through)
                    version = provider.normaliser_version(ds.name)
                    try:
                        self._append_versions(
                            con,
                            ds,
                            provider.name,
                            item.entity,
                            params_key,
                            frame,
                            raw.raw_id,
                            version,
                            now,
                        )
                    except Exception as exc:
                        raise _NormaliseError(exc) from exc
                    if interval and through and interval.end > through:
                        tail = DateInterval(
                            start=max(interval.start, through + _ONE_DAY), end=interval.end
                        )
                        attempts.append(("unsettled", tail, "after settled_through"))
                for kind, span, message in attempts:
                    self._log_attempt(con, provider.name, ds.name, item, kind, span, now, message)
                if new_state != state:
                    self._upsert_coverage(
                        con, ds.name, item.entity, provider.name, params_key, new_state
                    )
        except _NormaliseError as failure:
            exc = failure.__cause__ or failure
            message = (
                f"normalise: {type(exc).__name__}: {exc} (payload {payload_hash or 'unstored'})"
            )
            with self._engine_for(ds.name).begin() as con:
                self._log_attempt(
                    con, provider.name, ds.name, item, "error", item.interval, now, message
                )
            return message
        return None

    @staticmethod
    def _upsert_coverage(
        con: Connection,
        dataset: str,
        entity: str,
        provider: str,
        params_key: str,
        state: CoverageState,
    ) -> None:
        """Insert or replace one coverage row (`ON CONFLICT` on its primary key)."""
        con.execute(
            text(
                "INSERT INTO coverage (dataset, entity, provider, params, state) "
                "VALUES (:d, :e, :p, :k, CAST(:s AS jsonb)) "
                "ON CONFLICT (dataset, entity, provider, params) DO UPDATE SET state = EXCLUDED.state"
            ),
            {
                "d": dataset,
                "e": entity,
                "p": provider,
                "k": params_key,
                "s": state.model_dump_json(),
            },
        )

    def _log_tripped_empties(
        self, provider: Provider, ds: Dataset, held: list[FetchOutcome]
    ) -> None:
        """Log the `empty` attempts of a dropped streak (breaker tripped, or the run failed) without caching them (entities stay unknown)."""
        now = self._clock.now()
        with self._engine_for(ds.name).begin() as con:
            for outcome in held:
                self._log_attempt(
                    con, provider.name, ds.name, outcome.item, "empty", outcome.item.interval, now,
                    "not cached: empty streak dropped (breaker tripped or run failed)",
                )  # fmt: skip

    @staticmethod
    def _insert_raw(con: Connection, raw: RawResponse, settled_through: date | None) -> None:
        iv = raw.interval
        con.execute(
            text(
                "INSERT INTO raw_responses (raw_id, provider, dataset, entity, params, interval_start, "
                "interval_end, settled_through, payload_hash, fetched_at, library_version) VALUES "
                "(:raw_id, :provider, :dataset, :entity, :params, :start, :end, :settled, :hash, "
                ":fetched, :library)"
            ),
            {
                "raw_id": raw.raw_id, "provider": raw.provider, "dataset": raw.dataset,
                "entity": raw.entity, "params": _params_key(raw.params),
                "start": iv.start if iv else None, "end": iv.end if iv else None,
                "settled": settled_through, "hash": raw.payload_hash, "fetched": raw.fetched_at,
                "library": raw.library_version,
            },
        )  # fmt: skip

    @staticmethod
    def _log_attempt(
        con: Connection,
        provider: str,
        dataset: str,
        item: WorkItem,
        kind: AttemptKind,
        span: DateInterval | None,
        at: datetime,
        message: str,
    ) -> None:
        con.execute(
            text(
                "INSERT INTO attempts (provider, dataset, entity, params, interval_start, interval_end, "
                "kind, attempted_at, message) VALUES (:provider, :dataset, :entity, :params, :start, "
                ":end, :kind, :at, :message)"
            ),
            {
                "provider": provider, "dataset": dataset, "entity": item.entity,
                "params": _params_key(item.params), "start": span.start if span else None,
                "end": span.end if span else None, "kind": kind, "at": at, "message": message,
            },
        )  # fmt: skip

    # -- fetching ----------------------------------------------------------------------------

    @staticmethod
    def _items(
        dataset: str, entity: str, params: Mapping[str, str], gaps: Sequence[DateInterval | None]
    ):
        return [
            WorkItem(dataset=dataset, entity=entity, interval=g, params=dict(params)) for g in gaps
        ]

    async def ensure(
        self,
        dataset: str,
        entities: Sequence[str],
        interval: DateInterval | None = None,
        *,
        params: Mapping[str, str] = {},
    ) -> None:
        """Fill gaps for many entities at once, batched per provider and persisted per outcome.

        Each entity walks the dataset's provider chain: a provider that is `known_empty` or
        answers `empty` passes the entity on, unless it already holds facts for the requested
        range (then those are served and nothing is fetched). When an outcome reports
        `restated_before`, the plan is made once more so the restated history is refetched in
        this same call.

        Raises:
            SourceUnavailable: an offline gap, an `error` outcome after retries, or a `normalise`
                failure (nothing cached; the other entities are persisted).
            GlobalFailure: from the provider's limiter (incl. the error/empty circuit breakers) or
                `fetch`; finished items stay persisted. A tripped empty streak is logged, not cached.
        """
        ds = self._dataset(dataset)
        for _ in range(_MAX_PASSES):
            if not await self._pass(ds, list(dict.fromkeys(entities)), interval, params):
                return

    async def _pass(
        self,
        ds: Dataset,
        entities: list[str],
        interval: DateInterval | None,
        params: Mapping[str, str],
    ) -> bool:
        """One planning pass down the provider chain; True when a restatement dropped coverage."""
        params_key = _params_key(params)
        restated = False
        pending = entities
        for provider in self._chains[ds.name]:
            if not pending:
                break
            work: list[WorkItem] = []
            passed: list[str] = []
            for entity in pending:
                state = self._state(None, ds.name, entity, provider.name, params_key)
                plan = plan_gaps(ds, state, interval, self._clock.now())
                if plan.known_empty:
                    if not self._has_facts(ds, entity, provider.name, params_key, interval):
                        passed.append(entity)
                elif plan.snapshot_due:
                    work += self._items(ds.name, entity, params, [None])
                else:
                    work += self._items(ds.name, entity, params, plan.gaps)
            if work:
                if self._offline:
                    gap = work[0]
                    raise SourceUnavailable(
                        f"offline: {ds.name} for {gap.entity} is not stored by {provider.name} "
                        f"(requested {interval})"
                    )

                normalise_failures: list[tuple[str, str]] = []

                async def persist(
                    outcome: FetchOutcome,
                    provider: Provider = provider,
                    failures: list[tuple[str, str]] = normalise_failures,
                ) -> None:
                    if failed := self._persist(provider, ds, outcome):
                        failures.append((outcome.item.entity, failed))

                async def tripped(held: list[FetchOutcome], provider: Provider = provider) -> None:
                    self._log_tripped_empties(provider, ds, held)

                outcomes = await run_items(
                    provider, ds, work, self._limiters[provider.name], persist, tripped
                )
                if normalise_failures:
                    entity, message = normalise_failures[0]
                    raise SourceUnavailable(
                        f"{ds.name} for {entity} from {provider.name} failed: {message}"
                        + (
                            f" (+{len(normalise_failures) - 1} more)"
                            if len(normalise_failures) > 1
                            else ""
                        )
                    )
                for outcome in outcomes:
                    if outcome.kind == "error":
                        raise SourceUnavailable(
                            f"{ds.name} for {outcome.item.entity} from {provider.name} failed: "
                            f"{outcome.message or 'error'}"
                        )
                restated |= any(o.restated_before is not None for o in outcomes)
                for entity in dict.fromkeys(o.item.entity for o in outcomes if o.kind == "empty"):
                    if not self._has_facts(ds, entity, provider.name, params_key, interval):
                        passed.append(entity)
            pending = passed
        return restated

    async def get(
        self,
        dataset: str,
        entity: str,
        interval: DateInterval | None = None,
        *,
        as_of: date | None = None,
        params: Mapping[str, str] = {},
        include_rejected: bool = False,
    ) -> SourceSlice:
        """`ensure` for one entity, then `query`. Raises `SourceUnavailable` when data can't be served."""
        await self.ensure(dataset, [entity], interval, params=params)
        return self.query(
            dataset, entity, interval, as_of=as_of, params=params, include_rejected=include_rejected
        )

    # -- expire --------------------------------------------------------------------------------

    def expire(self, dataset: str, provider: str, entities: Sequence[str]) -> int:
        """Make the next `get`/`ensure` fetch these snapshot entities of `provider` again.

        Clears `snapshot_at` and `empty_at` on the entity's coverage (every params variant), so
        `plan_gaps` finds the snapshot due and no cached `empty` answer short-circuits it. Raw
        responses and fact versions stay: the re-fetch appends versions as usual and `as_of`
        reads before it still see the old ones. Entities with no coverage row are skipped and
        listed in the `expirations` log row written by this call. Returns the number expired.
        Raises `ValueError` for an unknown dataset or provider or a date-axis dataset.
        """
        ds = self._dataset(dataset)
        if provider not in self._providers:
            raise ValueError(f"unknown provider {provider!r}")
        if ds.axis != "none":
            raise ValueError(
                f"dataset {dataset!r} is not a snapshot dataset: settled date-axis coverage never expires"
            )
        unique = list(dict.fromkeys(entities))
        known: set[str] = set()
        with self._engine_for(dataset).begin() as con:
            # sorted: advisory locks are always taken in (entity, params) order, so two overlapping
            # calls (or a renormalise) cannot wait on each other in a cycle
            for entity in sorted(unique):
                rows = con.execute(
                    text(
                        "SELECT params FROM coverage WHERE dataset = :d AND entity = :e AND provider = :p "
                        "ORDER BY params"
                    ),
                    {"d": dataset, "e": entity, "p": provider},
                ).all()
                if rows:
                    known.add(entity)
                for (params_key,) in rows:
                    self._lock(
                        con, dataset, entity, provider, params_key
                    )  # a persist may be rewriting it
                    state = self._state(con, dataset, entity, provider, params_key)
                    cleared = state.model_copy(update={"snapshot_at": None, "empty_at": None})
                    self._upsert_coverage(con, dataset, entity, provider, params_key, cleared)
            unknown = [e for e in unique if e not in known]
            expired = len(known)
            con.execute(
                text(
                    "INSERT INTO expirations (dataset, provider, expired_at, expired, unknown) "
                    "VALUES (:d, :p, :at, :n, CAST(:u AS jsonb))"
                ),
                {
                    "d": dataset,
                    "p": provider,
                    "at": self._clock.now(),
                    "n": expired,
                    "u": json.dumps(unknown),
                },
            )
        return expired

    # -- renormalise -------------------------------------------------------------------------

    def renormalise(self, dataset: str, provider: str, *, retract: bool = False) -> int:
        """Rebuild facts for (dataset, provider) from stored raw responses; never calls `fetch`.

        Re-runs `provider.normalise` over every raw response, oldest first, keeps per key the
        row from the newest raw response (so a restated key is not replayed through its stale
        value), and appends a version wherever that differs in values or labels from the key's
        latest version, stamped with the provider's current `normaliser_version`. All appends
        and the `renormalisations` log row are one transaction. Returns the rows written.

        With `retract=True`, every version of a key that is in the facts table for an
        (entity, params) group but is produced by none of that group's raw responses under the
        current normaliser (after the settled-only cut) is deleted too: the one exception to
        append-only facts (documentation/design/core/source-store.md, Source store). A group without stored
        raw responses is left alone, and keyless snapshot datasets are never retracted. Coverage
        is untouched. The count of deleted rows is logged as `rows_retracted`.
        """
        ds = self._dataset(dataset)
        try:
            prov = self._providers[provider]
        except KeyError:
            raise ValueError(f"unknown provider {provider!r}") from None
        started, version = self._clock.now(), prov.normaliser_version(dataset)
        with self._engine_for(dataset).connect() as con:
            settled = {
                raw_id: through
                for raw_id, through in con.execute(
                    text(
                        "SELECT raw_id, settled_through FROM raw_responses WHERE dataset = :d AND provider = :p"
                    ),
                    {"d": dataset, "p": provider},
                ).all()
            }
        raws = self.raw_responses(dataset, provider)
        groups: dict[tuple[str, str], list[pd.DataFrame]] = {}
        for raw in raws:  # oldest first; normalise everything before writing anything
            frame = _settled_only(
                ds,
                prov.normalise(ds, raw, self._raw_blobs.get(raw.payload_hash)),
                settled[raw.raw_id],
            )
            groups.setdefault((raw.entity, _params_key(raw.params)), []).append(
                frame.assign(fetch_id=raw.raw_id)
            )
        written = retracted = 0
        with self._engine_for(dataset).begin() as con:
            for entity, params_key in sorted(groups):  # sorted: a global lock order (see `expire`)
                frames = groups[(entity, params_key)]
                merged = pd.concat(frames, ignore_index=True)
                merged = (
                    merged.drop_duplicates(list(ds.key_columns), keep="last")  # newest raw wins
                    if ds.key_columns
                    else merged.tail(1)
                )
                self._lock(con, dataset, entity, provider, params_key)
                written += self._append_versions(
                    con, ds, provider, entity, params_key, merged, "", version, started
                )
                if retract and ds.key_columns:
                    retracted += self._retract_unproduced(
                        con, ds, provider, entity, params_key, merged
                    )
            con.execute(
                text(
                    "INSERT INTO renormalisations (dataset, provider, normaliser_version, started_at, "
                    "finished_at, raw_responses_read, rows_written, rows_retracted) VALUES "
                    "(:d, :p, :v, :s, :f, :r, :w, :x)"
                ),
                {"d": dataset, "p": provider, "v": version, "s": started, "f": self._clock.now(),
                 "r": len(raws), "w": written, "x": retracted},
            )  # fmt: skip
        return written

    def _retract_unproduced(
        self,
        con: Connection,
        ds: Dataset,
        provider: str,
        entity: str,
        params_key: str,
        produced: pd.DataFrame,
    ) -> int:
        """Delete every version of the group's keys that are not in `produced`; returns rows deleted.

        Runs on `con`'s transaction. `produced` is the group's merged normaliser output; its keys
        are COPYed into a staging table and anti-joined.
        """
        keys = list(ds.key_columns)
        usable = not produced.empty and all(k in produced.columns for k in keys)
        stage = self._stage(
            con,
            ds,
            "keys",
            keys,
            zip(*(_cells(produced[k], False) for k in keys), strict=True) if usable else (),
        )
        table = facts_table(ds.name)
        absent = " AND ".join(
            f"p.{quote_ident(k)} IS NOT DISTINCT FROM f.{quote_ident(k)}" for k in keys
        )
        return con.execute(
            text(
                f"DELETE FROM {table} f WHERE f.entity = :entity AND f.provider = :provider "
                f"AND f.params = :params AND NOT EXISTS (SELECT 1 FROM {stage} p WHERE {absent})"
            ),
            {"entity": entity, "provider": provider, "params": params_key},
        ).rowcount


def _cell(value: Any) -> Any:
    """A pandas value as something psycopg dumps: NaN/NaT/NA as None, Timestamp as datetime, numpy scalar as Python."""
    if value is None or value is pd.NaT or value is pd.NA:
        return None
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


def _cells(values: Iterable[Any], labels: bool) -> list[Any]:
    """A column as COPY cell values; `labels` columns hold lists of strings (copied as `text[]`)."""
    return [list(v or ()) for v in values] if labels else [_cell(v) for v in values]
