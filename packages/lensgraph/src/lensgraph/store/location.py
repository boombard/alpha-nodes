"""`StoreLocation`: where one store lives, resolved once from `Settings`.

Stores take a location instead of reading settings themselves, so tests and worktrees can point
them anywhere. See documentation/design/core/artifact-store.md, Run index on Postgres.
"""

from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict

from ..db.engine import dsn_for

if TYPE_CHECKING:  # config imports run, which imports the source catalog, which imports this module
    from ..config import Settings


class StoreLocation(BaseModel):
    """The resolved addresses a store opens: files under `root`, two Postgres databases, raw blobs.

    Args:
        root: directory for run-output blobs and logs.
        index_dsn: connection string of the run-index database.
        sources_dsn: connection string of the source-store database.
        raw_blobs: directory for raw provider responses (may be shared between checkouts).
        sources_divergence: policy when the source store's schema differs from this checkout's.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    root: Path
    index_dsn: str
    sources_dsn: str
    raw_blobs: Path
    sources_divergence: Literal["fail", "local_copy"] = "fail"

    @property
    def blobs_dir(self) -> Path:
        """Where run-output blobs are written."""
        return self.root / "blobs"

    @classmethod
    def from_settings(cls, settings: "Settings", root: Path | None = None) -> "StoreLocation":
        """Resolve `settings` into a location; `root` overrides `settings.store_root`.

        `raw_blobs` defaults to `<root>/raw` when the setting is unset.
        """
        root = settings.store_root if root is None else root
        return cls(
            root=root,
            index_dsn=dsn_for(settings.pg_url, settings.index_db),
            sources_dsn=dsn_for(settings.pg_url, settings.sources_db),
            raw_blobs=settings.raw_blobs if settings.raw_blobs is not None else root / "raw",
            sources_divergence=settings.sources_divergence,
        )
