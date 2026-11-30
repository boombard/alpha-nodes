"""Finance post-panel reviewer: a `DossierReviewer` with a finance prompt.

See documentation/design/finance.md, Post-panel reviewer, and documentation/design/core.md,
Assessment brief and post-panel review.
"""

from pathlib import Path
from typing import ClassVar

from lensgraph.review import DossierReviewer

_PROMPTS = Path(__file__).parent / "prompts"


class FinanceReviewer(DossierReviewer):
    """Judges a finished equity dossier's fit to the run's brief from its cited claims and flags.

    Registered as `finance_reviewer`; a panel names it with `panel.reviewer`, and the panel wiring
    runs it as node `review`. It gives no stance or score and never re-scores the lenses. Flags
    are the core codes only (`brief_conflict`, `evidence_gap`).
    """

    name: ClassVar[str] = "finance_reviewer"
    prompt: ClassVar[Path] = _PROMPTS / "reviewer.md.j2"
