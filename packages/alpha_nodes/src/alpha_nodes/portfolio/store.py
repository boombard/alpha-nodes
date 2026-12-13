"""Stored portfolios: one JSON file per `PortfolioResult` (design/finance/portfolio.md, Build and storage).

Layout: `<store>/portfolios/<campaign_id>/<portfolio_id>.json`. JSON only, never pickle; the id is a
content hash, so saving the same inputs again rewrites the same file.
"""

from pathlib import Path

from alpha_nodes.portfolio.models import PortfolioResult


def portfolio_dir(store_root: Path, campaign_id: str) -> Path:
    """The folder holding a campaign's stored portfolios."""
    return store_root / "portfolios" / campaign_id


def save_portfolio(store_root: Path, result: PortfolioResult) -> Path:
    """Write `result` under its campaign and id (replacing an earlier file of the same id); return the path."""
    path = portfolio_dir(store_root, result.campaign_id) / f"{result.portfolio_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(result.model_dump_json(indent=2))
    return path


def list_portfolios(store_root: Path, campaign_id: str) -> list[PortfolioResult]:
    """Every stored portfolio of the campaign, oldest `created_at` first (empty when none)."""
    folder = portfolio_dir(store_root, campaign_id)
    if not folder.is_dir():
        return []
    results = [PortfolioResult.model_validate_json(p.read_text()) for p in folder.glob("*.json")]
    return sorted(results, key=lambda r: (r.created_at, r.portfolio_id))


def latest_portfolio(store_root: Path, campaign_id: str) -> PortfolioResult | None:
    """The campaign's newest portfolio by `created_at`, or None when none is stored."""
    results = list_portfolios(store_root, campaign_id)
    return results[-1] if results else None
