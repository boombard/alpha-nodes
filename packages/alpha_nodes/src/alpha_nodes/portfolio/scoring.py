"""Pure cross-sectional scoring: peer percentiles per signal, then the evidence-weighted composite.

`score_cross_section` is the one implementation of the ranking and blend rules. The shared
`signal_scores` node (`nodes/signal_scores.py`) calls it with values read from the stored peer
distributions, and the walk-forward backtest calls it with values as of each rebalance date, so a
backtest scores exactly as the live run does. See design/finance/portfolio.md, Signal scores.
"""

from collections.abc import Mapping, Sequence
from datetime import date

import numpy as np

from alpha_nodes.kernels.cross_section import peer_percentile
from alpha_nodes.kernels.portfolio import (
    blend_coefficients,
    composite,
    pool_ic,
    ridge_coefficients,
    unit_score,
)
from alpha_nodes.portfolio.models import BlendSpec, SignalEvidence, SignalScores, SignalSpec


def _percentiles(
    values: Sequence[float | None],
    chains: Sequence[Sequence[str]],
    by_label: Sequence[Mapping[str, float]] | None,
) -> dict[str, dict[int, float]]:
    """Percentile of every member with a value, per group label (a group is the members whose chain holds it).

    A member's value in a group is `by_label[i][label]` when given, else `values[i]`.
    """

    def value_in(i: int, label: str) -> float | None:
        return by_label[i].get(label, values[i]) if by_label is not None else values[i]

    members: dict[str, list[int]] = {}
    for i, chain in enumerate(chains):
        for label in chain:
            if value_in(i, label) is not None:
                members.setdefault(label, []).append(i)
    out: dict[str, dict[int, float]] = {}
    for label, idx in members.items():
        pct = peer_percentile(np.array([value_in(i, label) for i in idx], dtype=np.float64)[None, :])[0]
        out[label] = dict(zip(idx, map(float, pct), strict=True))
    return out


def _admitted(e: SignalEvidence | None, spec: SignalSpec, market: str) -> SignalEvidence | None:
    """The evidence row if it counts for this signal in this market (not unmeasured, market in `spec.markets`)."""
    applies = not spec.markets or market in spec.markets
    return e if e is not None and e.status != "unmeasured" and applies else None


def _coefficients(
    market: str,
    signals: Sequence[SignalSpec],
    evidence: Sequence[SignalEvidence],
    blend: BlendSpec,
    corr: np.ndarray | None = None,
) -> np.ndarray:
    """Blend coefficients of the signals in one market (zero where not admitted).

    Each signal's IC in this market is first pooled with its admitted ICs in every evidence
    market (`pool_ic`, `blend.pool_markets`); a market with no admitted row is never admitted
    by pooling. Status (`prior`) stays that of the market's own row. For `ridge` the pooled ICs go
    through `ridge_coefficients` with `corr` first; shrink and prior cap then apply as for the IC blend.
    """
    evidence_markets = sorted({e.market for e in evidence})
    at = evidence_markets.index(market) if market in evidence_markets else None
    found = {(e.signal_id, e.market): e for e in evidence}
    ic, admitted, is_prior = [], [], []
    for spec in signals:
        rows = [_admitted(found.get((spec.signal_id, m)), spec, m) for m in evidence_markets]
        pooled = pool_ic(
            np.array([e.ic_mean if e is not None else np.nan for e in rows]),
            np.array([e is not None for e in rows]),
            blend.pool_markets,
        )
        e = rows[at] if at is not None else None
        ic.append(pooled[at] if at is not None and e is not None else np.nan)
        admitted.append(e is not None)
        is_prior.append(e is not None and e.status == "prior")
    ic_arr, admitted_arr = np.array(ic), np.array(admitted)
    weighting = blend.weighting
    if weighting == "ridge":
        if corr is None:
            raise ValueError(f"weighting 'ridge' needs a score correlation (`corr`) for market {market!r}")
        ic_arr, weighting = ridge_coefficients(ic_arr, corr, blend.ridge_lambda, admitted_arr), "ic"
    return blend_coefficients(
        ic_arr, admitted_arr, np.array(is_prior),
        weighting=weighting, shrink_to_equal=blend.shrink_to_equal, max_prior_weight=blend.max_prior_weight,
    )  # fmt: skip


