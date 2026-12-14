"""The portfolio order actions: import holdings screenshots, confirm them into the holdings file and an order ticket, read the latest ticket.

See documentation/design/frontend.md, Server (the scoped write-action exception). These two POST routes are the
only ones that write or call out: they call the same functions as `alpha-nodes holdings import` and
`alpha-nodes orders` (`alpha_nodes.portfolio.holdings_import`, `alpha_nodes.portfolio.orders`) and hold no
logic of their own beyond the in-memory draft store. A third route, the read-only GET of `routes.ORDERS` (`build_orders_page`), serves the latest stored ticket
and the CLI route to the Portfolio tab; it only reads JSON files. The holdings file, execution rule and sources come from the
campaign YAML that `alpha-nodes serve --config` names; without it both routes answer 400.
"""

import asyncio
import secrets
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from threading import Lock
from typing import Any

from fastapi import APIRouter, HTTPException, UploadFile
from lensgraph.ai import AICallFailed
from lensgraph.llm import MissingCredentialsError
from lensgraph.store.base import StoreLocked
from pydantic import BaseModel, ConfigDict

from ...portfolio import holdings_import as hi
from ...portfolio.config import PortfolioBlock, PortfolioConfigError, load_block, read_holdings
from ...portfolio.models import Holding, Order, OrderTicket, PortfolioError, Quote
from ...portfolio.store import get_portfolio, latest_ticket, save_ticket
from .. import routes
from ..events.sink import append_notice, notices_log_path
from ..server.access import StoreAccess, UnknownId, check_id
from .models import (
    DraftRowView,
    HoldingsConfirmRequest,
    HoldingsDraftView,
    OrderRowView,
    OrderTicketPage,
    OrderTicketView,
    Shown,
    SkippedOrderView,
    SymbolOption,
)

