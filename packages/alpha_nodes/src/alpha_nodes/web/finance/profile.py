"""The company's stored profile, read from the source store without taking its write lock.

See documentation/design/frontend.md, Views (`CompanyView`, header) and design/core/source-store.md, Source store
(read-only open). The population step fetched the profile, so it is stored; this only reads it.
"""

from datetime import date
from pathlib import Path
from typing import Any

from lensgraph.graph import ParamsError
from lensgraph.sources import SourcesConfig, build_source_store
from lensgraph.store.base import StoreLocked
from lensgraph.store.memory import InMemoryBlobStore

from ..views.cited import json_safe
from .models import SectionStatus

PROFILE_DATASET = "profile"
LOCKED_REASON = "source store in use by a running campaign"
MISSING_REASON = "no source store"


def _unavailable(reason: str) -> tuple[None, SectionStatus]:
    return None, SectionStatus(state="unavailable", error=reason)


def read_profile(
    store_root: Path, sources: SourcesConfig | None, candidate: str, as_of: date
) -> tuple[dict[str, Any] | None, SectionStatus]:
    """The stored profile row of `candidate` as known on `as_of`, and the status of the read.

    The store is opened read-only for this call and closed again (a read-write open would take the
    file lock and could block a campaign starting), offline, and only ever `query`ed, never
    `ensure`d, so nothing is fetched (F11). Values are JSON-safe.

    Args:
        store_root: the store directory holding `sources.duckdb`.
        sources: the campaign's `sources:` config; None when it recorded none.
        as_of: the snapshot date, so a later profile change is not shown for an earlier campaign.

    Returns:
        (row, status). `ok` with the row; `unavailable` with the reason when the store file is
        missing, held by another process (a running campaign) or cannot be built from the config;
        `not_fetched` (no stage) when the store holds no profile for the candidate.
    """
    if sources is None or PROFILE_DATASET not in sources.providers:
        return _unavailable(MISSING_REASON)
    # Only the profile's providers are built: another dataset's factory may need credentials this
    # viewer lacks, and building one creates its provider cache directory.
    kept = sources.providers[PROFILE_DATASET]
    narrowed = sources.model_copy(
        update={
            "providers": {PROFILE_DATASET: kept},
            "limits": {p: v for p, v in sources.limits.items() if p in kept},
        }
    )
    try:
        store = build_source_store(
            narrowed, store_root, InMemoryBlobStore(), offline=True, read_only=True
        )
    except FileNotFoundError:
        return _unavailable(MISSING_REASON)
    except StoreLocked:
        return _unavailable(LOCKED_REASON)
    except ParamsError as exc:
        return _unavailable(f"source store cannot be opened: {exc}")
    try:
        found = store.query(PROFILE_DATASET, candidate, as_of=as_of)
    finally:
        store.close()
    if found.empty or found.frame.empty:
        return None, SectionStatus(state="not_fetched")
    row = found.frame.iloc[-1].to_dict()
    return {str(k): json_safe(v) for k, v in row.items()}, SectionStatus(state="ok")
