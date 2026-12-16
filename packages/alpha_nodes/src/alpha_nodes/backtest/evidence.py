"""Walk-forward rank-IC evidence for the portfolio backtest (design/finance/evaluation.md, Portfolio backtest).

At each formation date a signal's evidence in a market is measured only from one-month returns
that had already ended, so the live guard (`portfolio.build.guard_evidence`) passes and the
backtest cannot see the future. The per-month IC series is computed once per signal and market;
`walk_forward_evidence` then slices it at each formation date.
"""

from collections.abc import Mapping
from datetime import date

import numpy as np
import pandas as pd

from alpha_nodes.backtest.models import EvidenceSpec
from alpha_nodes.evaluation.metrics import tstats
from alpha_nodes.kernels import forward_returns, rank_ic, trailing_mean
from alpha_nodes.portfolio.models import SignalEvidence

EVIDENCE_SOURCE = "backtest:walk-forward"


def _day(formation: pd.DatetimeIndex, i: int) -> date:
    """The calendar date of formation row `i`."""
    return formation.to_pydatetime()[i].date()


def _window_rows(series: np.ndarray, t: int, window: int | None) -> np.ndarray:
    """Indices of the finite IC rows usable at formation `t` (rows `<= t - 2`), the last `window` when given.

    The one place the walk-forward window is chosen; mean, standard error and the window dates all derive from it.
    """
    rows = np.flatnonzero(np.isfinite(np.asarray(series, dtype=np.float64)[: max(t - 1, 0)]))
    return rows if window is None else rows[-window:]


def ic_series(pct: np.ndarray, levels: np.ndarray, min_names: int = 20) -> np.ndarray:
    """Rank IC per formation row of signal percentiles `pct` against the next one-month return.

    `pct` and `levels` are `(formation x symbols)` for one market; the return is
    `forward_returns(levels, 1)`, so row `s` uses the month from formation `s` to `s + 1` and is
    only known at `s + 1`. The ranking is market-wide (no groups), as in the signal lab's
    market-ranking h=1 IC. NaN where fewer than `min_names` names have both values.
    """
    return rank_ic(pct, forward_returns(levels, 1), None, 1, min_names)


def walk_forward_evidence(
    ic: Mapping[str, np.ndarray],
    formation: pd.DatetimeIndex,
    t: int,
    market: str,
    spec: EvidenceSpec,
) -> list[SignalEvidence]:
    """Each signal's `SignalEvidence` in `market` at formation index `t`, from returns that ended before it.

    Uses IC rows `s <= t - 2`, i.e. months whose return ends at `formation[s + 1] < formation[t]`
    (the month ending at `formation[t]` itself is excluded). With `n_months >= spec.min_months` finite
    rows (the last `spec.window_months` when rolling) the evidence is `measured`: mean, standard
    error (EWC, `tstats(...).se_ewc`), count, `window_start = formation[first s]`, `window_end = formation[last s + 1]`. Otherwise
    it is `unmeasured` with `ic_mean` 0 (weight zero in the blend) and `window_end = formation[t - 1]`.
    """
    if not 1 <= t < len(formation):
        raise ValueError(f"t must be in [1, {len(formation) - 1}], got {t}")
    window = spec.window_months if spec.window == "rolling" else None
    out: list[SignalEvidence] = []
    for signal_id, series in ic.items():
        rows = _window_rows(series, t, window)
        values = np.asarray(series, dtype=np.float64)[rows]
        mean, _, n = trailing_mean(values, values.size, None, spec.min_months)
        # The EWC standard error is the repo's convention for monthly IC (it allows for
        # autocorrelation); where it is undefined (zero variance) the signal stays unmeasured.
        se = tstats(pd.Series(values), 1).se_ewc if not np.isnan(mean) else None
        if se is None:
            out.append(
                SignalEvidence(
                    signal_id=signal_id, market=market, status="unmeasured", ic_mean=0.0,
                    n_months=n, window_end=_day(formation, t - 1), source=EVIDENCE_SOURCE,
                )
            )  # fmt: skip
            continue
        out.append(
            SignalEvidence(
                signal_id=signal_id, market=market, status="measured", ic_mean=mean, ic_se=se,
                n_months=n, window_start=_day(formation, int(rows[0])),
                window_end=_day(formation, int(rows[-1]) + 1), source=EVIDENCE_SOURCE,
            )
        )  # fmt: skip
    return out


MIN_CORR_NAMES = 5
"""Fewest names with every signal scored for a formation row to enter the score correlation."""


def walk_forward_corr(z: Mapping[str, np.ndarray], t: int, spec: EvidenceSpec) -> np.ndarray:
    """Time-averaged cross-sectional correlation of the signals' unit scores in one market, from rows before `t`.

    `z[signal_id]` is `(formation x symbols)` of one market's unit scores (NaN = unranked), signals in
    mapping order. The result is `(K, K)`: the mean over formation rows `s < t` (the last
    `spec.window_months` when rolling, as for the IC evidence) of that row's correlation matrix over the
    names scored on every signal. A row with fewer than `MIN_CORR_NAMES` such names, or a constant
    signal, is skipped; with no usable row the result is the identity (nothing known about the
    correlation). Scores at row `s` use only data known at `s`, so rows `< t` never look ahead.
    This is the `R` of the ridge blend (`kernels.portfolio.ridge_coefficients`; design/finance/portfolio.md,
    Signal scores).
    """
    arrays = np.stack([np.asarray(a, dtype=np.float64) for a in z.values()])  # (K, rows, names)
    rows = range(min(max(t, 0), arrays.shape[1]))
    if spec.window == "rolling" and spec.window_months is not None:
        rows = rows[-spec.window_months :]
    mats = []
    for s in rows:
        block = arrays[:, s, :]
        block = block[:, np.isfinite(block).all(axis=0)]
        if block.shape[1] < MIN_CORR_NAMES or (block.std(axis=1) == 0).any():
            continue
        mats.append(np.corrcoef(block))
    return np.mean(mats, axis=0) if mats else np.eye(arrays.shape[0])
