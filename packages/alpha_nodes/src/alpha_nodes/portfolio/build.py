"""Build one portfolio for one formation date from a finished campaign (design/finance/portfolio.md, Build and storage).

`build_portfolio` is the step M13's backtest calls per month: stored scores and accepted names ->
expected returns -> covariance -> policy -> trade list -> `PortfolioResult`. It reads nothing dated
after the formation date, which is the stored scores' `effective_date`. `build_and_save` and
`render_summary` are the shared path of `alpha-nodes portfolio` and the auto-build after
`alpha-nodes campaign`.
"""

import math
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import numpy as np
import pandas as pd
from lensgraph.campaign.models import CampaignResult
from lensgraph.hashing import content_hash
from lensgraph.sources import SourceStore
from lensgraph.sources.catalog import SourcesConfig, build_source_store
from lensgraph.sources.models import DateInterval
from lensgraph.store.files import FileBlobStore
from lensgraph.store.location import StoreLocation
from lensgraph.store.pg_index import PostgresRunIndex
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import SQLAlchemyError

from alpha_nodes.evaluation.panel import ensure_each
from alpha_nodes.geography import countries
from alpha_nodes.kernels.portfolio import (
    ledoit_wolf,
    ledoit_wolf_single_index,
    pca_covariance,
    return_dispersion,
    unit_score,
)
from alpha_nodes.money import fx_factor
from alpha_nodes.portfolio.accounts import Account
from alpha_nodes.portfolio.config import DRAW_NODE, PortfolioConfigError, read_document
from alpha_nodes.portfolio.models import (
    DROPPED_NOTE,
    NO_COMPOSITE_WHY,
    NO_RETURNS_GAPS_WHY,
    EvidenceAfterFormation,
    ExpectedReturns,
    Holding,
    PolicyInputs,
    PortfolioError,
    PortfolioResult,
    PortfolioSpec,
    Quote,
    SignalScores,
)
from alpha_nodes.portfolio.optimise import UNKNOWN_REGION
from alpha_nodes.portfolio.pg_store import PortfolioStore
from alpha_nodes.portfolio.policies import Listing, policy_for
from alpha_nodes.portfolio.returns import load_levels, load_returns
from alpha_nodes.portfolio.trades import trade_list
from alpha_nodes.units import to_major

MIN_OBS_FRACTION = 0.8
"""A name needs this share of the covariance window as valid returns, else it is dropped with a note."""

COV_TO_MONTHLY = {"weekly": 52 / 12, "daily": 21.0}
"""Factor taking a covariance of one return period to a month."""

QUOTE_LOOKBACK_DAYS = 14
"""How far back of the formation date the latest close may be (a stale quote is no quote)."""

SURVIVORSHIP_NOTE = (
    "Survivorship: free data holds only names that are still listed, so history is biased towards survivors."
)

REGION_CAP_NOTE = (
    "Region cap: each region ({level}, by listing country) holds at most {cap}; per region: {caps}."
)


def _check_region_caps(spec: PortfolioSpec) -> None:
    """Raise `PortfolioError` for a `region_caps` key that is not "unknown" or a label of `spec.region_level`.

    A typo or a level mismatch (e.g. "Europe" at `un_subregion`) would otherwise drop the cap silently.
    """
    labels = {getattr(c, spec.region_level) for c in countries().values()} - {None}
    for key in spec.region_caps or {}:
        if key != UNKNOWN_REGION and key not in labels:
            raise PortfolioError(
                f"region_caps key {key!r} is not a {spec.region_level} label (nor 'unknown'); "
                f"known labels: {', '.join(sorted(labels))}"
            )


def region_of(country: str, level: str = "un_region") -> str | None:
    """UN M49 region (or sub-region, per `level`) of a listing country; None when unknown to the geography."""
    known = countries().get(country)
    return getattr(known, level) if known is not None else None


def _active(scores: SignalScores, signal_id: str, market: str) -> bool:
    """Whether a signal applies to `market` (a signal with no `markets` applies everywhere)."""
    spec = next(s for s in scores.signals if s.signal_id == signal_id)
    return not spec.markets or market in spec.markets


