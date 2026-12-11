"""Finance post-panel reviewer: a `DossierReviewer` with a finance prompt that compares lens outputs.

See documentation/design/finance/lenses.md, Post-panel reviewer, and documentation/design/core/review.md,
Assessment brief and post-panel review.
"""

from pathlib import Path
from typing import ClassVar

from lensgraph.review import DossierReviewer

from alpha_nodes.glossary import FINANCE_GLOSSARY_DIR

_PROMPTS = Path(__file__).parent / "prompts"


class FinanceReviewer(DossierReviewer):
    """Compares a finished equity dossier's lens outputs with each other and with the run's brief.

    It reads each lens's stance, conviction, claims and flags (stances are shown on purpose) and cites
    them; finance runs configure no evidence nodes, so it never sees raw candidate data. The generic
    context-input mechanism of `DossierReviewer` stays available for a later macro-context input.

    Registered as `finance_reviewer`; a panel names it with `panel.reviewer`, and the panel wiring
    runs it as node `review`. It gives no stance or score and never re-scores the lenses. Flags
    are the core codes: `brief_conflict` (the only one that rejects in shipped configs), `evidence_gap`
    and `lens_disagreement` (both notes only). See design/finance/lenses.md, Post-panel reviewer.
    """

    name: ClassVar[str] = "finance_reviewer"
    prompt: ClassVar[Path] = _PROMPTS / "reviewer.md.j2"
    glossary: ClassVar[Path | None] = FINANCE_GLOSSARY_DIR