MAX_IMAGES = 5
"""Most screenshots one import takes."""
MAX_IMAGE_BYTES = 10 * 1024 * 1024
"""Largest accepted screenshot."""
IMAGE_TYPES = frozenset({"image/png", "image/jpeg"})
MAGIC = {b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg"}
"""File signature -> media type: what an upload must start with, whatever its declared type."""
DRAFT_TTL = timedelta(hours=1)
"""How long the server remembers a draft."""
PROFILE = "dev"
"""The LLM profile of the screenshot read (the cheapest; the CLI's default)."""
NEEDS_CONFIG = (
    "the holdings actions need the campaign config: start the server with "
    "`alpha-nodes serve --config <campaign yaml>`"
)
STORE_BUSY = "store busy, try when the run finishes"
ORDERS_TERMS = {"level": "marketable-limit", "offset": "limit-offset", "worst_case_cash": "worst-case-cash"}
"""Ticket column key -> glossary term id, served as `OrderTicketPage.terms`."""


class Draft(BaseModel):
    """A held import: the checked draft, the quotes it was checked against and what the provenance record keeps."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    campaign_id: str
    draft: hi.HoldingsDraft
    quotes: dict[str, Quote]
    image_hashes: list[str]
    meta: dict[str, Any]
    expires_at: datetime


class DraftStore:
    """Drafts in the server's memory for `DRAFT_TTL`; images are never kept, only their hashes."""

    def __init__(self, clock: Callable[[], datetime]) -> None:
        self._clock = clock
        self._drafts: dict[str, Draft] = {}
        self._lock = Lock()

    def add(self, campaign_id: str, draft: hi.HoldingsDraft, quotes: dict[str, Quote], hashes: list[str], meta: dict[str, Any]) -> tuple[str, Draft]:
        """Keep a draft and return its new id with the stored entry."""
        entry = Draft(
            campaign_id=campaign_id, draft=draft, quotes=quotes, image_hashes=hashes, meta=meta,
            expires_at=self._clock() + DRAFT_TTL,
        )  # fmt: skip
        draft_id = secrets.token_urlsafe(12)
        with self._lock:
            now = self._clock()
            self._drafts = {k: v for k, v in self._drafts.items() if v.expires_at > now}
            self._drafts[draft_id] = entry
        return draft_id, entry

    def take(self, campaign_id: str, draft_id: str) -> Draft:
        """The unexpired draft of this campaign (it stays until `drop`); `UnknownId` otherwise."""
        with self._lock:
            entry = self._drafts.get(draft_id)
        if entry is None or entry.campaign_id != campaign_id or entry.expires_at <= self._clock():
            raise UnknownId(f"draft {draft_id}")
        return entry

    def drop(self, draft_id: str) -> None:
        """Forget a draft (after its confirmation)."""
        with self._lock:
            self._drafts.pop(draft_id, None)


# --- views ---------------------------------------------------------------------------------------


def _shown(value: float | None, fmt: str = ",.2f", suffix: str = "", display: str | None = None) -> Shown:
    """`value` as a `Shown`; `display` overrides the formatted text (a value shown in another unit than its raw)."""
    return Shown(raw=value, display=None if value is None else display or format(value, fmt) + suffix)


def _shares(shares: float) -> str:
    return f"{shares:.4f}".rstrip("0").rstrip(".")


def _row_view(r: hi.DraftRow, base_currency: str) -> DraftRowView:
    # value_at_close is in the printed value's currency and unit (pence for a GBp row), or the base currency when none was printed
    value_unit = f" {r.currency or base_currency}"
    return DraftRowView(
        name_shown=r.name_shown, quantity=r.quantity, value=_shown(r.value), currency=r.currency, row_text=r.row_text,
        symbol=r.symbol, status=r.status, matched_by=r.matched_by, note=r.note, close=_shown(r.close), gap=_shown(r.gap, ".1%"),
        value_at_close=_shown(r.value_at_close, ",.2f", value_unit),
    )  # fmt: skip


def suggested_account_value(draft: hi.HoldingsDraft, quotes: Mapping[str, Quote], base_currency: str) -> tuple[float | None, str | None]:
    """(suggested account value, note) of a draft in which every row has a symbol: the one rule of the draft view and the confirm.

    `hi.account_value_of` over the draft's rows summed per symbol; None with a note when some row has no symbol
    yet, or when the screens print neither cash nor an account value (never a silent cash of 0).
    """
    if not draft.rows or any(r.symbol is None for r in draft.rows):
        return None, "match every row to a symbol first"
    shares: dict[str, float] = {}
    for r in draft.rows:
        assert r.symbol is not None
        shares[r.symbol] = shares.get(r.symbol, 0.0) + r.quantity
    held = [Holding(symbol=s, shares=n) for s, n in shares.items()]
    return hi.account_value_of(draft, held, quotes, base_currency)


def build_draft_view(draft_id: str, entry: Draft, base_currency: str, members: Mapping[str, str]) -> HoldingsDraftView:
    """The reviewable view of a held draft; the suggested account value only once every row has a symbol.

    `members` (symbol -> name of the campaign's screen) becomes the picker's options, sorted by symbol.
    """
    draft = entry.draft
    suggested, note = suggested_account_value(draft, entry.quotes, base_currency)
    return HoldingsDraftView(
        draft_id=draft_id, campaign_id=entry.campaign_id, rows=[_row_view(r, base_currency) for r in draft.rows],
        cash=_shown(draft.cash), cash_currency=draft.cash_currency, account_value=_shown(draft.account_value),
        suggested_account_value=_shown(suggested), account_value_note=note, base_currency=base_currency,
        all_ok=draft.all_ok, expires_at=entry.expires_at,
        members=[SymbolOption(symbol=s, name=n) for s, n in sorted(members.items())],
    )  # fmt: skip


def close_display(order: Order) -> str:
    """The order's sizing close in the ticket's display unit, e.g. "455.00 GBp" (the raw close is in major units).

    The multiplier is recovered from the order's own level (`level_display / level`, 100 for pence), so the close and the limit level are always in the same unit.
    """
    scale = round(order.level_display / order.level) if order.level else 1
    return f"{order.close * scale:,.2f} {order.display_unit}"


def build_ticket_view(ticket: OrderTicket, base_currency: str = "GBP") -> OrderTicketView:
    """An `OrderTicket` as the app shows it; also what the latest-ticket GET serves (`build_orders_page`).

    `base_currency` is the portfolio's (the ticket does not record it); the default is `PortfolioSpec`'s.
    """
    # imported here: `serve` loads no evaluation code at start (`portfolio.orders` imports the build)
    from ...portfolio.orders import PLACEMENT_NOTE, split_notes

    shortfall, other = split_notes(ticket.notes)

    orders = [
        OrderRowView(
            step=i, symbol=o.symbol, side=o.side, shares=o.shares, shares_display=_shares(o.shares),
            level_display=_shown(o.level_display, ",.2f", f" {o.display_unit}"), display_unit=o.display_unit,
            expiry=o.expiry.capitalize(), offset_bps=_shown(o.offset_bps, ",.0f", " bps"), close=_shown(o.close, display=close_display(o)),
            flags=list(o.flags),
        )
        for i, o in enumerate(ticket.orders, start=1)
    ]  # fmt: skip
    shown_money = lambda v: _shown(v, ",.2f", f" {base_currency}")
    return OrderTicketView(
        ticket_id=ticket.ticket_id, campaign_id=ticket.campaign_id, portfolio_id=ticket.portfolio_id, as_of=ticket.as_of,
        base_currency=base_currency, account_value=shown_money(ticket.account_value), placement=PLACEMENT_NOTE,
        orders=orders, skipped=[SkippedOrderView(symbol=s.symbol, reason=s.reason) for s in ticket.skipped],
        cash_left=shown_money(ticket.cash_left_base), worst_case_cash=shown_money(ticket.worst_case_cash_base),
        total_cost=shown_money(ticket.trades.total_cost_base), turnover=_shown(ticket.trades.turnover, ".1%"),
        shortfall=shortfall, notes=other,
    )  # fmt: skip


def import_unavailable(config: Path | None) -> str | None:
    """Why the in-app import cannot run, or None when it can: the first of no config, a config error, no
    `holdings:` path, a missing `dev` credential. Reads the config and the environment only; makes no call."""
    if config is None:
        return NEEDS_CONFIG
    try:
        block = load_block(config)
    except PortfolioConfigError as exc:
        return str(exc)
    if block.holdings_path(config) is None:
        return f"{config} has no `holdings:` path in its `portfolio:` block"
    try:
        hi.default_registry().require_credentials([PROFILE])
    except (MissingCredentialsError, KeyError, ValueError) as exc:
        return str(exc.args[0]) if isinstance(exc, KeyError) else str(exc)
    return None


def cli_commands(campaign_id: str, config: Path | None) -> list[str]:
    """The CLI route to the same result: `holdings import`, then `orders` (`<config>` when serve has none)."""
    cfg = str(config) if config is not None else "<config>"
    return [
        f"alpha-nodes holdings import <screenshots> --config {cfg} --campaign {campaign_id}",
        f"alpha-nodes orders {cfg} --campaign {campaign_id} --account-value <total from IG>",
    ]


def build_orders_page(campaign_id: str, store_root: Path, config: Path | None) -> OrderTicketPage:
    """The orders section's page: the latest ticket view (base currency from its own portfolio), the CLI route
    and whether the import can run. Reads files only; `PortfolioError` when the ticket's portfolio is gone."""
    stored = latest_ticket(store_root, campaign_id)
    view = None
    if stored is not None:
        base = get_portfolio(store_root, campaign_id, stored.portfolio_id).spec.base_currency
        view = build_ticket_view(stored, base)
    note = import_unavailable(config)
    return OrderTicketPage(
        campaign_id=campaign_id, ticket=view, commands=cli_commands(campaign_id, config), import_enabled=note is None,
        import_note=note, max_images=MAX_IMAGES, max_image_mb=MAX_IMAGE_BYTES // (1024 * 1024), terms=dict(ORDERS_TERMS),
    )  # fmt: skip


# --- the routes ----------------------------------------------------------------------------------


def _bad(status: int, detail: str) -> HTTPException:
    return HTTPException(status_code=status, detail=detail)


async def _read_images(files: Sequence[UploadFile]) -> list[tuple[bytes, str]]:
    """The uploads as (bytes, media type), refusing a wrong count, type or size (400, 400, 413) before any call."""
    if not 1 <= len(files) <= MAX_IMAGES:
        raise _bad(400, f"send 1 to {MAX_IMAGES} screenshots, got {len(files)}")
    images: list[tuple[bytes, str]] = []
    for f in files:
        if f.content_type not in IMAGE_TYPES:
            raise _bad(400, f"{f.filename}: only PNG or JPEG screenshots are accepted")
        data = await f.read(MAX_IMAGE_BYTES + 1)
        if len(data) > MAX_IMAGE_BYTES:
            raise _bad(413, f"{f.filename}: larger than {MAX_IMAGE_BYTES // (1024 * 1024)} MB")
        media = next((m for sig, m in MAGIC.items() if data.startswith(sig)), None)
        if media is None:
            raise _bad(400, f"{f.filename}: not a PNG or JPEG image")
        images.append((data, media))
    return images


def holdings_router(access: StoreAccess, config: Path | None, clock: Callable[[], datetime]) -> APIRouter:
    """The two write routes, over the campaign YAML `config` (None: both answer 400 naming `serve --config`), and the read-only orders GET."""
    router = APIRouter()
    location = access.location
    root = location.root
    drafts = DraftStore(clock)

    def need_config(campaign_id: str) -> tuple[Path, PortfolioBlock]:
        """The config path and its `portfolio:` block for a known campaign; 400 without a config, `UnknownId` for no campaign."""
        if config is None:
            raise _bad(400, NEEDS_CONFIG)
        check_id(campaign_id)
        if campaign_id not in access.campaign_ids():
            raise UnknownId(campaign_id)
        try:
            return config, load_block(config)
        except PortfolioConfigError as exc:
            raise _bad(400, str(exc)) from exc

    def holdings_file(path: Path, block: PortfolioBlock) -> Path:
        target = block.holdings_path(path)
        if target is None:
            raise _bad(400, f"{path} has no `holdings:` path in its `portfolio:` block")
        return target

    def locked() -> HTTPException:
        return _bad(409, STORE_BUSY)

    @router.get(routes.ORDERS)
    def orders_page(campaign_id: str) -> OrderTicketPage:
        check_id(campaign_id)
        if campaign_id not in access.campaign_ids():
            raise UnknownId(campaign_id)
        try:
            return build_orders_page(campaign_id, root, config)
        except PortfolioError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.post(routes.HOLDINGS_IMPORT)
    async def import_holdings(campaign_id: str, images: list[UploadFile] | None = None) -> HoldingsDraftView:
        from ...portfolio import (
            build,  # in the handler: `serve` must not load evaluation code at start (as in the CLI)
        )

        path, block = need_config(campaign_id)
        loaded = await _read_images(images or [])
        target = holdings_file(path, block)
        registry = hi.default_registry()
        try:
            registry.require_credentials([PROFILE])
        except (MissingCredentialsError, KeyError, ValueError) as exc:
            raise _bad(400, str(exc.args[0]) if isinstance(exc, KeyError) else str(exc)) from exc
        try:
            previous = read_holdings(target if target.exists() else None)
            aliases = hi.read_aliases(target.parent / hi.ALIASES_FILE)
            members = hi.campaign_members(location, campaign_id)
        except StoreLocked as exc:
            raise locked() from exc
        except (PortfolioError, PortfolioConfigError, hi.HoldingsImportError) as exc:
            raise _bad(400, str(exc)) from exc
        try:
            screen, meta = await hi.read_positions(loaded, registry=registry, profile=PROFILE)
        except AICallFailed as exc:
            raise _bad(422, f"the screenshot read failed, nothing written: {exc}") from exc
        draft = hi.match_positions(screen, {s: n for s, (n, _) in members.items()}, previous, aliases)
        countries = {s: c for s, (_, c) in members.items() if c is not None}
        try:
            sources = build.open_sources(path, location, offline=False)
            try:
                quotes = await hi.fetch_quotes(draft, countries, sources, block, offline=False, as_of=clock().date())
            finally:
                sources.close()  # pyright: ignore[reportAttributeAccessIssue]
        except StoreLocked as exc:
            raise locked() from exc
        except (PortfolioError, PortfolioConfigError) as exc:
            raise _bad(400, str(exc)) from exc
        checked = hi.cross_check(draft, quotes, base_currency=block.base_currency)
        draft_id, entry = drafts.add(campaign_id, checked, quotes, hi.image_hashes(loaded), meta)
        return build_draft_view(draft_id, entry, block.base_currency, {s: n for s, (n, _) in members.items()})

    @router.post(routes.HOLDINGS_CONFIRM)
    def confirm_holdings(campaign_id: str, body: HoldingsConfirmRequest) -> OrderTicketView:
        from ...portfolio import (
            build,  # in the handler: `serve` must not load evaluation code at start (as in the CLI)
        )
        from ...portfolio.orders import build_orders

        path, block = need_config(campaign_id)
        entry = drafts.take(campaign_id, body.draft_id)
        target = holdings_file(path, block)
        now = clock()
        try:
            held = hi.confirm(entry.draft, body.edits, body.quantities)
        except hi.HoldingsImportError as exc:
            raise _bad(400, str(exc)) from exc
        suggested, note = suggested_account_value(hi.apply_edits(entry.draft, body.edits, body.quantities), entry.quotes, block.base_currency)
        account_value = body.account_value if body.account_value is not None else suggested
        if account_value is None:  # never size the ticket on a guess or the portfolio's own value
            raise _bad(400, f"send an account value: {note}")
        # The ticket is built first, from the confirmed holdings in memory: if it fails, nothing is written.
        try:
            sources = build.open_sources(path, location, offline=False)
            try:
                ticket = asyncio.run(
                    build_orders(
                        campaign_id, store=location, sources=sources, holdings=held, execution=block.execution,
                        as_of=now.date(), account_value=account_value,
                    )
                )  # fmt: skip
            finally:
                sources.close()  # pyright: ignore[reportAttributeAccessIssue]
        except StoreLocked as exc:
            raise locked() from exc
        except (PortfolioError, PortfolioConfigError) as exc:
            raise _bad(400, str(exc)) from exc
        try:
            hi.save_import(
                draft=entry.draft, edits=body.edits, holdings=held, out=target, aliases_path=target.parent / hi.ALIASES_FILE,
                store_root=root, image_hashes=entry.image_hashes, meta=entry.meta, when=now, quantities=body.quantities,
            )  # fmt: skip
            save_ticket(root, ticket)
        except StoreLocked as exc:  # after the holdings are written: the draft is kept, rerun the confirm
            raise locked() from exc
        append_notice(notices_log_path(root, campaign_id), "ticket_saved", now, ticket_id=ticket.ticket_id)
        drafts.drop(body.draft_id)
        return build_ticket_view(ticket, block.base_currency)

    return router
