"""Holdings import: positions read from broker screenshots, matched to symbols and confirmed by the user.

Fits before the portfolio pipeline (design/finance/portfolio.md, Holdings import). One guard-railed
model call (`read_positions`) transcribes what the screens print; everything after it is deterministic:
`match_positions` maps names to symbols (the account's aliases, then exact normalised name), `cross_check` compares each
row's printed value with quantity x latest close, `confirm` applies the user's edits, and `save_import` stores
the snapshot (with its provenance) and the learned aliases on the account. The model's numbers size trades but never scores,
and nothing is written until the user confirms (the AI-numbers rule, design/overview.md).
"""

import hashlib
import mimetypes
import re
import uuid
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from lensgraph.ai import call_structured
from lensgraph.campaign.models import PopulationSnapshot
from lensgraph.hashing import content_hash
from lensgraph.llm import ProfileRegistry
from lensgraph.sources import SourceStore
from lensgraph.store.files import FileBlobStore
from lensgraph.store.location import StoreLocation
from lensgraph.store.pg_index import PostgresRunIndex
from pydantic import BaseModel, ConfigDict, field_validator
from pydantic_ai import ModelRetry
from sqlalchemy.exc import SQLAlchemyError

from alpha_nodes.portfolio.models import Holding, OrderTicket, PortfolioError, PortfolioSpec, Quote
from alpha_nodes.units import to_major

if TYPE_CHECKING:  # accounts imports `HoldingsDraft` from here
    from alpha_nodes.portfolio.accounts import Account, HoldingsSnapshot
    from alpha_nodes.portfolio.pg_store import PortfolioStore

PROMPT_PATH = Path(__file__).parent / "prompts" / "holdings_screenshot.md"
"""The system prompt of the screenshot read (neutral: no investor or source names)."""
DEFAULT_VALUE_TOLERANCE = 0.05
"""Allowed gap between a row's printed value and quantity x latest close: live values against a stale close."""
LEGAL_SUFFIXES = frozenset({"plc", "inc", "corp", "corporation", "ltd", "ag", "se", "nv", "sa", "co", "group"})
"""Trailing words dropped when normalising a name (also a trailing `class A` / `class B`)."""
CURRENCY_TAG = re.compile(r"\s*\(\s*[a-z]{3}\s*\)\s*$")
"""A trailing three-letter currency code in brackets, as the broker prints on some names (casefolded input)."""
IMAGE_TYPES = frozenset({"image/png", "image/jpeg", "image/webp", "image/gif"})

RowStatus = Literal["ok", "unmatched", "value_mismatch", "no_quote"]
MatchedBy = Literal["alias", "name", "previous", "manual"]


class HoldingsImportError(ValueError):
    """An import that cannot go on: an unreadable image, or rows the user left unresolved."""


class ScreenPosition(BaseModel):
    """One position row transcribed from a screenshot; `row_text` is the row as printed (the call's citation)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name_shown: str
    quantity: float
    value: float | None = None
    currency: str | None = None
    row_text: str

    @field_validator("name_shown")
    @classmethod
    def _named(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("name_shown is empty")
        return v


class ScreenshotPositions(BaseModel):
    """The model's answer: the positions on the screens plus any printed cash and account value."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    positions: list[ScreenPosition]
    cash: float | None = None
    account_value: float | None = None
    cash_currency: str | None = None


class DraftRow(BaseModel):
    """A transcribed row with its matched symbol and check status.

    `close` is the latest close per share in the quote's currency and `gap` the relative gap between
    the printed value and quantity x close; both are set by `cross_check`. `value_at_close` is the
    quantity x close it compared the printed value with, in the printed value's currency and unit (pence
    for a `GBp` row); None when nothing was compared.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    name_shown: str
    quantity: float
    value: float | None = None
    currency: str | None = None
    row_text: str
    symbol: str | None = None
    status: RowStatus = "unmatched"
    matched_by: MatchedBy | None = None
    note: str | None = None
    close: float | None = None
    gap: float | None = None
    value_at_close: float | None = None


class HoldingsDraft(BaseModel):
    """What the user reviews before anything is saved: the rows plus the printed cash and account value."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rows: list[DraftRow]
    cash: float | None = None
    account_value: float | None = None
    cash_currency: str | None = None

    @property
    def all_ok(self) -> bool:
        """Whether every row is matched and passed the value check."""
        return all(r.status == "ok" for r in self.rows)


# --- the model call -------------------------------------------------------------------------------


