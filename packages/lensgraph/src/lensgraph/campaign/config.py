"""`CampaignConfig`: the YAML-loadable campaign file (see documentation/design/core/campaigns.md, Campaigns)."""

from pathlib import Path
from typing import Any

import yaml
from pydantic import Field

from ..config import RunWiring
from ..executor.limits import ResourceLimit
from .models import CampaignSpec


class CampaignConfig(RunWiring):
    """A `CampaignSpec` plus the `RunWiring` to run it from a file (shared with `RunConfig`).

    Args:
        campaign_registry: "module:attr" of a `CampaignRegistry`; None uses the default one.
        nodes, limits, profile_override: as in `RunSpec`, applied to every per-candidate run.
    """

    campaign_registry: str | None = None
    nodes: dict[str, dict[str, Any]] = Field(default_factory=dict)
    limits: dict[str, ResourceLimit] = Field(default_factory=dict)
    profile_override: str | None = None
    campaign: CampaignSpec

    @classmethod
    def from_yaml(cls, path: Path) -> "CampaignConfig":
        """Load from YAML; unknown keys raise a `ValidationError` naming them."""
        return cls.model_validate(yaml.safe_load(Path(path).read_text()))
