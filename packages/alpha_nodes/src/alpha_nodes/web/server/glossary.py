"""Per-campaign and per-run glossary snapshots: a blob plus a sidecar file.

See documentation/design/frontend.md, Views (Glossary) and F12. A snapshot is the `GlossaryExport`
stored in the blob store; `<store>/{campaigns|runs}/<id>/glossary.json` (`GlossarySidecar`) names
it, so the index needs no schema change and an old campaign shows the definitions it ran with.
Generic: it reads only the export, never a domain.
"""

from pathlib import Path
from typing import Literal

from lensgraph.glossary import GlossaryExport
from lensgraph.store.base import BlobStore
from pydantic import BaseModel, ConfigDict

from .access import check_id

Kind = Literal["campaigns", "runs"]
SIDECAR_NAME = "glossary.json"


class GlossarySidecar(BaseModel):
    """What `glossary.json` holds: the export's `content_hash` (for lookup by hash) and the blob it is stored as."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    content_hash: str
    blob_hash: str


def _sidecar_path(store_root: Path, kind: Kind, id: str) -> Path:
    check_id(id)
    return store_root / kind / id / SIDECAR_NAME


def write_glossary_snapshot(
    store_root: Path, kind: Kind, id: str, export: GlossaryExport, blobs: BlobStore
) -> GlossarySidecar:
    """Store `export` as a blob and write the sidecar of campaign/run `id`; returns the sidecar."""
    sidecar = GlossarySidecar(content_hash=export.content_hash, blob_hash=blobs.put(export))
    path = _sidecar_path(store_root, kind, id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(sidecar.model_dump_json())
    return sidecar


def _load(sidecar_path: Path, blobs: BlobStore) -> GlossaryExport:
    """The export a sidecar names; the blob must exist and be a `GlossaryExport`."""
    sidecar = GlossarySidecar.model_validate_json(sidecar_path.read_text())
    export = blobs.get(sidecar.blob_hash)
    if not isinstance(export, GlossaryExport):
        raise TypeError(f"{sidecar_path}: blob {sidecar.blob_hash} is not a GlossaryExport")
    return export


def read_glossary_snapshot(
    store_root: Path, kind: Kind, id: str, blobs: BlobStore
) -> GlossaryExport | None:
    """The snapshot stored for campaign/run `id`, or None when it has no sidecar."""
    path = _sidecar_path(store_root, kind, id)
    return _load(path, blobs) if path.exists() else None


def find_glossary_snapshot(
    store_root: Path, content_hash: str, blobs: BlobStore
) -> GlossaryExport | None:
    """The snapshot with `content_hash` among every campaign's and run's sidecars, or None."""
    for kind in ("campaigns", "runs"):
        for path in sorted((store_root / kind).glob(f"*/{SIDECAR_NAME}")):
            if GlossarySidecar.model_validate_json(path.read_text()).content_hash == content_hash:
                return _load(path, blobs)
    return None


def glossary_for(
    store_root: Path, kind: Kind, id: str, blobs: BlobStore, current: GlossaryExport
) -> tuple[GlossaryExport, Literal["snapshot", "current"]]:
    """The glossary campaign/run `id` ran with, else `current`, and which of the two it is."""
    snapshot = read_glossary_snapshot(store_root, kind, id, blobs)
    return (snapshot, "snapshot") if snapshot is not None else (current, "current")