_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _numbers_in(text: str) -> list[float]:
    """The numbers printed in `text`, thousands separators removed."""
    return [float(m) for m in _NUMBER.findall(text.replace(",", ""))]


def check_screen(out: ScreenshotPositions) -> ScreenshotPositions:
    """The output validator: rejects (naming the field) a bad quantity, a duplicate name or an uncited quantity."""
    seen: set[str] = set()
    for i, p in enumerate(out.positions):
        where = f"positions[{i}] ({p.name_shown!r})"
        if p.quantity <= 0:
            raise ModelRetry(f"{where}: quantity must be greater than 0, got {p.quantity:g}")
        if p.name_shown in seen:
            raise ModelRetry(f"{where}: duplicate name_shown; list each position once")
        seen.add(p.name_shown)
        if not p.row_text.strip():
            raise ModelRetry(f"{where}: row_text is empty; copy the row as printed")
        if p.quantity not in _numbers_in(p.row_text):
            raise ModelRetry(
                f"{where}: row_text does not contain the quantity {p.quantity:g} as written; "
                "copy the row exactly and take quantity from it"
            )
    return out


def default_registry() -> ProfileRegistry:
    """The profile registry of a live import (the CLI's seam: tests replace it with scripted models)."""
    return ProfileRegistry()


async def read_positions(
    images: Sequence[tuple[bytes, str]], *, registry: ProfileRegistry, profile: str = "dev"
) -> tuple[ScreenshotPositions, dict[str, Any]]:
    """One guard-railed model call reading every screenshot into `ScreenshotPositions`, plus its provenance.

    Retries are bounded by the profile; exhausted retries or a usage limit raise `AICallFailed` naming
    the last rejection (no fallback). See design/core/ai-nodes.md, Image input.
    """
    system = PROMPT_PATH.read_text()
    out, meta = await call_structured(
        registry=registry, profile_name=profile, output_type=ScreenshotPositions, system_prompt=system,
        user_message=f"Transcribe the positions shown in the {len(images)} attached screenshot(s).",
        validate=check_screen, images=images,
    )  # fmt: skip
    return out, {**meta, "profile": profile, "prompt_hash": content_hash(system)}


def load_images(paths: Sequence[Path]) -> list[tuple[bytes, str]]:
    """Read screenshot files as (bytes, media type); `HoldingsImportError` for an unreadable or non-image file."""
    images: list[tuple[bytes, str]] = []
    for path in paths:
        media = mimetypes.guess_type(path.name)[0]
        if media not in IMAGE_TYPES:
            raise HoldingsImportError(f"{path}: not a PNG, JPEG, WebP or GIF image")
        try:
            images.append((path.read_bytes(), media))
        except OSError as exc:
            raise HoldingsImportError(f"cannot read {path}: {exc.strerror or exc}") from exc
    return images


def image_hashes(images: Sequence[tuple[bytes, str]]) -> list[str]:
    """SHA-256 of each image (what the provenance keeps instead of the image)."""
    return [hashlib.sha256(data).hexdigest() for data, _ in images]


# --- matching ------------------------------------------------------------------------------------


def normalise_name(name: str) -> str:
    """Casefolded name without punctuation, a trailing `(USD)`-style currency tag and trailing legal suffixes.

    `Barclays PLC.` -> `barclays`; `Nucor (USD)` -> `nucor` (the broker tags names quoted in another currency).
    """
    text = re.sub(r"[^\w\s]", " ", re.sub(r"[.'’]", "", CURRENCY_TAG.sub("", name.casefold())))
    tokens = text.split()
    while len(tokens) > 1:
        if len(tokens) > 2 and tokens[-2] == "class" and tokens[-1] in {"a", "b"}:
            tokens = tokens[:-2]
        elif tokens[-1] in LEGAL_SUFFIXES:
            tokens = tokens[:-1]
        else:
            break
    return " ".join(tokens)


def _candidates(key: str, by_name: Mapping[str, list[str]], previous: Mapping[str, str]) -> tuple[list[str], MatchedBy]:
    """Symbols whose normalised name (or previous-holding symbol) equals `key`, and which source found them."""
    named = by_name.get(key, [])
    held = [s for k, s in previous.items() if k == key and s not in named]
    return [*named, *held], ("name" if named else "previous")


