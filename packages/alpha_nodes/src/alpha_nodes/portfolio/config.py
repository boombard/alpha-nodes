"""The `portfolio:` block of a campaign YAML and the checks the finance CLI makes on it.

`lensgraph`'s campaign config forbids unknown keys and knows nothing of portfolios, so the finance
CLI reads this block itself and hands lensgraph the file without it (design/finance/portfolio.md,
Build and storage, Config). The block is a `PortfolioSpec` plus an optional holdings file path and an
optional `execution:` sub-block (`ExecutionSpec`, read by `alpha-nodes orders`); both stay out of the
contracts model and out of `portfolio_id`.
"""

from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from alpha_nodes.portfolio.models import ExecutionSpec, Holding, PortfolioSpec
from alpha_nodes.portfolio.trades import load_holdings

DRAW_NODE = "signal_scores"
"""The shared node a portfolio's campaign must draw by: its stored output is the portfolio's score input."""


class PortfolioConfigError(ValueError):
    """The campaign file's `portfolio:` block is invalid or its campaign cannot feed it."""


class PortfolioBlock(PortfolioSpec):
    """A `portfolio:` block: the spec plus `holdings` (a YAML holdings file path, relative to the config file)
    and `execution` (the order-offset rule; design/finance/portfolio.md, Orders)."""

    holdings: Path | None = None
    execution: ExecutionSpec = ExecutionSpec()

    @property
    def spec(self) -> PortfolioSpec:
        """The block as a plain `PortfolioSpec` (what is stored and hashed), without the path and `execution`."""
        return PortfolioSpec.model_validate(self.model_dump(exclude={"holdings", "execution"}))

    def holdings_path(self, config: Path) -> Path | None:
        """The holdings file resolved against the folder of `config`, or None when the block names none."""
        if self.holdings is None:
            return None
        return self.holdings if self.holdings.is_absolute() else config.parent / self.holdings


def read_document(config: Path) -> dict[str, Any]:
    """The campaign YAML as a mapping; `PortfolioConfigError` when it is not one."""
    try:
        doc = yaml.safe_load(config.read_text())
    except OSError as exc:
        raise PortfolioConfigError(f"cannot read config {config}: {exc.strerror or exc}") from exc
    except yaml.YAMLError as exc:
        raise PortfolioConfigError(f"{config} is not valid YAML: {exc}".replace("\n", " ")) from exc
    if not isinstance(doc, dict):
        raise PortfolioConfigError(f"{config} is not a YAML mapping")
    return doc


def parse_block(doc: dict[str, Any]) -> PortfolioBlock | None:
    """The validated `portfolio:` block of `doc`, or None when absent. Does not check the draw."""
    raw = doc.get("portfolio")
    if raw is None:
        return None
    try:
        return PortfolioBlock.model_validate(raw)
    except ValidationError as exc:
        parts = [f"portfolio.{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()]
        raise PortfolioConfigError("invalid config: " + "; ".join(parts)) from exc


def check_draw(doc: dict[str, Any]) -> None:
    """Reject a config whose campaign does not draw by `signal_scores` (the portfolio needs its stored scores)."""
    campaign = doc.get("campaign")
    draw = campaign.get("draw") if isinstance(campaign, dict) else None
    node = draw.get("node") if isinstance(draw, dict) else None
    if node != DRAW_NODE:
        raise PortfolioConfigError(
            f"a portfolio: block needs campaign.draw: {{node: {DRAW_NODE}}} (the portfolio is built "
            f"from the scores that drove the draw); this config draws by {node!r}"
        )


def load_block(config: Path) -> PortfolioBlock:
    """The block of `config`, required; also checks the draw. `PortfolioConfigError` otherwise."""
    doc = read_document(config)
    block = parse_block(doc)
    if block is None:
        raise PortfolioConfigError(f"{config} has no `portfolio:` block")
    check_draw(doc)
    return block


def read_holdings(path: Path | None) -> list[Holding]:
    """The holdings in `path` (none when None); a missing file, bad YAML or invalid row is a `PortfolioConfigError`.

    Called before a campaign spends anything, and by `alpha-nodes portfolio`.
    """
    if path is None:
        return []
    try:
        return load_holdings(path)
    except OSError as exc:
        raise PortfolioConfigError(f"cannot read holdings {path}: {exc.strerror or exc}") from exc
    except yaml.YAMLError as exc:
        raise PortfolioConfigError(f"holdings {path} is not valid YAML: {exc}".replace("\n", " ")) from exc
    except (ValidationError, TypeError, AttributeError) as exc:
        raise PortfolioConfigError(f"invalid holdings {path}: {exc}".replace("\n", " ")) from exc