def expected_returns(
    scores: SignalScores, symbols: Sequence[str], dispersion: float | Sequence[float]
) -> ExpectedReturns:
    """Monthly expected returns `mu = dispersion * composite` of `symbols`, with each signal's share.

    `dispersion` is one scale for all names (`PortfolioSpec.mu_scale="dispersion"`) or a sequence with one scale per
    symbol (`"own_vol"`: each name's trailing monthly volatility); `ExpectedReturns.scale` records which.
    `contributions[signal_id][i]` is `scale_i * b * z` for the name's market coefficient `b` and
    unit score `z` (a missing rank scores 0), so they sum to `mu[i]`. Flags per name: `prior_used`
    (a signal with prior evidence carries weight), `no_rank:<signal_id>` (weighted signal, no
    percentile) and `ic_unmeasured:<signal_id>` (applicable signal with no weight in its market).
    Every symbol must be scored and have a composite (`ValueError` otherwise).
    """
    rows: list[int] = []
    for symbol in symbols:
        i = scores.index_of(symbol)
        if i is None or scores.composite[i] is None:
            raise ValueError(f"{symbol} has no composite score")
        rows.append(i)
    if isinstance(dispersion, (int, float)):
        scale: float | list[float] = float(dispersion)
        per_name = [scale] * len(rows)
    else:
        scale = per_name = [float(d) for d in dispersion]
        if len(per_name) != len(rows):
            raise ValueError(f"need one scale per symbol: {len(per_name)} scales for {len(rows)} symbols")
    prior = {(e.signal_id, e.market) for e in scores.evidence if e.status == "prior"}
    contributions: dict[str, list[float]] = {s.signal_id: [] for s in scores.signals}
    flags: list[list[str]] = []
    coverage: list[int] = []
    for k, i in enumerate(rows):
        market = scores.markets[i]
        weights = scores.weights_used.get(market, {})
        flag: list[str] = []
        covered = 0
        for spec in scores.signals:
            pct = scores.percentiles[spec.signal_id][i]
            b = weights.get(spec.signal_id, 0.0)
            z = unit_score(np.array([np.nan if pct is None else pct]), spec.sign)[0]
            contributions[spec.signal_id].append(float(per_name[k] * b * z))
            if b > 0:
                covered += pct is not None
                if pct is None:
                    flag.append(f"no_rank:{spec.signal_id}")
                if (spec.signal_id, market) in prior:
                    flag.append("prior_used")
            elif _active(scores, spec.signal_id, market):
                flag.append(f"ic_unmeasured:{spec.signal_id}")
        flags.append(list(dict.fromkeys(flag)))
        coverage.append(covered)
    composite = [float(scores.composite[i]) for i in rows]  # pyright: ignore[reportArgumentType]
    return ExpectedReturns(
        formation_date=scores.effective_date,
        symbols=list(symbols),
        mu=[d * c for d, c in zip(per_name, composite, strict=True)],
        composite=composite,
        contributions=contributions,
        scale=scale,
        coverage=coverage,
        flags=dict(zip(symbols, flags, strict=True)),
    )


def _load_campaign(store: StoreLocation, campaign_id: str) -> tuple[SignalScores, list[str]]:
    """The draw run's stored `SignalScores` and the campaign's accepted candidate ids.

    `PortfolioError` for an unknown or unfinished campaign, one without a draw run, or a lost blob.
    """
    blobs = FileBlobStore(store.blobs_dir)
    try:
        index = PostgresRunIndex.open(store.index_dsn)
    except SQLAlchemyError as exc:
        raise PortfolioError(f"cannot open the run index: {exc}") from exc
    try:
        try:
            record = index.campaign_record(campaign_id)
        except KeyError:
            raise PortfolioError(f"unknown campaign {campaign_id!r} in {store.root}") from None
        if record.status != "ok" or record.result_hash is None:
            raise PortfolioError(f"campaign {campaign_id} has not finished (status {record.status})")
        draw_runs = [link.run_id for link in index.campaign_runs(campaign_id) if link.stage == "draw"]
        if not draw_runs:
            raise PortfolioError(
                f"campaign {campaign_id} has no draw run: add `draw: {{node: {DRAW_NODE}}}` to its config"
            )
        scored = [
            r
            for r in index.node_results(draw_runs[0])
            if r.key.name == DRAW_NODE and r.key.candidate is None
        ]
        if not scored or scored[-1].output_hash is None:
            raise PortfolioError(f"the draw run of campaign {campaign_id} stored no {DRAW_NODE} output")
        try:
            scores = blobs.get(scored[-1].output_hash)
            result = blobs.get(record.result_hash)
        except KeyError as exc:
            raise PortfolioError(f"a stored blob of campaign {campaign_id} is missing: {exc}") from exc
    finally:
        index.close()
    if not isinstance(scores, SignalScores):
        raise PortfolioError(f"the {DRAW_NODE} output of campaign {campaign_id} is not SignalScores")
    if not isinstance(result, CampaignResult):
        raise PortfolioError(f"the stored result of campaign {campaign_id} is not a CampaignResult")
    return scores, [c.id for c in result.accepted]