def score_cross_section(
    *,
    effective_date: date,
    signals: Sequence[SignalSpec],
    symbols: Sequence[str],
    markets: Sequence[str],
    sectors: Sequence[str | None],
    values: Mapping[str, Sequence[float | None]],
    chains: Mapping[str, Sequence[Sequence[str]]],
    min_peers: int,
    evidence: Sequence[SignalEvidence],
    blend: BlendSpec,
    unranked: Mapping[str, Sequence[bool]] | None = None,
    group_values: Mapping[str, Sequence[Mapping[str, float]]] | None = None,
    corr: Mapping[str, np.ndarray] | None = None,
) -> SignalScores:
    """Peer percentile per signal and member, then the per-market blend and composite.

    `values[signal_id][i]` is the raw value of `symbols[i]` (None = absent). `chains[signal_id][i]`
    lists the member's peer-group labels in fallback order; it belongs to every group in its chain
    and is ranked in the first group with at least `min_peers` *other* members holding a value
    (`SignalScores.groups` records it); an empty chain or no qualifying group gives no rank.
    The percentile is `peer_percentile` over the group's present values, member included. A signal
    with `markets` ranks only members of those markets (they still count as peers of others).
    `unranked[signal_id][i]` marks a member that counts as a peer in its groups but gets no rank
    (a fundamentals member with no region group, which still sits in the wider screen group).
    `group_values[signal_id][i][label]` is the member's value in that group where it differs from
    `values` (the stored value of each peer group is read as is, never assumed equal across groups).
    `corr[market]` is the `(K, K)` time-averaged cross-sectional correlation of the signals' unit
    scores in that market (signal order as `signals`); required for every market when
    `blend.weighting == "ridge"` (the backtest supplies it, `walk_forward_corr`), else ignored.

    Per market the coefficients are `blend_coefficients` over the market's evidence (`pool_ic`
    first, `blend.pool_markets`); a signal without admitted evidence there has weight 0 and is still
    listed in `weights_used`. The composite is `composite` of the unit scores: a missing rank scores
    0, and a member with no ranked signal has composite None.
    """
    n = len(symbols)
    pct = np.full((n, len(signals)), np.nan)
    group_keys: dict[str, list[str | None]] = {s.signal_id: [None] * n for s in signals}
    for k, spec in enumerate(signals):
        vals, chain = values[spec.signal_id], chains[spec.signal_id]
        by_group = _percentiles(vals, chain, group_values[spec.signal_id] if group_values is not None else None)
        skip = unranked[spec.signal_id] if unranked is not None else [False] * n
        for i in range(n):
            if vals[i] is None or skip[i] or (spec.markets and markets[i] not in spec.markets):
                continue
            for label in chain[i]:
                group = by_group.get(label, {})
                if len(group) - 1 >= min_peers:
                    pct[i, k], group_keys[spec.signal_id][i] = group[i], label
                    break

    z = np.column_stack([unit_score(pct[:, k], s.sign) for k, s in enumerate(signals)]) if signals else pct
    z = np.where(np.isnan(pct), np.nan, z)  # keep "no rank" visible to `composite`
    scores: list[float | None] = [None] * n
    weights_used: dict[str, dict[str, float]] = {}
    for market in sorted(set(markets)):
        b = _coefficients(market, signals, evidence, blend, corr.get(market) if corr is not None else None)
        weights_used[market] = {s.signal_id: float(b[k]) for k, s in enumerate(signals)}
        rows = [i for i, m in enumerate(markets) if m == market]
        for i, value in zip(rows, composite(z[rows], b), strict=True):
            scores[i] = None if np.isnan(value) else float(value)

    return SignalScores(
        effective_date=effective_date,
        signals=list(signals),
        symbols=list(symbols),
        markets=list(markets),
        sectors=list(sectors),
        percentiles={s.signal_id: [None if np.isnan(v) else float(v) for v in pct[:, k]] for k, s in enumerate(signals)},
        groups=group_keys,
        weights_used=weights_used,
        composite=scores,
        evidence=list(evidence),
    )
