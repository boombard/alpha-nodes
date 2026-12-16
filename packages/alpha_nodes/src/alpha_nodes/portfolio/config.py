"""The `portfolio:` block of a campaign YAML and the checks the finance CLI makes on it.

`lensgraph`'s campaign config forbids unknown keys and knows nothing of portfolios, so the finance
CLI reads this block itself and hands lensgraph the file without it (design/finance/portfolio.md,
Build and storage, Config). The block names an account and holds the optimiser fields; the account holds
the broker-side settings (design/finance/portfolio.md, Accounts), joined by `compose_spec`.
"""

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from alpha_nodes.portfolio.accounts import Account
from alpha_nodes.portfolio.models import Holding, PortfolioSpec
from alpha_nodes.portfolio.pg_store import PortfolioStore
from alpha_nodes.portfolio.trades import load_holdings

DRAW_NODE = "signal_scores"
"""The shared node a portfolio's campaign must draw by: its stored output is the portfolio's score input."""


class PortfolioConfigError(ValueError):
    """The campaign file's `portfolio:` block is invalid or its campaign cannot feed it."""


BROKER_FIELDS = ("base_currency", "cost", "min_trade_value", "execution", "holdings")
"""Keys the old `portfolio:` block held that now belong to the account (design/finance/portfolio.md, Accounts)."""

UPGRADE_HINT = "run `alpha-nodes account create --from-config <this file> NAME --broker B`, then write `account: NAME`"


class PortfolioBlock(BaseModel):
    """A `portfolio:` block: the account's name plus the optimiser fields of `PortfolioSpec`.

    Broker-side settings (currency, costs, minimum trade, order placement) live on the account, not here
    (design/finance/portfolio.md, Config). Field names and defaults mirror `PortfolioSpec`; a test pins that.
    `compose_spec` joins the block with an `Account` into the full spec.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    account: str
    """Name or id of the account (`alpha-nodes account create`) whose broker-side settings the portfolio uses."""
    policy: Literal["mean_variance", "top_n_equal"] = "mean_variance"
    max_weight: float = 0.10
    max_names: int = 20
    sector_cap: float | None = 0.25
    region_cap: float | None = Field(default=None, gt=0)
    region_level: Literal["un_region", "un_subregion"] = "un_region"
    region_caps: dict[str, float] | None = None
    risk_aversion: float = 1.0
    cov_frequency: Literal["weekly", "daily"] = "weekly"
    cov_window: int = 104
    cov_estimator: Literal["ledoit_wolf", "single_index", "pca"] = "ledoit_wolf"
    pca_factors: int = Field(default=5, ge=1)
    mu_scale: Literal["dispersion", "own_vol"] = "dispersion"
    dispersion_windows: int = 12
    dispersion_window_sessions: int = 21

    @model_validator(mode="before")
    @classmethod
    def _reject_broker_fields(cls, data: Any) -> Any:
        if isinstance(data, dict):
            stale = [k for k in BROKER_FIELDS if k in data]
            if stale:
                raise ValueError(f"{', '.join(stale)} now belong to the account: {UPGRADE_HINT}")
        return data


def compose_spec(block: PortfolioBlock, account: Account) -> PortfolioSpec:
    """The full `PortfolioSpec`: the block's optimiser fields plus the account's settings.

    `account_value` stays at the spec default here: `build_and_save` replaces it with the latest holdings
    snapshot's value when there is one, and `portfolio_id`, a hash of the whole spec, changes with it and
    with the account's copied settings.
    """
    s = account.settings
    return PortfolioSpec(
        **block.model_dump(exclude={"account"}),
        base_currency=s.base_currency, min_trade_value=s.min_trade_value, cost=s.cost,
    )  # fmt: skip


def account_of(store: PortfolioStore, name_or_id: str) -> Account:
    """The account of that name or id; `PortfolioConfigError` naming `account create` when there is none."""
    try:
        return store.get_account(name_or_id)
    except KeyError as exc:
        raise PortfolioConfigError(
            f"no account {name_or_id!r}: create it with `alpha-nodes account create {name_or_id} --broker B --from-config <config>`"
        ) from exc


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
        parts = [f"{'.'.join(('portfolio', *map(str, e['loc'])))}: {e['msg']}" for e in exc.errors()]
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


def read_holdings(path: Path) -> list[Holding]:
    """The holdings in the YAML `path` (`alpha-nodes holdings load`); a missing file, bad YAML or invalid row is a `PortfolioConfigError`."""
    try:
        return load_holdings(path)
    except OSError as exc:
        raise PortfolioConfigError(f"cannot read holdings {path}: {exc.strerror or exc}") from exc
    except yaml.YAMLError as exc:
        raise PortfolioConfigError(f"holdings {path} is not valid YAML: {exc}".replace("\n", " ")) from exc
    except (ValidationError, TypeError, AttributeError) as exc:
        raise PortfolioConfigError(f"invalid holdings {path}: {exc}".replace("\n", " ")) from exc