def match_positions(
    screen: ScreenshotPositions,
    names: Mapping[str, str],
    previous: Sequence[Holding],
    aliases: Mapping[str, str],
) -> HoldingsDraft:
    """Map each `name_shown` to a symbol; a name with zero or several candidates is `unmatched`, never guessed.

    In order: the account's aliases (`aliases`: name_shown -> symbol), then an exact match after `normalise_name`
    against `names` (symbol -> name of the campaign's screen members) and the symbols of the `previous` holdings.
    """
    by_name: dict[str, list[str]] = {}
    for symbol, name in names.items():
        by_name.setdefault(normalise_name(name), []).append(symbol)
    held = {normalise_name(h.symbol): h.symbol for h in previous}
    alias_keys = {normalise_name(k): v for k, v in aliases.items()}
    rows: list[DraftRow] = []
    for p in screen.positions:
        base = p.model_dump()
        key = normalise_name(p.name_shown)
        alias = aliases.get(p.name_shown) or alias_keys.get(key)
        if alias:
            rows.append(DraftRow(**base, symbol=alias, status="ok", matched_by="alias"))
            continue
        found, how = _candidates(key, by_name, held)
        if len(found) == 1:
            rows.append(DraftRow(**base, symbol=found[0], status="ok", matched_by=how))
        else:
            note = f"ambiguous: {', '.join(sorted(found))}" if found else "no symbol matches this name"
            rows.append(DraftRow(**base, status="unmatched", note=note))
    return HoldingsDraft(rows=rows, cash=screen.cash, account_value=screen.account_value, cash_currency=screen.cash_currency)


def cross_check(
    draft: HoldingsDraft, quotes: Mapping[str, Quote], tolerance: float = DEFAULT_VALUE_TOLERANCE,
    *, base_currency: str | None = None,
) -> HoldingsDraft:
    """Flag matched rows with no quote (`no_quote`) or a printed value off quantity x latest close (`value_mismatch`).

    The value is compared in its own currency: the quote's, or the base currency (via the quote's `fx_to_base`,
    as the build converts); a value with no currency is read in `base_currency` when given. A currency that is
    neither cannot be compared and is flagged `no_quote` with a note. A row with no printed value is `ok`
    once it has a quote. Rows that are not matched are left as they are.
    """
    rows: list[DraftRow] = []
    for r in draft.rows:
        if r.symbol is None or r.status == "unmatched":
            rows.append(r)
            continue
        q = quotes.get(r.symbol)
        if q is None:
            rows.append(r.model_copy(update={"status": "no_quote", "note": "no recent close"}))
            continue
        update: dict[str, Any] = {"close": q.price, "status": "ok", "note": None, "gap": None, "value_at_close": None}
        if r.value is not None:
            expected = _expected_value(r, q, base_currency)
            if expected is None:
                update.update(status="no_quote", note=f"cannot compare a value in {r.currency}")
            else:
                gap = abs(r.value - expected[0]) / expected[0] if expected[0] else float("inf")
                update["gap"] = gap
                update["value_at_close"] = expected[0]
                if gap > tolerance:
                    update.update(status="value_mismatch", note=f"printed {r.value:,.2f}, close implies {expected[0]:,.2f} {expected[1]}")
        rows.append(r.model_copy(update=update))
    return draft.model_copy(update={"rows": rows})


def _expected_value(row: DraftRow, q: Quote, base: str | None) -> tuple[float, str] | None:
    """(quantity x close in the row's value currency and unit, its code), or None when that currency is not comparable.

    A row that printed pence (`GBp`) is compared in pence.
    """
    cur, divisor = (None, 1)
    if row.currency:
        try:
            cur, divisor = to_major(row.currency)
        except ValueError:
            return None
    if cur is None:
        cur = base or q.currency
    shares_value = row.quantity * q.price
    if cur == q.currency:
        return shares_value * divisor, cur
    if base is not None and cur == base:
        return shares_value * q.fx_to_base * divisor, cur
    return None


# --- confirmation and saving -----------------------------------------------------------------------


def apply_edits(
    draft: HoldingsDraft, edits: Mapping[str, str | None], quantities: Mapping[str, float] = {}
) -> HoldingsDraft:
    """Apply the user's choices keyed by `name_shown`: a symbol maps the row, None skips (drops) it.

    `quantities` (`name_shown` -> corrected quantity) replaces a kept row's quantity and notes the old one;
    a quantity for a skipped row has no effect here (`confirm` rejects it).
    """
    rows: list[DraftRow] = []
    for r in draft.rows:
        if r.name_shown in edits and edits[r.name_shown] is None:
            continue
        update: dict[str, Any] = {}
        if (symbol := edits.get(r.name_shown)) is not None:
            update.update(symbol=symbol, status="ok", matched_by="manual", note=None)
        if r.name_shown in quantities:
            update.update(quantity=quantities[r.name_shown], note=f"quantity corrected from {r.quantity:g}")
        rows.append(r.model_copy(update=update) if update else r)
    return draft.model_copy(update={"rows": rows})


