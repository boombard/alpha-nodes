"""Source store contracts: models, provider/store/clock protocols, clocks."""

from .base import Clock, Provider, SourceStore, SourceUnavailable
from .catalog import ProviderContext, SourceCatalog, SourcesConfig, build_source_store
from .clock import FakeClock, SystemClock
from .duckdb_store import DuckDBSourceStore
from .models import (
    FACT_META_COLUMNS,
    AttemptKind,
    Dataset,
    DateInterval,
    FetchAttempt,
    FetchOutcome,
    IntervalSet,
    NormalisedMeta,
    OutcomeKind,
    ProviderCapabilities,
    Quality,
    RateLimitPolicy,
    RawResponse,
    SourceSlice,
    WorkItem,
)
from .node import DatasetFetch, DatasetFetchMany
from .pg_schema import FactsSchema, SchemaNotAdditive, SourceSchemaMismatch
from .pg_store import FactsSummaryRow, PostgresSourceStore

__all__ = [
    "FACT_META_COLUMNS",
    "AttemptKind",
    "Clock",
    "Dataset",
    "DatasetFetch",
    "DatasetFetchMany",
    "DateInterval",
    "DuckDBSourceStore",
    "FactsSchema",
    "FactsSummaryRow",
    "FakeClock",
    "FetchAttempt",
    "FetchOutcome",
    "IntervalSet",
    "NormalisedMeta",
    "OutcomeKind",
    "PostgresSourceStore",
    "Provider",
    "ProviderCapabilities",
    "ProviderContext",
    "Quality",
    "RateLimitPolicy",
    "RawResponse",
    "SchemaNotAdditive",
    "SourceCatalog",
    "SourceSchemaMismatch",
    "SourceSlice",
    "SourceStore",
    "SourceUnavailable",
    "SourcesConfig",
    "SystemClock",
    "WorkItem",
    "build_source_store",
]
