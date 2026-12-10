"""The `market_state` calc node: state of the candidate's market from its peer group's index (M11.2).

Reads the equal-weight total-return index in the shared `peer_distribution` and returns return,
volatility, trend and momentum-crash conditions as a blinded `MarketStateResult` for the M11 AI
momentum lens. See documentation/design/finance/lenses.md, Peer ranking (market state).
"""

from typing import ClassVar, Final

import numpy as np
import pandas as pd
from lensgraph.node import CalcNode, NodeContext

from alpha_nodes.geography import mic_country
from alpha_nodes.kernels import log_returns, realised_volatility, sma
from alpha_nodes.nodes.peer_rank import choose_group, profile_country
from alpha_nodes.peers import MarketStateResult, PeerDistribution

_BARS_12M: Final = 252
_BARS_24M: Final = 504
_VOL_SHORT: Final = 126
_VOL_LONG: Final = 756
_MA_WINDOW: Final = 200
_BARS_PER_YEAR: Final = 252


def _period_return(levels: np.ndarray, bars: int) -> float | None:
    """`L[-1] / L[-bars-1] - 1`, None when fewer than `bars + 1` levels."""
    if len(levels) < bars + 1:
        return None
    return float(levels[-1] / levels[-bars - 1] - 1.0)


def _vol(levels: np.ndarray, returns: int) -> float | None:
    """Annualised volatility of the last `returns` log returns, None when fewer than `returns + 1` levels."""
    if len(levels) < returns + 1:
        return None
    return float(realised_volatility(log_returns(levels[-(returns + 1) :]), _BARS_PER_YEAR))


def market_state_of(levels: list[float], constituents: int, peer_set: str) -> MarketStateResult:
    """The market-state fields of an index level series (last level = effective date)."""
    x = np.asarray(levels, dtype=np.float64)
    ma = float(sma(x, _MA_WINDOW)[-1]) if len(x) >= _MA_WINDOW else None
    r24, v126, v756 = _period_return(x, _BARS_24M), _vol(x, _VOL_SHORT), _vol(x, _VOL_LONG)
    return MarketStateResult(
        peer_set=peer_set,
        constituents=constituents,
        market_return_12m=_period_return(x, _BARS_12M),
        market_return_24m=r24,
        market_vol_126=v126,
        market_vol_756=v756,
        market_pct_above_ma=None if ma is None else float(x[-1] / ma - 1.0),
        crash_conditions=None
        if r24 is None or v126 is None or v756 is None
        else bool(r24 < 0 and v126 > v756),
    )


class MarketState(CalcNode):
    """State of the candidate's market: its peer group's equal-weight index (survivors only).

    The group is the candidate's listing country, else the pool when the country has fewer than
    `min_peers` symbols (`choose_group`). A candidate outside the screen, or a group with no index,
    gets all fields None and `peer_set="none"`. `crash_conditions` follows the bear-market,
    high-volatility pattern of research/price-behaviour.md. Not memoized (calc-node rule).
    """

    name: ClassVar[str] = "market_state"
    inputs: ClassVar[dict[str, str]] = {"peers": "peer_distribution", "profile": "profile"}
    output: ClassVar = MarketStateResult
    memoize: ClassVar[bool] = False  # calc-node rule
    code_deps: ClassVar = (market_state_of, choose_group, profile_country, mic_country)

    def run(  # type: ignore[override]
        self, ctx: NodeContext, peers: PeerDistribution, profile: pd.DataFrame
    ) -> MarketStateResult:
        """Compute the state from the chosen group's index; see the class docstring."""
        group = choose_group(profile_country(profile), peers)
        if group is None or not group.index_levels:
            return MarketStateResult(
                peer_set="none", constituents=0, market_return_12m=None, market_return_24m=None,
                market_vol_126=None, market_vol_756=None, market_pct_above_ma=None, crash_conditions=None,
            )  # fmt: skip
        constituents = group.index_counts[-1] if group.index_counts else 0
        return market_state_of(group.index_levels, constituents, group.key)
