"""`PortfolioStore`: accounts, holdings, portfolios, order tickets and notices in the run-index database.

The Postgres replacement for the former JSON portfolio and ticket files, the holdings YAML and alias file, the
import provenance JSON and the notices log (design/finance/portfolio.md, Accounts and storage). SQLAlchemy
Core with hand-written SQL, no ORM, like `lensgraph.store.pg_index`. Same-id saves are upserts, so
rebuilding from the same inputs rewrites the same row (`portfolio_id` and `ticket_id` are content hashes).
"""

import json
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, Self

from lensgraph.db.engine import check_server, make_engine
from lensgraph.db.migrate import INDEX_MIGRATIONS, upgrade_set
from lensgraph.store.location import StoreLocation
from sqlalchemy import Connection, Engine, Row, text

from alpha_nodes.db import FINANCE_MIGRATIONS
from alpha_nodes.portfolio.accounts import (
    Account,
    AccountSettings,
    HoldingsSnapshot,
    ImportProvenance,
    Notice,
)
from alpha_nodes.portfolio.models import Holding, OrderTicket, PortfolioError, PortfolioResult


def _json(value: Any) -> str:
    """`value` (a pydantic model or plain JSON data) as a JSON string for a `CAST(:x AS JSONB)` parameter."""
    data = value.model_dump(mode="json") if hasattr(value, "model_dump") else value
    return json.dumps(data)


def _account(row: Row[Any]) -> Account:
    return Account(
        account_id=row.account_id, name=row.name, broker=row.broker,
        settings=AccountSettings.model_validate(row.settings), created_at=row.created_at, updated_at=row.updated_at,
    )  # fmt: skip


