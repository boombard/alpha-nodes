"""`Population`: where a campaign's candidates come from (see documentation/design/core/campaigns.md, Campaigns)."""

from collections.abc import Mapping
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict

from .models import PopulationSnapshot


class Population(BaseModel):
    """A registered, parameterised candidate source; params are the subclass's fields.

    `snapshot` must fill the campaign's stratum attr on every member, moving members without it
    to `excluded` with a reason. Population filters belong here, not in stages.
    """

    model_config = ConfigDict(extra="forbid")
    name: ClassVar[str]

    async def snapshot(self, services: Mapping[str, Any]) -> PopulationSnapshot:
        """Return the current candidate pool, sorted by id."""
        raise NotImplementedError
