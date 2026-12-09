"""Finance post-panel reviewer: a `DossierReviewer` with a finance prompt.

See documentation/design/finance/lenses.md, Post-panel reviewer, and documentation/design/core/review.md,
Assessment brief and post-panel review.
"""

from pathlib import Path
from typing import ClassVar

from lensgraph.review import DossierReviewer

from alpha_nodes.glossary import FINANCE_GLOSSARY_DIR

_PROMPTS = Path(__file__).parent / "prompts"


class FinanceReviewer(DossierReviewer):
    """Judges a finished equity dossier's fit to the run's brief from its cited claims, flags and evidence.

    Evidence nodes named by `Panel.reviewer_evidence` (or `review.evidence` in a campaign), such as
    `cash_generation`, are read directly and cited as `<node>.<field>`; their fields are
    explained by the finance glossary's data dictionary.

    Registered as `finance_reviewer`; a panel names it with `panel.reviewer`, and the panel wiring
    runs it as node `review`. It gives no stance or score and never re-scores the lenses. Flags
    are the core codes only (`brief_conflict`, `evidence_gap`).
    """

    name: ClassVar[str] = "finance_reviewer"
    prompt: ClassVar[Path] = _PROMPTS / "reviewer.md.j2"
    glossary: ClassVar[Path | None] = FINANCE_GLOSSARY_DIR
