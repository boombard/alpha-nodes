"""Generic chart value types a node may output and a claim may cite.

See documentation/design/core/artifact-store.md, Reporting. A cited chart has kind "chart" in the run view (lineage.py).
"""

from datetime import date
from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator


class LineChart(BaseModel):
    """A titled set of line series over shared dates; domain-neutral, safe for blob stores."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    title: str
    x: list[date]
    series: dict[str, list[float | None]]  # series name -> y values, each as long as `x`
    y_label: str | None = None
    notes: dict[str, list[str | None]] = {}  # series name -> one free-text note per x point (None = no note)

    @model_validator(mode="after")
    def _check_series(self) -> Self:
        """Require at least one series, every series and notes list to match `x` in length, and notes only for series."""
        if not self.series:
            raise ValueError("LineChart needs at least one series")
        bad = sorted(n for n, ys in self.series.items() if len(ys) != len(self.x))
        if bad:
            raise ValueError(f"series {bad} must have the same length as x ({len(self.x)})")
        unknown = sorted(set(self.notes) - set(self.series))
        if unknown:
            raise ValueError(f"notes {unknown} are not series of this chart")
        bad_notes = sorted(n for n, notes in self.notes.items() if len(notes) != len(self.x))
        if bad_notes:
            raise ValueError(f"notes {bad_notes} must have the same length as x ({len(self.x)})")
        return self
