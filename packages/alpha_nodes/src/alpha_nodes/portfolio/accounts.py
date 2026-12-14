"""Account-side models: a broker account, its settings and its holdings snapshots.

Broker-side fields that used to sit in the campaign YAML's `portfolio:` block (cost model, minimum trade,
execution defaults) belong to the account; a stored portfolio keeps the account id plus a copy of the
settings it was built with. Persisted by `PortfolioStore` (see design/finance/portfolio.md, Accounts and
storage).
"""

from datetime import date
from typing import Any, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from alpha_nodes.portfolio.holdings_import import HoldingsDraft
from alpha_nodes.portfolio.models import CostModel, ExecutionSpec, Holding


class _Frozen(BaseModel):
    """Base of the account models: immutable, unknown fields rejected."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class AccountSettings(_Frozen):
    """What the account fixes about trading: currency, costs, the smallest trade and order placement."""

    base_currency: str = "GBP"
    cost: CostModel
    min_trade_value: float = 500.0
    execution: ExecutionSpec = ExecutionSpec()


class Account(_Frozen):
    """A broker account: a stable `account_id`, a unique display `name`, the `broker` and its settings."""

    account_id: str
    name: str
    broker: str
    settings: AccountSettings
    created_at: AwareDatetime
    updated_at: AwareDatetime


class ImportProvenance(_Frozen):
    """How a screenshot import became a snapshot: replaces the old provenance JSON file.

    Holds the draft the model produced, the user's `edits` (name shown -> symbol, None when dropped),
    the quantity corrections, the confirmed rows, the image SHA-256s (never the images) and the call's `meta`.
    """

    draft: HoldingsDraft
    edits: dict[str, str | None]
    quantities: dict[str, float]
    confirmed: list[Holding]
    image_sha256: list[str]
    meta: dict[str, Any] = Field(default_factory=dict)


class HoldingsSnapshot(_Frozen):
    """The holdings of an account as of a date, with the account value the user gave (None when not given).

    `provenance` is set for `source="import"`.
    """

    snapshot_id: str
    account_id: str
    as_of: date
    created_at: AwareDatetime
    holdings: list[Holding]
    account_value: float | None = None
    source: Literal["import", "manual", "migrated"]
    provenance: ImportProvenance | None = None

    @model_validator(mode="after")
    def _unique_symbols(self) -> Self:
        """One row per symbol (the table's key); duplicates are rejected, not merged."""
        seen: set[str] = set()
        for h in self.holdings:
            if h.symbol in seen:
                raise ValueError(f"duplicate holding for symbol {h.symbol!r}; combine the rows before saving")
            seen.add(h.symbol)
        return self


class Notice(_Frozen):
    """One change notice of a campaign (a ticket saved, ...); `seq` orders them across the database."""

    seq: int
    campaign_id: str
    kind: str
    at: AwareDatetime
    fields: dict[str, Any] = Field(default_factory=dict)
