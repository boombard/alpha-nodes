"""The finance `NodeRegistry`, referenced by run configs as `alpha_nodes.registry:build_registry`."""

from lensgraph.registry import NodeRegistry

from alpha_nodes.lenses.momentum_context import MomentumContext
from alpha_nodes.lenses.price_behaviour import PriceBehaviour
from alpha_nodes.lenses.price_vs_fundamentals import PriceVsFundamentals
from alpha_nodes.lenses.quality_value import QualityValue
from alpha_nodes.nodes.fetch import Fundamentals, FxRates, News, Prices, Profile
from alpha_nodes.nodes.fundamental_calcs import (
    AnnualFundamentals,
    BalanceSheet,
    CapitalReturns,
    CashGeneration,
    FundamentalTrend,
    Profitability,
)
from alpha_nodes.nodes.fundamental_peers import FundamentalPeerDistributionNode
from alpha_nodes.nodes.fundamental_rank import FUNDAMENTAL_RANK_NODES
from alpha_nodes.nodes.market_state import MarketState
from alpha_nodes.nodes.news import RecentNews
from alpha_nodes.nodes.peer_rank import (
    DrawdownRank,
    Momentum6Rank,
    MomentumRank,
    Reversal1mRank,
    RiskProfile,
    Season1yRank,
    VolatilityRank,
)
from alpha_nodes.nodes.peers import PeerDistributionNode
from alpha_nodes.nodes.price_calcs import (
    Drawdown,
    Momentum,
    PriceChart,
    TotalReturn,
    Trend,
    Volatility,
)
from alpha_nodes.nodes.signal_scores import SignalScoresNode
from alpha_nodes.nodes.valuation_calcs import Valuation, ValuationChange
from alpha_nodes.review import FinanceReviewer


def build_registry() -> NodeRegistry:
    """A registry of the finance nodes: fetch (`prices`, `profile`, `fx`, `fundamentals`, `news`),
    `peer_distribution`, `fundamental_peer_distribution`, its six rank nodes, `risk_profile`, `market_state`, `signal_scores`, the price, fundamentals
    and valuation calcs, `recent_news`, the three v1 lenses, `momentum_context` and the `finance_reviewer`.

    See documentation/design/finance/lenses.md (v1 lenses; Fundamentals).
    """
    registry = NodeRegistry()
    for node in (
        Prices, Profile, FxRates, PeerDistributionNode,
        TotalReturn, Momentum, Trend, Volatility, Drawdown, PriceChart,
        PriceBehaviour,
        MomentumRank, Momentum6Rank, Reversal1mRank, Season1yRank, VolatilityRank, DrawdownRank, RiskProfile,
        MarketState,
        Fundamentals, News, AnnualFundamentals, Profitability, BalanceSheet, CashGeneration,
        FundamentalTrend, Valuation, ValuationChange, CapitalReturns, RecentNews,
        QualityValue, PriceVsFundamentals, FinanceReviewer, MomentumContext,
        FundamentalPeerDistributionNode, SignalScoresNode,
        *FUNDAMENTAL_RANK_NODES,
    ):  # fmt: skip
        registry.register(node)
    return registry