def confirm(
    draft: HoldingsDraft, edits: Mapping[str, str | None], quantities: Mapping[str, float] = {}
) -> list[Holding]:
    """The holdings of the draft after `edits` and `quantities`; rows of one symbol are summed.

    `HoldingsImportError` naming every row still without a symbol, a quantity keyed by a name the draft
    does not have, and a quantity on a skipped row. Rows flagged `value_mismatch` or `no_quote` are kept:
    the user has seen the flag and confirmed.
    """
    names = {r.name_shown for r in draft.rows}
    unknown = [n for n in quantities if n not in names]
    if unknown:
        raise HoldingsImportError("quantity for a row the draft does not have: " + ", ".join(repr(n) for n in unknown))
    skipped = [n for n in quantities if n in edits and edits[n] is None]
    if skipped:
        raise HoldingsImportError("quantity for a skipped row: " + ", ".join(repr(n) for n in skipped))
    resolved = apply_edits(draft, edits, quantities)
    open_rows = [r.name_shown for r in resolved.rows if r.symbol is None]
    if open_rows:
        raise HoldingsImportError("no symbol for: " + ", ".join(repr(n) for n in open_rows))
    shares: dict[str, float] = {}
    for r in resolved.rows:
        assert r.symbol is not None
        shares[r.symbol] = shares.get(r.symbol, 0.0) + r.quantity
    return [Holding(symbol=s, shares=n) for s, n in shares.items()]


def read_aliases(store: "PortfolioStore", account: "Account") -> dict[str, str]:
    """The account's learned name-shown -> symbol mappings (what the alias file used to hold)."""
    return store.aliases(account.account_id)


NO_ACCOUNT_VALUE_NOTE = "IG screens don't show cash: enter the account value"
"""Why no account value is suggested when the screens print neither (IG's positions screen prints none)."""


def account_value_of(
    draft: HoldingsDraft, holdings: Sequence[Holding], quotes: Mapping[str, Quote], base_currency: str
) -> tuple[float | None, str | None]:
    """(account value in `base_currency`, note): the printed value, else cash + holdings at the closes.

    The value is None, with a note saying why, when the screen's cash currency is set and is not the
    base currency (the printed account value shares it), when the screens print neither cash nor an account
    value (the holdings alone would silently count cash as 0) or when a held symbol has no close.
    """
    if draft.cash_currency and draft.cash_currency != base_currency:
        return None, f"cash and account value are in {draft.cash_currency}, not the base currency {base_currency}"
    if draft.account_value is not None:
        return draft.account_value, None
    if draft.cash is None:
        return None, NO_ACCOUNT_VALUE_NOTE
    missing = sorted(h.symbol for h in holdings if h.symbol not in quotes)
    if missing:
        return None, "no close for " + ", ".join(missing)
    total = draft.cash + sum(h.shares * quotes[h.symbol].price * quotes[h.symbol].fx_to_base for h in holdings)
    return total, None


def import_snapshot(
    account: "Account", *, draft: HoldingsDraft, edits: Mapping[str, str | None], holdings: Sequence[Holding],
    as_of: date, image_hashes: Sequence[str], meta: Mapping[str, Any], when: datetime,
    account_value: float | None = None, quantities: Mapping[str, float] = {},
) -> "HoldingsSnapshot":
    """The account's new snapshot (source `import`) for confirmed holdings, not yet stored.

    It carries the provenance: the draft, the edits, the quantity corrections, the confirmed rows, the image
    SHA-256s (never the images) and the model call's `meta`.
    """
    from alpha_nodes.portfolio.accounts import HoldingsSnapshot, ImportProvenance

    return HoldingsSnapshot(
        snapshot_id=uuid.uuid4().hex, account_id=account.account_id, as_of=as_of, created_at=when,
        holdings=list(holdings), account_value=account_value, source="import",
        provenance=ImportProvenance(
            draft=draft, edits=dict(edits), quantities=dict(quantities), confirmed=list(holdings),
            image_sha256=list(image_hashes), meta=dict(meta),
        ),
    )  # fmt: skip


def learned_aliases(edits: Mapping[str, str | None]) -> dict[str, str]:
    """The name-shown -> symbol mappings the user typed (skipped rows excluded): what the account learns."""
    return {name: symbol for name, symbol in edits.items() if symbol is not None}