def campaign_config(store: StoreLocation, campaign_id: str) -> dict[str, Any]:
    """The config the campaign was started with, from the run index; `PortfolioError` for an unknown campaign."""
    try:
        index = PostgresRunIndex.open(store.index_dsn)
    except SQLAlchemyError as exc:
        raise PortfolioError(f"cannot open the run index: {exc}") from exc
    try:
        return dict(index.campaign_record(campaign_id).config)
    except KeyError:
        raise PortfolioError(f"unknown campaign {campaign_id!r} in {store.root}") from None
    finally:
        index.close()


def guard_evidence(scores: SignalScores) -> None:
    """Walk-forward guard: evidence ending on or after the formation date raises `EvidenceAfterFormation`."""
    late = [e for e in scores.evidence if e.window_end >= scores.effective_date]
    if late:
        names = ", ".join(f"{e.signal_id}/{e.market} ({e.window_end})" for e in late)
        raise EvidenceAfterFormation(
            f"evidence window ends on or after the formation date {scores.effective_date}: {names}"
        )


async def _dispersion(
    sources: SourceStore, scores: SignalScores, spec: PortfolioSpec, offline: bool
) -> float:
    """`D`: return dispersion over the whole screen's daily base-currency levels at the formation date."""
    sessions = spec.dispersion_windows * spec.dispersion_window_sessions + 1
    levels, _ = await load_levels(
        sources, scores.symbols, end=scores.effective_date, sessions=sessions,
        base_currency=spec.base_currency, offline=offline,
    )  # fmt: skip
    d = return_dispersion(levels.to_numpy(float), spec.dispersion_window_sessions, spec.dispersion_windows)
    if not math.isfinite(d):
        raise PortfolioError("the return dispersion is undefined: no usable window of screen prices")
    return d


def monthly_covariance(returns: np.ndarray, spec: PortfolioSpec) -> tuple[np.ndarray, np.ndarray]:
    """Monthly covariance by `spec.cov_estimator`, and each name's trailing monthly volatility.

    `returns` is the complete `(T, N)` window at `spec.cov_frequency`. The single-index target's market series is the
    equal-weighted mean return of the names in the window; PCA keeps `min(spec.pca_factors, N)` factors. The volatility
    (`mu_scale="own_vol"`) is the plain sample standard deviation of each name's returns, scaled to a month like the
    covariance. Shared by the build and the backtest loop (design/finance/portfolio.md, Covariance).
    """
    if spec.cov_estimator == "single_index":
        cov, _ = ledoit_wolf_single_index(returns, returns.mean(axis=1))
    elif spec.cov_estimator == "pca":
        cov = pca_covariance(returns, min(spec.pca_factors, returns.shape[1]))
    else:
        cov, _ = ledoit_wolf(returns)
    to_month = COV_TO_MONTHLY[spec.cov_frequency]
    return cov * to_month, np.std(returns, axis=0, ddof=1) * math.sqrt(to_month)


async def _covariance(
    sources: SourceStore, symbols: list[str], formation: date, spec: PortfolioSpec, offline: bool
) -> tuple[list[str], np.ndarray, np.ndarray, list[str]]:
    """Kept symbols, their monthly covariance (`spec.cov_estimator`), their monthly volatilities and a note per dropped symbol."""
    matrix = await load_returns(
        sources, symbols, end=formation, periods=spec.cov_window, frequency=spec.cov_frequency,
        base_currency=spec.base_currency, min_obs=math.ceil(MIN_OBS_FRACTION * spec.cov_window),
        offline=offline,
    )  # fmt: skip
    complete = matrix.complete()
    kept = [s for s in symbols if s in complete.columns]
    notes = [DROPPED_NOTE.format(symbol=s, why=matrix.excluded[s]) for s in symbols if s in matrix.excluded]
    notes += [DROPPED_NOTE.format(symbol=s, why=NO_RETURNS_GAPS_WHY) for s in symbols if s not in kept and s not in matrix.excluded]
    if not kept:
        raise PortfolioError("no accepted name has enough price history for the covariance")
    cov, vol = monthly_covariance(complete[kept].to_numpy(float), spec)
    return kept, cov, vol, notes


