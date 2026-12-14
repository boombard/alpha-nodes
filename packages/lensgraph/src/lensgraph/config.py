"""Run configuration: environment settings and the YAML-loadable `RunConfig`.

See documentation/design/core/run-config.md, Run configuration.
"""

import importlib
import inspect
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict
from pydantic_settings import BaseSettings, SettingsConfigDict

from .run import RunSpec
from .sources.catalog import SourcesConfig
from .verdict import AssessmentBrief


class Settings(BaseSettings):
    """Process-wide settings read from `LENSGRAPH_*` environment variables.

    Args:
        store_root: where blobs and logs live (`StoreLocation.root`).
        local_model: model string for the `local` LLM profile (`LENSGRAPH_LOCAL_MODEL`).
        pg_url: Postgres server address without a database (psycopg DSN style).
        sources_db: database holding the source store.
        index_db: database holding the run index (a worktree points this at its own `wt_<name>`).
        raw_blobs: where raw provider responses are kept; None means `<store_root>/raw`.
        sources_divergence: what to do when the source store's schema has drifted from this
            checkout's (see design/core/source-store.md, Storage).
    """

    model_config = SettingsConfigDict(env_prefix="LENSGRAPH_", extra="ignore")
    store_root: Path = Path(".lensgraph")
    local_model: str | None = None
    pg_url: str = "postgresql+psycopg://lensgraph:lensgraph@localhost:5432"
    sources_db: str = "lensgraph_sources"
    index_db: str = "lensgraph_index"
    raw_blobs: Path | None = None
    sources_divergence: Literal["fail", "local_copy"] = "fail"


class RunWiring(BaseModel):
    """The file-level wiring shared by `RunConfig` and `CampaignConfig`: registry, services, brief, sources.

    Args:
        registry: "module:attr" of a `NodeRegistry` or a zero-arg factory returning one.
        services: "module:attr" of a mapping or a zero-arg factory returning one.
        sources: source-store wiring; `arun` builds the store and injects it as the `sources`
            service (see documentation/design/core/run-config.md, Run configuration).
    """

    model_config = ConfigDict(extra="forbid")
    registry: str
    services: str | None = None
    brief: AssessmentBrief | None = None
    sources: SourcesConfig | None = None


class RunConfig(RunWiring, RunSpec):
    """A `RunSpec` plus the `RunWiring` needed to run it from a file (wiring fields come last in YAML order)."""

    @classmethod
    def from_yaml(cls, path: Path) -> "RunConfig":
        """Load a config from YAML; unknown keys raise a `ValidationError` naming them."""
        return cls.model_validate(yaml.safe_load(Path(path).read_text()))


def load_sources_config(path: Path) -> SourcesConfig:
    """Load only the `sources:` section of a YAML file, validated as strictly as `RunConfig` does.

    Other top-level blocks (a run's panel, a lab's `lab:`) are ignored, so store-maintenance
    commands accept any config that wires sources. Raises `ValueError` naming `path` when there is
    no `sources:` section, and `ValidationError` for a bad one. See documentation/design/core/run-config.md,
    Run configuration.
    """
    doc = yaml.safe_load(Path(path).read_text())
    if not isinstance(doc, dict) or doc.get("sources") is None:
        raise ValueError(f"{path} has no `sources:` section")
    return SourcesConfig.model_validate(doc["sources"])


def load_object(ref: str) -> Any:
    """Import "pkg.mod:attr" and return it, calling it first if it is a zero-arg non-class callable.

    Raises `ImportError` or `AttributeError`, naming `ref`, for a bad module or attribute.
    """
    module_name, _, attr = ref.partition(":")
    if not module_name or not attr:
        raise ImportError(f"bad object reference {ref!r}; expected 'pkg.mod:attr'")
    try:
        obj: Any = importlib.import_module(module_name)
    except ImportError as exc:
        raise ImportError(f"cannot import {ref!r}: {exc}") from exc
    for part in attr.split("."):
        try:
            obj = getattr(obj, part)
        except AttributeError as exc:
            raise AttributeError(f"cannot resolve {ref!r}: {exc}") from exc
    if callable(obj) and not inspect.isclass(obj) and _takes_no_args(obj):
        return obj()
    return obj


def _takes_no_args(fn: Any) -> bool:
    """True if `fn` can be called with no arguments."""
    try:
        params = inspect.signature(fn).parameters.values()
    except (TypeError, ValueError):
        return False
    return all(p.default is not p.empty or p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD) for p in params)