def save_import(
    store: "PortfolioStore", account: "Account", *, draft: HoldingsDraft, edits: Mapping[str, str | None],
    holdings: Sequence[Holding], as_of: date, image_hashes: Sequence[str], meta: Mapping[str, Any], when: datetime,
    account_value: float | None = None, quantities: Mapping[str, float] = {}, ticket: OrderTicket | None = None,
) -> "HoldingsSnapshot":
    """Store the confirmed holdings as the account's new snapshot (`import_snapshot`) and return it.

    The mappings the user typed become the account's aliases. With a `ticket` the snapshot, aliases, ticket and
    `ticket_saved` notice are saved in one transaction (`PortfolioStore.confirm_import`), else only snapshot and
    aliases (`save_holdings`). Call only after the user said yes (design/finance/portfolio.md, Holdings import).
    """
    snapshot = import_snapshot(
        account, draft=draft, edits=edits, holdings=holdings, as_of=as_of, image_hashes=image_hashes, meta=meta,
        when=when, account_value=account_value, quantities=quantities,
    )  # fmt: skip
    if ticket is None:
        store.save_holdings(snapshot, learned_aliases(edits))
    else:
        store.confirm_import(snapshot, learned_aliases(edits), ticket)
    return snapshot


# --- campaign and quote inputs ---------------------------------------------------------------------


def campaign_members(store: StoreLocation, campaign_id: str) -> dict[str, tuple[str, str | None]]:
    """symbol -> (name, listing country) of the campaign's snapshot members, from their attrs.

    `PortfolioError` for a missing index or an unknown campaign or snapshot.
    """
    try:
        index = PostgresRunIndex.open(store.index_dsn)
    except SQLAlchemyError as exc:
        raise PortfolioError(f"cannot open the run index: {exc}") from exc
    try:
        try:
            record = index.campaign_record(campaign_id)
        except KeyError:
            raise PortfolioError(f"unknown campaign {campaign_id!r} in {store.root}") from None
    finally:
        index.close()
    try:
        snapshot = FileBlobStore(store.blobs_dir).get(record.snapshot_hash)
    except KeyError as exc:
        raise PortfolioError(f"the snapshot of campaign {campaign_id} is missing: {exc}") from exc
    if not isinstance(snapshot, PopulationSnapshot):
        raise PortfolioError(f"the snapshot of campaign {campaign_id} is not a PopulationSnapshot")
    out: dict[str, tuple[str, str | None]] = {}
    for m in snapshot.members:
        country = m.attrs.get("listing_country")
        out[m.id] = (str(m.attrs.get("name") or ""), None if country is None else str(country))
    return out


async def fetch_quotes(
    draft: HoldingsDraft, countries: Mapping[str, str], sources: SourceStore, spec: PortfolioSpec,
    *, offline: bool, as_of: date,
) -> dict[str, Quote]:
    """Latest closes of the draft's matched symbols (the build's quote helper, `as_of` = today in the CLI).

    `countries` maps symbol -> listing country; a symbol missing from it gets no quote.
    """
    from alpha_nodes.portfolio.build import _quotes  # pyright: ignore[reportPrivateUsage]

    symbols = [r.symbol for r in draft.rows if r.symbol is not None]
    quotes, _, _ = await _quotes(sources, symbols, countries, spec, offline, as_of)
    return quotes


# --- display ---------------------------------------------------------------------------------------


def render_draft(draft: HoldingsDraft) -> str:
    """The draft as a text table (name, quantity, printed value, symbol, status and note), then cash and account value."""
    head = ["name shown", "quantity", "value", "symbol", "status"]
    body = [
        [
            r.name_shown, f"{r.quantity:g}", "" if r.value is None else f"{r.value:,.2f} {r.currency or ''}".strip(),
            r.symbol or "?", r.status + (f" ({r.note})" if r.note else ""),
        ]
        for r in draft.rows
    ]  # fmt: skip
    widths = [max(len(row[i]) for row in [head, *body]) for i in range(len(head))]
    lines = ["  ".join(c.ljust(w) for c, w in zip(row, widths, strict=True)).rstrip() for row in [head, *body]]
    if draft.cash is not None:
        lines.append(f"cash: {draft.cash:,.2f} {draft.cash_currency or ''}".rstrip())
    if draft.account_value is not None:
        lines.append(f"account value shown: {draft.account_value:,.2f}")
    return "\n".join(lines)
