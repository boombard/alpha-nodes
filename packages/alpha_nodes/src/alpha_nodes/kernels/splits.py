"""Split-factor kernel: is a ratio the size of a stock split?

Shared by the yfinance price checks (close-to-close jumps) and the fundamentals adapters
(share counts of one period across filings, or of neighbouring periods). Provider-neutral;
see documentation/design/finance/providers.md, Data quality and Fundamentals: pinned conventions.
"""

SPLIT_FACTORS = (2, 3, 4, 5, 8, 10, 20)
"""Split factors recognised; each also counts as its inverse (a reverse split)."""
SPLIT_TOLERANCE = 0.03
"""Default relative distance from a split factor (or its inverse) that still counts as that split."""


def split_factor(ratio: float, tolerance: float = SPLIT_TOLERANCE) -> float | None:
    """The split factor `ratio` is within `tolerance` of, else None.

    The result is the nominal factor `k` or its inverse `1 / k` (reverse split), so a measured
    4.02 gives 4.0 and 0.249 gives 0.25. NaN, zero and negative ratios are not splits.
    """
    if not ratio > 0:
        return None
    for k in SPLIT_FACTORS:
        if abs(ratio / k - 1) <= tolerance:
            return float(k)
        if abs(ratio * k - 1) <= tolerance:
            return 1.0 / k
    return None
