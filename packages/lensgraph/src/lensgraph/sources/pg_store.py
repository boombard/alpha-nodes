"""Postgres point-in-time source store (layer 1 cache): open and read side.

`PostgresSourceStore` implements `SourceStore` (base.py) over one shared Postgres database
(SQLAlchemy Core, psycopg 3) and a `BlobStore` for the verbatim raw payloads. This module holds the
schema handling on open and every read; the write side (`ensure`, `get`, `expire`, `renormalise`)
raises `NotImplementedError` until the next task. See documentation/design/core/source-store.md,
Storage (Postgres); the fixed tables are Alembic-owned (db/alembic/sources), the per-dataset
`facts_<dataset>` tables are built here from `frame_schema` (pg_schema.py).

Reads match `DuckDBSourceStore`: same signatures, same `as_of` rule and the same frame dtypes. The
latest version per key is picked with `DISTINCT ON (keys) ... ORDER BY keys, version_seq DESC`. On a
10k-row, 3k-key toy table (EXPLAIN ANALYZE) both that and the `ROW_NUMBER` form scan the
(entity, provider, params, keys, version_seq DESC) index with no sort; `DISTINCT ON` ran in 2.9 ms
against 9.1 ms, so it is used (a snapshot dataset has no key and takes `ORDER BY version_seq DESC LIMIT 1`).
"""

import json
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

import pandas as pd
from sqlalchemy import Connection, Engine, text

from ..store.base import BlobStore
from .base import Clock, Provider, SourceStore
from .clock import SystemClock
from .coverage import CoverageState
from .duckdb_store import ExpirationRecord, RenormalisationRecord, _params_key, _PolicyOverride
from .models import (
    FACT_META_COLUMNS,
    Dataset,
    DateInterval,
    FetchAttempt,
    IntervalSet,
    RateLimitPolicy,
    RawResponse,
    SourceSlice,
)
from .pg_schema import (
    FactsSchema,
    SourceSchemaMismatch,
    additive_diff,
    create_facts_table_sql,
    facts_schema,
    quote_ident,
)

_ONE_DAY = timedelta(days=1)
_NOT_IMPLEMENTED = "PostgresSourceStore write side: next task (TASK-239)"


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