async def _quotes(
    sources: SourceStore,
    symbols: Sequence[str],
    listing_country: Mapping[str, str],
    spec: PortfolioSpec,
    offline: bool,
    as_of: date,
    *,
    bar_sessions: int = 0,
) -> tuple[dict[str, Quote], list[str], dict[str, pd.DataFrame]]:
    """Latest close on or before `as_of` per symbol, in major units, with its base-currency factor.

    The build calls it with the formation date, `alpha-nodes orders` with the trading day (design/finance/portfolio.md,
    Orders). `listing_country` maps symbol -> listing country; a symbol missing from it gets no quote. A close
    older than `QUOTE_LOOKBACK_DAYS` before `as_of` is no quote. With `bar_sessions` > 0 the same price query also
    yields, per quoted symbol, its last `bar_sessions` bars up to `as_of` (columns high, low, close in major units,
    `suspect` bars NaN) for the order-offset range; the query window then widens to cover them.
    Returns (quotes, notes, bars).
    """
    lookback = max(QUOTE_LOOKBACK_DAYS, 2 * bar_sessions)
    interval = DateInterval(start=as_of - timedelta(days=lookback), end=as_of)
    oldest = as_of - timedelta(days=QUOTE_LOOKBACK_DAYS)
    unique = list(dict.fromkeys(symbols))
    failures: dict[str, str] = {}
    if not offline:
        await ensure_each(sources, "prices", unique, interval, failures)
    last: dict[str, tuple[date, float, str]] = {}
    bars: dict[str, pd.DataFrame] = {}
    notes: list[str] = []
    for symbol in unique:
        frame = sources.query("prices", symbol, interval).frame
        frame = frame[pd.to_datetime(frame["date"]) <= pd.Timestamp(as_of)] if not frame.empty else frame
        if not frame.empty:
            frame = cast(pd.DataFrame, frame).sort_values(by="date")
            row = frame.iloc[-1]
            bar_date = cast(date, pd.Timestamp(cast(Any, row["date"])).date())
        if frame.empty or bar_date < oldest:
            notes.append(f"no quote for {symbol}: {failures.get(symbol, 'no bars near the quote date')}")
            continue
        major, divisor = to_major(str(row["currency"]))
        last[symbol] = (bar_date, float(row["close"]) / divisor, major)
        if bar_sessions:
            tail = cast(pd.DataFrame, frame.tail(bar_sessions).reset_index(drop=True))
            ohlc = cast(pd.DataFrame, tail[["high", "low", "close"]].astype(float) / divisor)
            bars[symbol] = cast(pd.DataFrame, ohlc.where(cast(pd.Series, tail["quality"]).ne("suspect"), axis=0))
    fx_interval = DateInterval(start=as_of - timedelta(days=21), end=as_of)
    currencies = sorted({c for *_, c in last.values()} - {"USD"} | ({spec.base_currency} - {"USD"} if last else set()))
    if not offline and currencies:
        await ensure_each(sources, "fx", currencies, fx_interval, {})
    fx = pd.concat(
        [sources.query("fx", c, fx_interval).frame.assign(entity=c) for c in currencies],
        ignore_index=True,
    ) if currencies else pd.DataFrame(columns=["entity", "date", "usd_per_unit"])  # fmt: skip
    quotes: dict[str, Quote] = {}
    for symbol, (bar_date, price, currency) in last.items():
        factor = fx_factor(fx, currency, spec.base_currency, as_of)
        country = listing_country.get(symbol)
        if factor is None or country is None:
            reason = "no fx rate" if factor is None else "not in the screen"
            notes.append(f"no quote for {symbol}: {reason}")
            bars.pop(symbol, None)
            continue
        quotes[symbol] = Quote(
            symbol=symbol, price=price, currency=currency, fx_to_base=factor,
            listing_country=country, as_of=bar_date,
        )  # fmt: skip
    return quotes, notes, bars


def _portfolio_id(
    campaign_id: str, spec: PortfolioSpec, scores: SignalScores, holdings: Sequence[Holding]
) -> str:
    """Content hash of campaign id, spec, evidence, holdings and formation date (not of the run time)."""
    payload: Any = [
        campaign_id,
        spec.model_dump(mode="json"),
        [e.model_dump(mode="json") for e in scores.evidence],
        sorted([h.symbol, h.shares] for h in holdings),
        scores.effective_date.isoformat(),
    ]
    return content_hash(payload)[:16]


