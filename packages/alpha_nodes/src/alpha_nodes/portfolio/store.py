"""Stored portfolios: one JSON file per `PortfolioResult` (design/finance/portfolio.md, Build and storage).

Layout: `<store>/portfolios/<campaign_id>/<portfolio_id>.json`. JSON only, never pickle; the id is a
content hash, so saving the same inputs again rewrites the same file. Order tickets (`alpha-nodes orders`)
sit beside them in `<store>/portfolios/<campaign_id>/orders/<ticket_id>.json`.
"""

from pathlib import Path

from alpha_nodes.portfolio.models import OrderTicket, PortfolioError, PortfolioResult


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


def get_portfolio(store_root: Path, campaign_id: str, portfolio_id: str) -> PortfolioResult:
    """The stored portfolio of that id; `PortfolioError` when there is none."""
    path = portfolio_dir(store_root, campaign_id) / f"{portfolio_id}.json"
    if not path.is_file():
        raise PortfolioError(f"no stored portfolio {portfolio_id!r} for campaign {campaign_id}")
    return PortfolioResult.model_validate_json(path.read_text())


def orders_dir(store_root: Path, campaign_id: str) -> Path:
    """The folder holding a campaign's stored order tickets."""
    return portfolio_dir(store_root, campaign_id) / "orders"


def save_ticket(store_root: Path, ticket: OrderTicket) -> Path:
    """Write `ticket` under its campaign and `ticket_id` (the same inputs rewrite the same file); return the path."""
    path = orders_dir(store_root, ticket.campaign_id) / f"{ticket.ticket_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(ticket.model_dump_json(indent=2))
    return path


def latest_ticket(store_root: Path, campaign_id: str) -> OrderTicket | None:
    """The campaign's newest ticket (latest `as_of`, then latest file write), or None when none is stored."""
    folder = orders_dir(store_root, campaign_id)
    if not folder.is_dir():
        return None
    files = sorted(
        ((OrderTicket.model_validate_json(p.read_text()), p.stat().st_mtime_ns) for p in folder.glob("*.json")),
        key=lambda pair: (pair[0].as_of, pair[1]),
    )
    return files[-1][0] if files else None