class PostgresSourceStore(SourceStore):
    """Point-in-time source store over a shared Postgres database and a `BlobStore`.

    Implements the `SourceStore` protocol's read side (documentation/design/core/source-store.md,
    Storage (Postgres)); writes raise `NotImplementedError`. Opening creates a missing facts table
    and records its schema hash, and never alters an existing one.

    Args:
        engine: the shared source-store database.
        raw_blobs: where verbatim provider payloads go (content-addressed).
        datasets: every dataset the store serves, by name.
        providers: per dataset, the fallback chain, primary first. A provider name must refer to
            one provider object across datasets.
        local_engine: the checkout's own database, used by `divergence="local_copy"`.
        divergence: what a facts layout that differs from the shared one does: `fail` raises
            `SourceSchemaMismatch`; `local_copy` routes the dataset to `local_engine` (not built yet).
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
        self._engine = engine
        self._local_engine = local_engine
        self._divergence = divergence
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
        self._layouts = {n: facts_schema(ds) for n, ds in self._datasets.items()}
        for name in self._datasets:
            self._open_dataset(name)

    @property
    def clock(self) -> Clock:
        """The store's clock; fetch nodes take "today" from it."""
        return self._clock

    @property
    def offline(self) -> bool:
        """True when the store never calls a provider; a node whose output depends on fetch success keys its memo on it."""
        return self._offline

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

    def _open_dataset(self, dataset: str) -> None:
        """Create or check one dataset's shared facts table; never alters an existing one.

        No `dataset_schemas` row: create the table and record the layout. Equal hash: shared.
        Different hash: `SchemaNotAdditive` if it is not an additive change, else `divergence`
        decides (documentation/design/core/source-store.md, Schema hash and divergence).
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
                return
        if stored.schema_hash == layout.schema_hash:
            return
        additive_diff(stored, layout)  # raises SchemaNotAdditive for anything but added columns
        if self._divergence == "fail":
            raise SourceSchemaMismatch(dataset, stored.schema_hash, layout.schema_hash)
        raise NotImplementedError("local_copy: TASK-240")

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
        with self._engine.connect() as con:
            state = con.execute(
                text(
                    "SELECT state FROM coverage WHERE dataset = :d AND entity = :e "
                    "AND provider = :p AND params = :k"
                ),
                {"d": dataset, "e": entity, "p": provider, "k": _params_key(params)},
            ).scalar()
        return (
            CoverageState.model_validate(state) if state is not None else CoverageState()
        ).settled

    def attempts(self, dataset: str | None = None, entity: str | None = None) -> list[FetchAttempt]:
        """The fetch-attempt log in the order attempts finished, optionally filtered."""
        where = [
            f"{c} = :{c}" for c, v in (("dataset", dataset), ("entity", entity)) if v is not None
        ]
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        with self._engine.connect() as con:
            rows = con.execute(
                text(
                    "SELECT provider, dataset, entity, params, interval_start, interval_end, kind, "
                    f"attempted_at, message FROM attempts {clause} ORDER BY seq"
                ),
                {"dataset": dataset, "entity": entity},
            ).all()
        return [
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

    def raw_responses(self, dataset: str, provider: str) -> list[RawResponse]:
        """Stored raw responses for a (dataset, provider), oldest first."""
        with self._engine.connect() as con:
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
        with self._engine.connect() as con:
            for name in sorted(set(datasets)):
                self._dataset(name)
                state[name] = [
                    con.execute(
                        text(f"SELECT max(seq) FROM {table} WHERE dataset = :d"), {"d": name}
                    ).scalar()
                    for table in ("renormalisations", "expirations")
                ]
        return json.dumps(state, sort_keys=True)

    def renormalisations(self) -> list[RenormalisationRecord]:
        """The `renormalise` run log, oldest first."""
        with self._engine.connect() as con:
            rows = con.execute(
                text(
                    "SELECT dataset, provider, normaliser_version, started_at, finished_at, "
                    "raw_responses_read, rows_written, rows_retracted FROM renormalisations ORDER BY seq"
                )
            ).all()
        return [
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

    def expirations(self) -> list[ExpirationRecord]:
        """The `expire` call log, oldest first."""
        with self._engine.connect() as con:
            rows = con.execute(
                text(
                    "SELECT dataset, provider, expired_at, expired, unknown FROM expirations ORDER BY seq"
                )
            ).all()
        return [
            ExpirationRecord(dataset=d, provider=p, at=_utc(at), expired=n, unknown=tuple(u))
            for d, p, at, n, u in rows
        ]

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
        with self._engine.connect() as con:
            rows = con.execute(
                text(
                    f"SELECT {select} FROM ({latest}) AS latest {rejected} ORDER BY {keys or 'entity'}"
                ),
                args,
            ).all()
        return self._frame(ds, columns, rows)

    def _frame(self, ds: Dataset, columns: list[str], rows: Sequence[Any]) -> pd.DataFrame:
        """A frame of `rows` with the dtypes `DuckDBSourceStore` returns (UTC meta times, list labels)."""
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
        with self._engine.connect() as con:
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

    # -- writing (next task) -------------------------------------------------------------------

    async def get(self, *args: Any, **kwargs: Any) -> SourceSlice:
        """Not built yet."""
        raise NotImplementedError(_NOT_IMPLEMENTED)

    async def ensure(self, *args: Any, **kwargs: Any) -> None:
        """Not built yet."""
        raise NotImplementedError(_NOT_IMPLEMENTED)

    def expire(self, dataset: str, provider: str, entities: Sequence[str]) -> int:
        """Not built yet."""
        raise NotImplementedError(_NOT_IMPLEMENTED)

    def renormalise(self, dataset: str, provider: str, *, retract: bool = False) -> int:
        """Not built yet."""
        raise NotImplementedError(_NOT_IMPLEMENTED)