def _prior_notes(scores: SignalScores, expected: ExpectedReturns) -> list[str]:
    """One note per prior evidence row actually used by a held-for-optimisation name."""
    used = {
        (scores.markets[i], sid)
        for s in expected.symbols
        if "prior_used" in expected.flags[s] and (i := scores.index_of(s)) is not None
        for sid, b in scores.weights_used.get(scores.markets[i], {}).items()
        if b > 0
    }
    return [
        f"prior used: {e.signal_id} in {e.market}, ic {e.ic_mean:g} ({e.source})"
        for e in scores.evidence
        if e.status == "prior" and (e.market, e.signal_id) in used
    ]


class SavedPortfolio(BaseModel):
    """A built and stored portfolio: the result and the sector of each of its names."""

    model_config = ConfigDict(frozen=True)

    result: PortfolioResult
    sectors: dict[str, str | None]


async def build_portfolio(
    campaign_id: str,
    spec: PortfolioSpec,
    *,
    store: StoreLocation,
    sources: SourceStore,
    holdings: Sequence[Holding] = (),
    offline: bool = False,
) -> PortfolioResult:
    """Build the portfolio of a finished campaign for its formation date, without saving it.

    The scores are the campaign's stored `signal_scores` output (its draw run), so the weights match
    what drove the draw; the formation date is their `effective_date`. Accepted names without a
    composite, or dropped by the returns loader, leave the optimisation with a note each. Raises
    `EvidenceAfterFormation` for evidence ending on or after the formation date and `PortfolioError`
    for a campaign that cannot feed a portfolio; optimiser and cost errors propagate. Prices are
    read only up to the formation date.
    """
    return (await _build(campaign_id, spec, store, sources, holdings, offline))[0]


async def _build(
    campaign_id: str,
    spec: PortfolioSpec,
    store: StoreLocation,
    sources: SourceStore,
    holdings: Sequence[Holding],
    offline: bool,
) -> tuple[PortfolioResult, dict[str, str | None]]:
    """`build_portfolio`, also returning the sector of each name (the result does not store them)."""
    _check_region_caps(spec)
    scores, accepted = _load_campaign(store, campaign_id)
    guard_evidence(scores)
    formation = scores.effective_date
    notes = [SURVIVORSHIP_NOTE]
    scored = [s for s in accepted if scores.score(s) is not None]
    notes += [DROPPED_NOTE.format(symbol=s, why=NO_COMPOSITE_WHY) for s in accepted if s not in scored]
    if not scored:
        raise PortfolioError(f"campaign {campaign_id} accepted no name with a composite score")
    dispersion = await _dispersion(sources, scores, spec, offline) if spec.mu_scale == "dispersion" else math.nan
    symbols, cov, vol, cov_notes = await _covariance(sources, scored, formation, spec, offline)
    notes += cov_notes
    expected = expected_returns(scores, symbols, vol.tolist() if spec.mu_scale == "own_vol" else dispersion)
    notes += _prior_notes(scores, expected)

    quotes, quote_notes, _ = await _quotes(
        sources, [*symbols, *(h.symbol for h in holdings)], dict(zip(scores.symbols, scores.markets, strict=True)),
        spec, offline, formation,
    )
    notes += quote_notes
    held_weight = {
        h.symbol: h.shares * q.price * q.fx_to_base / spec.account_value
        for h in holdings
        if (q := quotes.get(h.symbol)) is not None
    }
    listings = {
        s: Listing(country=scores.markets[i], currency=quotes[s].currency if s in quotes else spec.base_currency)
        for s in symbols
        if (i := scores.index_of(s)) is not None
    }
    present = {region_of(scores.markets[scores.symbols.index(s)], spec.region_level) or UNKNOWN_REGION for s in symbols}
    notes += [
        f"Region cap for {r!r} ({spec.region_level}) has no names in this portfolio."
        for r in sorted(set(spec.region_caps or {}) - present)
    ]
    if spec.region_cap is not None or spec.region_caps:
        default = "uncapped" if spec.region_cap is None else f"{spec.region_cap:.1%}"
        per = ", ".join(f"{r} {c:.1%}" for r, c in sorted((spec.region_caps or {}).items())) or "none"
        notes.append(REGION_CAP_NOTE.format(level=spec.region_level, cap=default, caps=per))
    target = policy_for(spec, listings).target_weights(
        PolicyInputs(
            formation_date=formation, expected=expected, cov_monthly=cov,
            sectors=[scores.sectors[scores.symbols.index(s)] for s in symbols],
            regions=[region_of(scores.markets[scores.symbols.index(s)], spec.region_level) for s in symbols],
            current=held_weight, spec=spec,
        )
    )  # fmt: skip
    trades = trade_list(target, holdings, quotes, spec)
    sectors = {s: scores.sectors[scores.symbols.index(s)] for s in symbols}
    result = PortfolioResult(
        portfolio_id=_portfolio_id(campaign_id, spec, scores, holdings),
        campaign_id=campaign_id,
        created_at=datetime.now(UTC),
        formation_date=formation,
        spec=spec,
        scores_effective_date=scores.effective_date,
        expected=expected,
        target=target,
        trades=trades,
        evidence=scores.evidence,
        notes=notes,
    )
    return result, sectors


