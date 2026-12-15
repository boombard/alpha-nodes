"""Portfolio policies: expected returns and covariance to target weights (design/finance/portfolio.md, Build and storage).

`MeanVariancePolicy` wraps the cvxpy optimiser (`optimise.py`) with costs by listing country;
`TopNEqualPolicy` equal-weights the highest composites under the sector and region caps. Both satisfy
`PortfolioPolicy`; `policy_for` picks one from `PortfolioSpec.policy`, so the build step and M13's
backtest swap policies by configuration only.
"""

import math
from collections.abc import Mapping
from typing import ClassVar

import numpy as np
from pydantic import BaseModel, ConfigDict

from alpha_nodes.conventions import MONTHS_PER_YEAR
from alpha_nodes.portfolio.models import (
    PolicyInputs,
    PortfolioError,
    PortfolioPolicy,
    PortfolioSpec,
    TargetWeights,
)
from alpha_nodes.portfolio.optimise import UNKNOWN_REGION, UNKNOWN_SECTOR, optimise_mean_variance
from alpha_nodes.portfolio.trades import MissingCostEntry


class Listing(BaseModel):
    """Where a symbol is listed: its country (cost-model key) and its listing currency (major code).

    `PolicyInputs` carries no listing data, so the build step hands it to the policy through
    `policy_for`. A currency other than the base currency adds `CostModel.fx_bps` to the costs.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    country: str
    currency: str


def _listing(listings: Mapping[str, Listing], symbol: str) -> Listing:
    """The listing of `symbol`; a symbol the caller gave none for is an error, never a default."""
    try:
        return listings[symbol]
    except KeyError:
        raise PortfolioError(f"no listing country for {symbol}") from None


def _ex_ante_vol(weights: np.ndarray, cov_monthly: np.ndarray) -> float:
    """Annualised volatility `sqrt(12 w'Sigma w)` of monthly-covariance weights."""
    return float(math.sqrt(max(MONTHS_PER_YEAR * float(weights @ cov_monthly @ weights), 0.0)))


class MeanVariancePolicy:
    """Long-only mean-variance weights from the cvxpy optimiser, with costs per listing country.

    Buy and sell costs are the cost model's bps for the symbol's listing country (plus `fx_bps` when
    its currency is not the base currency), as fractions; the flat fee stays in the trade list.
    """

    name: ClassVar[str] = "mean_variance"

    def __init__(self, listings: Mapping[str, Listing]) -> None:
        self._listings = listings

    def _costs(self, inputs: PolicyInputs) -> tuple[np.ndarray, np.ndarray]:
        """Per-name (buy, sell) cost fractions; `MissingCostEntry` when the cost model lacks a country."""
        cost, base = inputs.spec.cost, inputs.spec.base_currency
        buy, sell = [], []
        for symbol in inputs.expected.symbols:
            listing = _listing(self._listings, symbol)
            try:
                b, s = cost.buy_bps[listing.country], cost.sell_bps[listing.country]
            except KeyError:
                raise MissingCostEntry(
                    f"no cost entry for listing country {listing.country!r} (symbol {symbol})"
                ) from None
            fx = cost.fx_bps if listing.currency != base else 0.0
            buy.append((b + fx) / 1e4)
            sell.append((s + fx) / 1e4)
        return np.array(buy), np.array(sell)

    def target_weights(self, inputs: PolicyInputs) -> TargetWeights:
        """Optimise over `inputs.expected.symbols`; the optimiser's failures propagate (no fallback)."""
        buy, sell = self._costs(inputs)
        spec, symbols = inputs.spec, inputs.expected.symbols
        result = optimise_mean_variance(
            np.array(inputs.expected.mu),
            inputs.cov_monthly,
            sectors=inputs.sectors,
            current=np.array([inputs.current.get(s, 0.0) for s in symbols]),
            buy_cost=buy,
            sell_cost=sell,
            risk_aversion=spec.risk_aversion,
            max_weight=spec.max_weight,
            max_names=spec.max_names,
            sector_cap=spec.sector_cap,
            regions=inputs.regions,
            region_cap=spec.region_cap,
            region_caps=spec.region_caps,
        )
        weights = {s: float(w) for s, w in zip(symbols, result.weights, strict=True) if w > 0}
        return TargetWeights(
            formation_date=inputs.formation_date,
            policy=self.name,
            weights=weights,
            cash=1.0 - sum(weights.values()),
            solver_status=result.status,
            ex_ante_vol=result.ex_ante_vol_annual,
            binding=result.binding,
        )


class TopNEqualPolicy:
    """Equal weight on the highest composites, skipping names that would breach the sector or region cap.

    With `k = min(max_names, names)` the weight is `min(1/k, max_weight)`. Names are taken in
    descending composite order (ties: input order); one whose sector would pass `sector_cap`, or whose region would pass
    its cap (`region_caps`, else `region_cap`), is skipped, never relaxed, so fewer than `k` names may be held and the rest stays in cash.
    """

    name: ClassVar[str] = "top_n_equal"

    def target_weights(self, inputs: PolicyInputs) -> TargetWeights:
        """Pick the names greedily and report the annualised volatility of the result."""
        spec, expected = inputs.spec, inputs.expected
        k = min(spec.max_names, len(expected.symbols))
        weight = min(1.0 / k, spec.max_weight)
        order = sorted(range(len(expected.symbols)), key=lambda i: -expected.composite[i])
        used: dict[str, float] = {}
        used_region: dict[str, float] = {}
        chosen: list[int] = []
        for i in order:
            if len(chosen) == k:
                break
            sector = inputs.sectors[i] or UNKNOWN_SECTOR
            if spec.sector_cap is not None and used.get(sector, 0.0) + weight > spec.sector_cap + 1e-9:
                continue
            region = inputs.regions[i] or UNKNOWN_REGION
            cap = spec.region_cap_for(region)
            if cap is not None and used_region.get(region, 0.0) + weight > cap + 1e-9:
                continue
            used[sector] = used.get(sector, 0.0) + weight
            used_region[region] = used_region.get(region, 0.0) + weight
            chosen.append(i)
        w = np.zeros(len(expected.symbols))
        w[chosen] = weight
        return TargetWeights(
            formation_date=inputs.formation_date,
            policy=self.name,
            weights={expected.symbols[i]: weight for i in chosen},
            cash=1.0 - weight * len(chosen),
            solver_status=None,
            ex_ante_vol=_ex_ante_vol(w, inputs.cov_monthly),
            binding=[],
        )


def policy_for(spec: PortfolioSpec, listings: Mapping[str, Listing] | None = None) -> PortfolioPolicy:
    """The policy `spec.policy` names. `listings` (symbol -> `Listing`) is what the mean-variance costs need."""
    if spec.policy == "top_n_equal":
        return TopNEqualPolicy()
    return MeanVariancePolicy(listings or {})