class PortfolioStore:
    """Reads and writes the finance tables through one engine; `close()` disposes it."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @classmethod
    def open(cls, location: StoreLocation) -> Self:
        """Connect to the run-index database, apply the index and finance migrations, and return a store."""
        engine = make_engine(location.index_dsn)
        try:
            check_server(engine)
            upgrade_set(engine, INDEX_MIGRATIONS)  # the finance tables reference `campaigns`
            upgrade_set(engine, FINANCE_MIGRATIONS)
        except BaseException:
            engine.dispose()
            raise
        return cls(engine)

    def close(self) -> None:
        """Dispose the engine, closing its pooled connections."""
        self._engine.dispose()

    # -- accounts ------------------------------------------------------------------------------------

    def create_account(self, name: str, broker: str, settings: AccountSettings) -> Account:
        """Insert a new account with a fresh id; a name already taken raises `sqlalchemy.exc.IntegrityError`."""
        account_id = uuid.uuid4().hex
        with self._engine.begin() as con:
            row = con.execute(
                text(
                    "INSERT INTO accounts (account_id, name, broker, settings, created_at, updated_at)"
                    " VALUES (:id, :name, :broker, CAST(:settings AS JSONB), now(), now()) RETURNING *"
                ),
                {"id": account_id, "name": name, "broker": broker, "settings": _json(settings)},
            ).one()
        return _account(row)

    def update_account(
        self, account_id: str, *, name: str | None = None, broker: str | None = None, settings: AccountSettings | None = None
    ) -> Account:
        """Change the given fields of the account (others stay) and bump `updated_at`; `KeyError` if unknown."""
        with self._engine.begin() as con:
            row = con.execute(
                text(
                    "UPDATE accounts SET name = COALESCE(:name, name), broker = COALESCE(:broker, broker),"
                    " settings = COALESCE(CAST(:settings AS JSONB), settings), updated_at = now()"
                    " WHERE account_id = :id RETURNING *"
                ),
                {"id": account_id, "name": name, "broker": broker, "settings": None if settings is None else _json(settings)},
            ).one_or_none()
        if row is None:
            raise KeyError(account_id)
        return _account(row)

    def get_account(self, name_or_id: str) -> Account:
        """The account with that id, else the one with that name; `KeyError` when neither exists."""
        with self._engine.connect() as con:
            row = con.execute(
                text("SELECT * FROM accounts WHERE account_id = :k OR name = :k ORDER BY account_id = :k DESC LIMIT 1"),
                {"k": name_or_id},
            ).one_or_none()
        if row is None:
            raise KeyError(name_or_id)
        return _account(row)

    def list_accounts(self) -> list[Account]:
        """Every account, by name."""
        with self._engine.connect() as con:
            return [_account(r) for r in con.execute(text("SELECT * FROM accounts ORDER BY name"))]

    def aliases(self, account_id: str) -> dict[str, str]:
        """The account's learned name-shown -> symbol mappings."""
        with self._engine.connect() as con:
            rows = con.execute(
                text("SELECT name_shown, symbol FROM account_aliases WHERE account_id = :a ORDER BY name_shown"),
                {"a": account_id},
            )
            return {r.name_shown: r.symbol for r in rows}

    def set_aliases(self, account_id: str, aliases: Mapping[str, str]) -> None:
        """Add or overwrite the account's name-shown -> symbol mappings (`alpha-nodes account alias`)."""
        with self._engine.begin() as con:
            self._upsert_aliases(con, account_id, aliases)

    @staticmethod
    def _upsert_aliases(con: Connection, account_id: str, aliases: Mapping[str, str]) -> None:
        for name_shown, symbol in aliases.items():
            con.execute(
                text(
                    "INSERT INTO account_aliases (account_id, name_shown, symbol, created_at) VALUES (:a, :n, :s, now())"
                    " ON CONFLICT (account_id, name_shown) DO UPDATE SET symbol = EXCLUDED.symbol"
                ),
                {"a": account_id, "n": name_shown, "s": symbol},
            )

    # -- holdings ------------------------------------------------------------------------------------

    @staticmethod
    def _save_holdings(con: Connection, snapshot: HoldingsSnapshot, new_aliases: Mapping[str, str]) -> None:
        con.execute(
            text(
                "INSERT INTO holdings_snapshots (snapshot_id, account_id, as_of, created_at, account_value, source, provenance)"
                " VALUES (:id, :account, :as_of, :created, :value, :source, CAST(:prov AS JSONB))"
                " ON CONFLICT (snapshot_id) DO UPDATE SET account_id = EXCLUDED.account_id, as_of = EXCLUDED.as_of,"
                " created_at = EXCLUDED.created_at, account_value = EXCLUDED.account_value,"
                " source = EXCLUDED.source, provenance = EXCLUDED.provenance"
            ),
            {
                "id": snapshot.snapshot_id, "account": snapshot.account_id, "as_of": snapshot.as_of,
                "created": snapshot.created_at, "value": snapshot.account_value, "source": snapshot.source,
                "prov": None if snapshot.provenance is None else _json(snapshot.provenance),
            },
        )  # fmt: skip
        con.execute(text("DELETE FROM holdings_rows WHERE snapshot_id = :id"), {"id": snapshot.snapshot_id})
        if snapshot.holdings:
            con.execute(
                text("INSERT INTO holdings_rows (snapshot_id, symbol, shares) VALUES (:id, :symbol, :shares)"),
                [{"id": snapshot.snapshot_id, "symbol": h.symbol, "shares": h.shares} for h in snapshot.holdings],
            )
        PortfolioStore._upsert_aliases(con, snapshot.account_id, new_aliases)

    def save_holdings(self, snapshot: HoldingsSnapshot, new_aliases: Mapping[str, str] = {}) -> None:
        """Store the snapshot (replacing one of the same id) and upsert `new_aliases` for its account, atomically."""
        with self._engine.begin() as con:
            self._save_holdings(con, snapshot, new_aliases)

    def latest_holdings(self, account_id: str) -> HoldingsSnapshot | None:
        """The account's newest snapshot by `as_of`, then `created_at`; None when it has none."""
        with self._engine.connect() as con:
            head = con.execute(
                text("SELECT * FROM holdings_snapshots WHERE account_id = :a ORDER BY as_of DESC, created_at DESC LIMIT 1"),
                {"a": account_id},
            ).one_or_none()
            if head is None:
                return None
            rows = con.execute(
                text("SELECT symbol, shares FROM holdings_rows WHERE snapshot_id = :id ORDER BY symbol"),
                {"id": head.snapshot_id},
            )
            holdings = [Holding(symbol=r.symbol, shares=r.shares) for r in rows]
        provenance = None if head.provenance is None else ImportProvenance.model_validate(head.provenance)
        return HoldingsSnapshot(
            snapshot_id=head.snapshot_id, account_id=head.account_id, as_of=head.as_of, created_at=head.created_at,
            holdings=holdings, account_value=head.account_value, source=head.source, provenance=provenance,
        )  # fmt: skip

    # -- portfolios ----------------------------------------------------------------------------------

    def save_portfolio(self, result: PortfolioResult, account_id: str, campaign_config: Mapping[str, Any]) -> None:
        """Store `result` for its campaign (replacing one of the same id) with the campaign config it was built under."""
        with self._engine.begin() as con:
            con.execute(
                text(
                    "INSERT INTO portfolios (portfolio_id, campaign_id, account_id, created_at, formation_date,"
                    " campaign_config, result) VALUES (:id, :campaign, :account, :created, :formation,"
                    " CAST(:config AS JSONB), CAST(:result AS JSONB))"
                    " ON CONFLICT (portfolio_id) DO UPDATE SET campaign_id = EXCLUDED.campaign_id,"
                    " account_id = EXCLUDED.account_id, created_at = EXCLUDED.created_at,"
                    " formation_date = EXCLUDED.formation_date, campaign_config = EXCLUDED.campaign_config,"
                    " result = EXCLUDED.result"
                ),
                {
                    "id": result.portfolio_id, "campaign": result.campaign_id, "account": account_id,
                    "created": result.created_at, "formation": result.formation_date,
                    "config": _json(dict(campaign_config)), "result": _json(result),
                },
            )  # fmt: skip

    def list_portfolios(self, campaign_id: str) -> list[PortfolioResult]:
        """Every stored portfolio of the campaign, oldest `created_at` first (empty when none)."""
        with self._engine.connect() as con:
            rows = con.execute(
                text("SELECT result FROM portfolios WHERE campaign_id = :c ORDER BY created_at, portfolio_id"),
                {"c": campaign_id},
            )
            return [PortfolioResult.model_validate(r.result) for r in rows]

    def latest_portfolio(self, campaign_id: str) -> PortfolioResult | None:
        """The campaign's newest portfolio by `created_at`, or None when none is stored."""
        results = self.list_portfolios(campaign_id)
        return results[-1] if results else None

    def latest_portfolio_account_id(self, campaign_id: str) -> str | None:
        """The account the campaign's newest portfolio (the one `latest_portfolio` returns) was built for, or None when none is stored."""
        with self._engine.connect() as con:
            row = con.execute(
                text("SELECT account_id FROM portfolios WHERE campaign_id = :c ORDER BY created_at DESC, portfolio_id DESC LIMIT 1"),
                {"c": campaign_id},
            ).one_or_none()
        return None if row is None else row.account_id

    def get_portfolio(self, campaign_id: str, portfolio_id: str) -> PortfolioResult:
        """The stored portfolio of that id; `PortfolioError` when there is none."""
        with self._engine.connect() as con:
            row = con.execute(
                text("SELECT result FROM portfolios WHERE campaign_id = :c AND portfolio_id = :p"),
                {"c": campaign_id, "p": portfolio_id},
            ).one_or_none()
        if row is None:
            raise PortfolioError(f"no stored portfolio {portfolio_id!r} for campaign {campaign_id}")
        return PortfolioResult.model_validate(row.result)

    # -- order tickets -------------------------------------------------------------------------------

    @staticmethod
    def _save_ticket(con: Connection, ticket: OrderTicket, snapshot_id: str, account_id: str) -> None:
        con.execute(
            text(
                "INSERT INTO order_tickets (ticket_id, portfolio_id, snapshot_id, account_id, as_of, created_at,"
                " account_value, ticket) VALUES (:id, :portfolio, :snapshot, :account, :as_of, clock_timestamp(),"
                " :value, CAST(:ticket AS JSONB))"
                " ON CONFLICT (ticket_id) DO UPDATE SET portfolio_id = EXCLUDED.portfolio_id,"
                " snapshot_id = EXCLUDED.snapshot_id, account_id = EXCLUDED.account_id, as_of = EXCLUDED.as_of,"
                " created_at = EXCLUDED.created_at, account_value = EXCLUDED.account_value, ticket = EXCLUDED.ticket"
            ),
            {
                "id": ticket.ticket_id, "portfolio": ticket.portfolio_id, "snapshot": snapshot_id, "account": account_id,
                "as_of": ticket.as_of, "value": ticket.account_value, "ticket": _json(ticket),
            },
        )  # fmt: skip

    def save_ticket(self, ticket: OrderTicket, snapshot_id: str, account_id: str) -> None:
        """Store `ticket` (replacing one of the same id); its portfolio and the snapshot must already exist."""
        with self._engine.begin() as con:
            self._save_ticket(con, ticket, snapshot_id, account_id)

    def latest_ticket(self, campaign_id: str, account_id: str | None = None) -> OrderTicket | None:
        """The campaign's most recently saved ticket (`created_at`), or None when none is stored.

        With `account_id`, only tickets saved for that account count.
        """
        with self._engine.connect() as con:
            row = con.execute(
                text(
                    "SELECT t.ticket FROM order_tickets t JOIN portfolios p USING (portfolio_id)"
                    " WHERE p.campaign_id = :c AND (CAST(:a AS TEXT) IS NULL OR t.account_id = :a)"
                    " ORDER BY t.created_at DESC, t.ticket_id DESC LIMIT 1"
                ),
                {"c": campaign_id, "a": account_id},
            ).one_or_none()
        return None if row is None else OrderTicket.model_validate(row.ticket)

    # -- notices -------------------------------------------------------------------------------------

    @staticmethod
    def _append_notice(con: Connection, campaign_id: str, kind: str, at: datetime, fields: Mapping[str, Any]) -> int:
        return int(
            con.execute(
                text(
                    "INSERT INTO notices (campaign_id, kind, at, fields) VALUES (:c, :kind, :at, CAST(:fields AS JSONB))"
                    " RETURNING seq"
                ),
                {"c": campaign_id, "kind": kind, "at": at, "fields": _json(dict(fields))},
            ).scalar_one()
        )

    def append_notice(self, campaign_id: str, kind: str, at: datetime, **fields: Any) -> int:
        """Append a change notice of `kind` to the campaign and return its `seq` (increasing across campaigns)."""
        with self._engine.begin() as con:
            return self._append_notice(con, campaign_id, kind, at, fields)

    def notices(self, campaign_id: str, after_seq: int = -1) -> list[Notice]:
        """The campaign's notices with `seq` greater than `after_seq`, oldest first."""
        with self._engine.connect() as con:
            rows = con.execute(
                text("SELECT * FROM notices WHERE campaign_id = :c AND seq > :after ORDER BY seq"),
                {"c": campaign_id, "after": after_seq},
            )
            return [Notice(seq=r.seq, campaign_id=r.campaign_id, kind=r.kind, at=r.at, fields=r.fields) for r in rows]

    # -- import confirmation -------------------------------------------------------------------------

    def confirm_import(self, snapshot: HoldingsSnapshot, new_aliases: Mapping[str, str], ticket: OrderTicket) -> None:
        """Save the snapshot, its aliases, the ticket and a `ticket_saved` notice in one transaction.

        Either all four are stored or none is (a ticket whose portfolio is missing rolls the rest back).
        """
        with self._engine.begin() as con:
            self._save_holdings(con, snapshot, new_aliases)
            self._save_ticket(con, ticket, snapshot.snapshot_id, snapshot.account_id)
            self._append_notice(con, ticket.campaign_id, "ticket_saved", datetime.now(UTC), {"ticket_id": ticket.ticket_id})