def open_sources_from(raw: Mapping[str, Any] | None, store: StoreLocation, *, offline: bool) -> SourceStore:
    """The source store a `sources:` section (a campaign file's, or the one stored with the campaign) describes.

    The one place the finance code opens sources, so tests substitute a seeded store. The caller closes it.
    """
    if raw is None:
        raise PortfolioConfigError("the campaign config has no `sources:` section")
    return build_source_store(SourcesConfig.model_validate(raw), store, offline=offline or None)


def open_sources(config: Path, store: StoreLocation, *, offline: bool) -> SourceStore:
    """The source store the campaign file's `sources:` section describes, over `store`; see `open_sources_from`."""
    try:
        return open_sources_from(read_document(config).get("sources"), store, offline=offline)
    except PortfolioConfigError as exc:
        raise PortfolioConfigError(f"{config} has no `sources:` section") from exc


async def build_and_save(
    config: Path,
    campaign_id: str,
    spec: PortfolioSpec,
    account: Account,
    portfolio_store: PortfolioStore,
    *,
    store: StoreLocation,
    offline: bool,
) -> SavedPortfolio:
    """Build and store a portfolio from a campaign file: the one path of `alpha-nodes portfolio` and the auto-build.

    The account's latest holdings snapshot (none: a fresh account) is the starting position, and its
    `account_value`, when it has one, sizes the build (else the spec's own value stands). The portfolio id hashes
    the spec, so it changes with that value. The result is saved with the account id and the campaign's stored
    config (design/finance/portfolio.md, Sizing, Build and storage).
    """
    snapshot = portfolio_store.latest_holdings(account.account_id)
    if snapshot is not None and snapshot.account_value is not None:
        spec = spec.model_copy(update={"account_value": snapshot.account_value})
    sources = open_sources(config, store, offline=offline)
    try:
        result, sectors = await _build(
            campaign_id, spec, store, sources, snapshot.holdings if snapshot else [], offline
        )
    finally:
        sources.close()  # pyright: ignore[reportAttributeAccessIssue]
    portfolio_store.save_portfolio(result, account.account_id, campaign_config(store, campaign_id))
    return SavedPortfolio(result=result, sectors=sectors)


def render_summary(saved: SavedPortfolio) -> str:
    """Text summary: formation, names with weight and sector, volatility, priors, trades, cost, notes."""
    result, sectors = saved.result, saved.sectors
    lines = [
        f"portfolio {result.portfolio_id} (campaign {result.campaign_id}, formation {result.formation_date})",
        f"policy: {result.target.policy}, account {result.spec.account_value:,.0f} {result.spec.base_currency}",
        "names:",
    ]
    for symbol, weight in sorted(result.target.weights.items(), key=lambda kv: -kv[1]):
        lines.append(f"  {symbol:<12} {weight:6.1%}  {sectors.get(symbol) or 'unknown'}")
    lines.append(f"  cash         {result.target.cash:6.1%}")
    vol = result.target.ex_ante_vol
    lines.append(f"ex-ante volatility: {'n/a' if vol is None else f'{vol:.1%}'} (annualised)")
    lines.append(f"priors used: {sum(n.startswith('prior used') for n in result.notes)}")
    lines.append("trades:")
    for t in result.trades.trades:
        lines.append(
            f"  {t.side.upper():<4} {f"{t.shares:.4f}".rstrip("0").rstrip("."):>6} {t.symbol:<12} @ {t.price:,.2f} {t.currency}"
            f"  = {t.value_base:,.0f} {result.spec.base_currency} (cost {t.cost_base:,.2f})"
        )
    lines += [f"  skipped {s.symbol}: {s.reason}" for s in result.trades.skipped]
    lines.append(f"total cost: {result.trades.total_cost_base:,.2f} {result.spec.base_currency}; turnover {result.trades.turnover:.1%}")
    lines += ["notes:", *(f"  {n}" for n in result.notes)]
    return "\n".join(lines)

