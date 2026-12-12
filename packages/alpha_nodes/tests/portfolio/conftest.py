"""Toy fixtures for the portfolio contracts: 8 symbols over 2 regions and 3 sectors."""

from datetime import date

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.portfolio.models import (
    CostModel,
    PortfolioSpec,
    Quote,
    SignalEvidence,
    SignalScores,
    SignalSpec,
)

FORMATION = date(2026, 11, 30)
SYMBOLS = ["AAA.L", "BBB.L", "CCC.L", "DDD.L", "EEE", "FFF", "GGG", "HHH"]
MARKETS = ["GB", "GB", "GB", "GB", "US", "US", "US", "US"]
SECTORS = [
    "Financials",
    "Financials",
    "Energy",
    "Health Care",
    "Energy",
    "Energy",
    "Health Care",
    None,
]


@pytest.fixture
def cost_model() -> CostModel:
    return CostModel(
        buy_bps={"GB": 50.0, "US": 10.0}, sell_bps={"GB": 10.0, "US": 10.0},
        flat_fee={"GB": 5.0, "US": 5.0}, fx_bps=50.0, source="prior:toy",
    )  # fmt: skip


@pytest.fixture
def portfolio_spec(cost_model: CostModel) -> PortfolioSpec:
    return PortfolioSpec(cost=cost_model)


@pytest.fixture
def signal_specs() -> list[SignalSpec]:
    return [
        SignalSpec(signal_id="mom_12_1", source="peer_distribution", field="mom_12_1"),
        SignalSpec(
            signal_id="earnings_yield",
            source="fundamental_peer_distribution",
            field="earnings_yield",
        ),
    ]


@pytest.fixture
def evidence() -> list[SignalEvidence]:
    return [
        SignalEvidence(
            signal_id="mom_12_1", market="GB", status="measured", ic_mean=0.04, ic_se=0.01, n_months=120,
            window_start=date(2015, 1, 31), window_end=date(2025, 12, 31), source="lab:signal-lab-momentum",
        ),
        SignalEvidence(
            signal_id="earnings_yield", market="GB", status="prior", ic_mean=0.02,
            window_end=date(2025, 12, 31), source="prior:half-of-momentum-ic",
        ),
    ]  # fmt: skip


@pytest.fixture
def signal_scores(signal_specs: list[SignalSpec], evidence: list[SignalEvidence]) -> SignalScores:
    n = len(SYMBOLS)
    pct: list[float | None] = [i / (n - 1) for i in range(n)]
    no_groups: list[str | None] = [None] * n
    gb_us: list[str | None] = [*["GB"] * 4, *["US"] * 4]
    return SignalScores(
        effective_date=FORMATION,
        signals=signal_specs,
        symbols=SYMBOLS,
        markets=MARKETS,
        sectors=SECTORS,
        percentiles={"mom_12_1": pct, "earnings_yield": [*pct[:-1], None]},
        groups={"mom_12_1": gb_us, "earnings_yield": no_groups},
        weights_used={"GB": {"mom_12_1": 0.6, "earnings_yield": 0.4}, "US": {"mom_12_1": 1.0}},
        composite=[0.1 * i for i in range(n - 1)] + [None],
        evidence=evidence,
    )


@pytest.fixture
def weekly_returns() -> pd.DataFrame:
    """104 weeks of seeded toy returns, one column per symbol."""
    rng = np.random.default_rng(0)
    index = pd.date_range(end=FORMATION, periods=104, freq="W-FRI")
    return pd.DataFrame(rng.normal(0.002, 0.03, (104, len(SYMBOLS))), index=index, columns=SYMBOLS)


@pytest.fixture
def quotes() -> list[Quote]:
    return [
        Quote(symbol=s, price=10.0 + i, currency="GBP" if m == "GB" else "USD",
              fx_to_base=1.0 if m == "GB" else 0.8, listing_country=m, as_of=FORMATION)
        for i, (s, m) in enumerate(zip(SYMBOLS, MARKETS, strict=True))
    ]  # fmt: skip
