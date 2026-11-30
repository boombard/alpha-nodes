"""Toy population: a fixed list of strains with a `kind` stratum attr (for campaign tests)."""

from collections.abc import Mapping
from typing import Any, ClassVar

from lensgraph.campaign import Population, PopulationSnapshot
from lensgraph.types import CandidateRef

_KINDS = {"bacterium": 5, "yeast": 4, "archaeon": 2}


class ToyPopulation(Population):
    """Eleven strains over three kinds; `archaeon` has only two members."""

    name: ClassVar[str] = "toy_population"

    async def snapshot(self, services: Mapping[str, Any]) -> PopulationSnapshot:
        """Deterministic snapshot; ids are `<kind>-<n>`."""
        members = [
            CandidateRef(id=f"{kind}-{i}", attrs={"kind": kind})
            for kind, n in _KINDS.items()
            for i in range(1, n + 1)
        ]
        return PopulationSnapshot(members=sorted(members, key=lambda m: m.id))
