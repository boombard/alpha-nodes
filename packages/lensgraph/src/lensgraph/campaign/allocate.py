"""Campaign allocation: how many candidates to draw per stratum, and in what order.

Pure, deterministic functions with no I/O. They are the "allocate" and "draw" steps of the
campaign loop; see documentation/design/core/campaigns.md, Campaigns.
"""

import math
import random
from collections.abc import Mapping, Sequence
from fractions import Fraction

from pydantic import BaseModel, ConfigDict

from ..graph import ParamsError
from ..hashing import content_hash
from .models import BetaPrior, Quotas


class StratumState(BaseModel):
    """What the loop knows about one stratum when it allocates the next batch.

    Args:
        target: accepted candidates wanted (from `stratum_targets`).
        accepted: accepted so far (after review).
        passed: accepted after review; the pass-rate numerator.
        failed: rejected at any stage; the pass-rate counterpart.
        remaining: members not yet drawn.
    """

    model_config = ConfigDict(frozen=True)

    target: int
    accepted: int
    passed: int
    failed: int
    remaining: int


def _largest_remainder(weights: Mapping[str, int], total: int) -> dict[str, int]:
    """Split `total` over `weights` proportionally; leftovers go to the largest remainders.

    Ties break by name. All-zero weights give all zeros.
    """
    wsum = sum(weights.values())
    if wsum == 0:
        return dict.fromkeys(weights, 0)
    exact = {k: Fraction(w * total, wsum) for k, w in weights.items()}
    out = {k: math.floor(v) for k, v in exact.items()}
    left = total - sum(out.values())
    for k in sorted(exact, key=lambda k: (-(exact[k] - out[k]), k))[:left]:
        out[k] += 1
    return out


def stratum_targets(quotas: Quotas, sizes: Mapping[str, int]) -> dict[str, int]:
    """Split `quotas` into per-stratum accepted-count targets; `sizes` maps stratum -> members.

    A target is never lowered because a stratum is small (quotas are never relaxed silently;
    the shortfall report shows it later). Raises `ParamsError` if `explicit` names a stratum
    not in `sizes`, or `proportional` has no members at all.
    """
    if quotas.mode == "explicit":
        unknown = sorted(set(quotas.per_stratum_min) - set(sizes))
        if unknown:
            raise ParamsError(f"per_stratum_min names strata not in the population: {unknown}")
        return {s: quotas.per_stratum_min.get(s, 0) for s in sizes}
    if quotas.mode == "equal":
        return _largest_remainder(dict.fromkeys(sizes, 1), quotas.total_min)
    if sum(sizes.values()) == 0:
        raise ParamsError("proportional quotas need a population with members")
    return _largest_remainder(dict(sizes), quotas.total_min)


def pass_rate(prior: BetaPrior, passed: int, failed: int) -> float:
    """Posterior mean pass rate: (alpha + passed) / (alpha + beta + passed + failed)."""
    return (prior.alpha + passed) / (prior.alpha + prior.beta + passed + failed)


def allocate(
    states: Mapping[str, StratumState],
    *,
    prior: BetaPrior,
    batch_size: int,
    remaining_evaluations: int,
    per_stratum_max: int | None = None,
) -> dict[str, int]:
    """Decide how many candidates to draw from each stratum in the next batch.

    A stratum requests `ceil(deficit / pass_rate)` members (at most its `remaining`), or 0 if
    its target or `per_stratum_max` is met or it is exhausted. Requests are scaled down to
    `min(batch_size, remaining_evaluations)` by largest remainder (ties by name), giving every
    requesting stratum at least 1 while the cap allows. All zeros means nothing is left to draw.
    """
    requests: dict[str, int] = {}
    for name, s in states.items():
        done = s.accepted >= s.target or s.remaining == 0
        if per_stratum_max is not None and s.accepted >= per_stratum_max:
            done = True
        if done:
            requests[name] = 0
            continue
        rate = pass_rate(prior, s.passed, s.failed)
        requests[name] = min(s.remaining, math.ceil((s.target - s.accepted) / rate))

    cap = max(0, min(batch_size, remaining_evaluations))
    if sum(requests.values()) <= cap:
        return requests

    asking = sorted(k for k, v in requests.items() if v > 0)
    out = dict.fromkeys(requests, 0)
    if cap <= len(asking):
        for k in asking[:cap]:
            out[k] = 1
        return out
    extra = _largest_remainder({k: requests[k] - 1 for k in asking}, cap - len(asking))
    for k in asking:
        out[k] = 1 + extra[k]
    return out


def draw_order(members: Sequence[str], *, seed: int, stratum: str) -> list[str]:
    """Seeded shuffle of a stratum's members; the loop takes the next n each batch.

    Draws are therefore without replacement, reproducible and resumable. The result is a
    permutation of `sorted(members)`, independent of input order.
    """
    rng = random.Random(int(content_hash([seed, stratum]), 16))
    order = sorted(members)
    rng.shuffle(order)
    return order


def ranked_order(members: Sequence[str], scores: Mapping[str, float | None], *, descending: bool = True) -> list[str]:
    """A stratum's draw order under a ranked draw: best score first, ties by id.

    Members with no score (missing from `scores`, None or NaN) go last, by id. Independent of
    input order, so a resumed campaign draws the same sequence; see design/core/campaigns.md,
    Loop (the draw step).
    """
    scored: list[tuple[float, str]] = []
    unscored: list[str] = []
    for m in members:
        s = scores.get(m)
        if s is None or math.isnan(s):
            unscored.append(m)
        else:
            scored.append((-s if descending else s, m))
    return [m for _, m in sorted(scored)] + sorted(unscored)
