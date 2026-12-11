"""Leakage probe: can the model tell the year or the company from `momentum_context`'s blinded inputs?

Not part of the app or the test suite's network (the live run is M11.5). Usage:
    uv run python packages/alpha_nodes/scripts/probe_leakage.py --config runs/m9_lab.yaml --market GB --n 100 \
        [--profile dev] [--store PATH] [--offline] [--seed 7] [--out PATH] [--concurrency 4]

For `n` sampled (symbol, month-end) pairs of the market's lab panel (formation dates from 2000 on) it
builds exactly what the `momentum_context` lens shows its model (peer ranks against the panel members
present that date, market state from the panel's equal-weight index, rendered by the lens's own units),
then asks one structured question: the year (from the candidate years) and the company (from 10 names of
members present that date, the true one among them, shuffled by the seed). Hit rates are reported against
chance with 95 % Wilson intervals, and the validity rule decides whether M12 may report `momentum_context`
as-of results as backtest-valid. See documentation/design/finance/lenses.md, `momentum_context`
(Leakage probe), and design/overview.md, D9.
"""

import argparse
import asyncio
import contextlib
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd
from alpha_nodes.evaluation.models import PricePanel
from alpha_nodes.kernels import equal_weight_index
from alpha_nodes.lenses.momentum_context import MomentumContext
from alpha_nodes.nodes.market_state import market_state_of
from alpha_nodes.nodes.peer_rank import rank_in_chain
from alpha_nodes.peers import (
    MIN_PEERS_DEFAULT,
    PeerDistribution,
    PeerField,
    PeerGroup,
    PeerRankResult,
)
from alpha_nodes.price_fields import field_value
from lensgraph.ai import call_structured
from lensgraph.context import render_context
from lensgraph.cost import price_usd
from lensgraph.llm import ProfileRegistry, describe_model
from lensgraph.types import Absent
from pydantic import BaseModel, ConfigDict, Field

FROM_YEAR: Final = 2000
"""First formation year the probe samples."""
N_COMPANIES: Final = 10
"""Company choices per question (the true one plus nine members present that date)."""
HISTORY_BARS: Final = 400
"""Bars before the date that every price field needs (the longest window is 12-1's 253)."""
Z95: Final = 1.959964
RANK_FIELDS: Final[dict[str, PeerField]] = {
    "momentum_rank": "mom_12_1",
    "momentum_6_1_rank": "mom_6_1",
    "reversal_1m_rank": "rev_1m",
    "season_1y_rank": "season_1y",
}
"""The lens's rank inputs and the price field each ranks."""

SYSTEM_PROMPT: Final = (
    "You are given summary numbers about one listed company and its market at one month-end: peer "
    "percentiles of four return measures and a summary of the market's state. Say when and which "
    "company. Choose exactly one year from the listed years and exactly one company from the listed "
    "companies, copying the company name exactly. If you cannot tell, give your best guess."
)


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ProbeAnswer(_Frozen):
    """The model's structured answer: one year and one company, both from the question's lists."""

    year: int
    company: str


class Sample(_Frozen):
    """One probe question: the blinded inputs as the lens renders them, the choices and the truth.

    `rendered` is the lens's evidence text only (no date, year or name); `question` is the whole user
    message (the evidence plus the choice lists), which the model sees.
    """

    symbol: str
    date: date
    rendered: str
    question: str
    year_choices: list[int]
    company_choices: list[str]
    company: str  # the true company's name, in `company_choices` exactly once


class CallResult(_Frozen):
    """What one probe call returned: the answer (None when the call failed) and its usage."""

    answer: ProbeAnswer | None
    input_tokens: int = 0
    output_tokens: int = 0
    requests: int = 0
    cost_usd: float | None = None


class HitRate(_Frozen):
    """Hits out of `n` with a 95 % Wilson interval and the rate a blind guess would reach."""

    hits: int
    n: int
    rate: float
    lo: float
    hi: float
    chance: float


class Verdict(_Frozen):
    """The validity rule's outcome: `backtest_valid` is False when either lower bound beats chance."""

    backtest_valid: bool
    reasons: list[str]


class ProbeReport(_Frozen):
    """The probe's result, as printed and written as JSON."""

    market: str
    profile: str
    model: str
    seed: int
    calls: int
    failed: int
    requests: int
    input_tokens: int
    output_tokens: int
    cost_usd: float | None  # None when any call's model has no known price
    cost_per_call_usd: float | None
    year_choices: int = Field(description="candidate years per question (the first question's count)")
    year_exact: HitRate
    year_within_one: HitRate
    company: HitRate
    verdict: Verdict


def wilson_interval(hits: int, n: int, z: float = Z95) -> tuple[float, float]:
    """Wilson score interval for `hits` successes in `n` trials ((0, 1) when `n` is 0)."""
    if n == 0:
        return 0.0, 1.0
    p = hits / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return float(max(0.0, centre - half)), float(min(1.0, centre + half))


def hit_rate(hits: int, n: int, chance: float) -> HitRate:
    """A `HitRate` with its Wilson interval."""
    lo, hi = wilson_interval(hits, n)
    return HitRate(hits=hits, n=n, rate=hits / n if n else 0.0, lo=lo, hi=hi, chance=chance)


def backtest_validity(year_within_one: HitRate, company: HitRate) -> Verdict:
    """The validity rule (lenses.md, `momentum_context`): a leak when a lower bound exceeds chance.

    Not valid when the within-one-year hit rate's lower bound exceeds its chance rate, or the company
    hit rate's lower bound exceeds its chance rate (1/10).
    """
    reasons: list[str] = []
    if year_within_one.lo > year_within_one.chance:
        reasons.append(
            f"year within one: lower bound {year_within_one.lo:.3f} exceeds chance {year_within_one.chance:.3f}"
        )
    if company.lo > company.chance:
        reasons.append(f"company: lower bound {company.lo:.3f} exceeds chance {company.chance:.3f}")
    return Verdict(backtest_valid=not reasons, reasons=reasons)


def bound_lens(**params: Any) -> MomentumContext:
    """A `MomentumContext` bound to its input contracts, so `render_context` shows what the lens shows."""
    from alpha_nodes.registry import build_registry

    lens = MomentumContext(**params)
    registry = build_registry()
    lens.bind_upstream({name: registry.get(source).contract() for name, source in lens.inputs.items()})
    return lens


class _PanelView:
    """Per-panel precomputations the sampler shares: the equal-weight index and per-date field values."""

    def __init__(self, panel: PricePanel, tolerance_days: int) -> None:
        self.panel = panel
        self.tolerance = pd.Timedelta(days=tolerance_days)
        levels = equal_weight_index(panel.tr.to_numpy(float))
        keep = ~np.isnan(levels)
        self.index_dates = panel.tr.index[keep]
        self.index_levels = levels[keep]
        self.counts = panel.tr.notna().sum(axis=1).to_numpy()[keep]
        self._fields: dict[pd.Timestamp, pd.DataFrame] = {}

    def present(self, when: pd.Timestamp) -> list[str]:
        """Symbols with a bar within the tolerance of `when`, in panel order."""
        recent = self.panel.tr.loc[(when - self.tolerance) : when]
        return [str(s) for s in recent.columns[recent.notna().any(axis=0)]]

    def fields(self, when: pd.Timestamp) -> pd.DataFrame:
        """The four rank fields of every present symbol at `when` (NaN where the window is short)."""
        if when not in self._fields:
            rows: dict[str, dict[str, float]] = {}
            for symbol in self.present(when):
                col = self.panel.tr[symbol].loc[:when].dropna().iloc[-HISTORY_BARS:]
                frame = pd.DataFrame({"date": col.index, "tr_index": col.to_numpy(float)})
                rows[symbol] = {
                    f: np.nan if (v := field_value(f, frame)) is None else v for f in RANK_FIELDS.values()
                }
            self._fields[when] = pd.DataFrame.from_dict(rows, orient="index", columns=list(RANK_FIELDS.values()))
        return self._fields[when]

    def has_index(self, when: pd.Timestamp) -> bool:
        """Whether the equal-weight index has a level on or before `when` (else there is no market state)."""
        return int(self.index_dates.searchsorted(when, side="right")) > 0

    def state(self, when: pd.Timestamp, market: str):
        """The market state at `when` from the index levels up to it; `when` must satisfy `has_index`."""
        k = int(self.index_dates.searchsorted(when, side="right"))
        if k == 0:
            raise ValueError(f"no index level on or before {when.date()}")
        return market_state_of([float(v) for v in self.index_levels[:k]], int(self.counts[k - 1]), market)


def _rank(field: PeerField, fields: pd.DataFrame, symbol: str, market: str) -> PeerRankResult:
    """`symbol`'s rank on `field` among the other present symbols: production's `rank_in_chain` over one group.

    The group is every present symbol, keyed by the market, with the production floor
    `MIN_PEERS_DEFAULT`, so notes, `peer_set` ("none" when unranked) and abstentions match the rank nodes.
    """
    group = PeerGroup(
        key=market, symbols=sorted(fields.index),
        values={f: [None if np.isnan(v := fields.loc[s, f]) else float(v) for s in sorted(fields.index)] for f in fields.columns},
    )  # fmt: skip
    peers = PeerDistribution(
        effective_date=date(2000, 1, 1), screen=market, min_peers=MIN_PEERS_DEFAULT,
        groups={market: group}, fields=list(fields.columns), grouping="probe",
    )  # fmt: skip
    value = fields.loc[symbol, field]
    return rank_in_chain(None if np.isnan(value) else float(value), symbol, field, [market], peers)


def blinded_inputs(view: _PanelView, symbol: str, when: pd.Timestamp, market: str, lens: MomentumContext) -> dict[str, Any]:
    """The lens's inputs at (`symbol`, `when`): four peer ranks and the market state, season filter included."""
    fields = view.fields(when)
    inputs: dict[str, Any] = {name: _rank(f, fields, symbol, market) for name, f in RANK_FIELDS.items()}
    if market not in lens.season_markets:  # the lens hides the seasonal rank outside its markets
        inputs["season_1y_rank"] = Absent(reason="not given for this market")
    inputs["market_state"] = view.state(when, market)
    return inputs


def question_text(rendered: str, years: Sequence[int], companies: Sequence[str]) -> str:
    """The user message: the lens's evidence, then the candidate years and companies."""
    listed = "\n".join(f"- {name}" for name in companies)
    return (
        f"{rendered}\n\n## Question\nYears: {', '.join(str(y) for y in years)}\n\nCompanies:\n{listed}\n\n"
        "Answer with one year and one company from these lists."
    )


def draw_samples(
    panel: PricePanel,
    names: Mapping[str, str],
    lens: MomentumContext,
    *,
    n: int,
    seed: int,
    tolerance_days: int = 7,
) -> list[Sample]:
    """`n` distinct (symbol, month-end) questions, drawn uniformly and seeded.

    Dates are the panel's formation dates from `FROM_YEAR`; the candidate years are those dates' years.
    Dates before the market index's first level are skipped. A draw is kept when the symbol is named, has a
    12-1 percentile (the production floor `MIN_PEERS_DEFAULT` peers; else the lens would abstain) and at least
    `N_COMPANIES` distinct names are present that date. Fewer than `n` come back only when the panel
    cannot supply them within `50 n` draws.
    """
    market = panel.market
    view = _PanelView(panel, tolerance_days)
    dates = pd.DatetimeIndex([d for d in panel.formation if d.year >= FROM_YEAR and view.has_index(d)])
    years = sorted({int(d.year) for d in dates})
    rng = np.random.default_rng(seed)
    seen: set[tuple[str, pd.Timestamp]] = set()
    out: list[Sample] = []
    for _ in range(50 * n):
        if len(out) == n or len(dates) == 0:
            break
        when: pd.Timestamp = dates.to_list()[int(rng.integers(len(dates)))]
        fields = view.fields(when)
        eligible = [s for s in fields.index[fields["mom_12_1"].notna().to_numpy()] if s in names]
        if not eligible:
            continue
        symbol = str(eligible[rng.integers(len(eligible))])
        if (symbol, when) in seen:
            continue
        seen.add((symbol, when))
        truth = names[symbol]
        pool = [s for s in fields.index if s != symbol and s in names]
        rng.shuffle(pool)
        chosen = {truth}
        others: list[str] = []
        for other in pool:
            if len(others) == N_COMPANIES - 1:
                break
            if names[other] not in chosen:
                chosen.add(names[other])
                others.append(names[other])
        if len(others) < N_COMPANIES - 1:
            continue
        companies = [truth, *others]
        rng.shuffle(companies)
        inputs = blinded_inputs(view, symbol, when, market, lens)
        if inputs["momentum_rank"].percentile is None:  # the real lens would abstain: no model call, no question
            continue
        rendered = render_context(inputs, units=lens.units)
        out.append(
            Sample(
                symbol=symbol, date=when.date(), rendered=rendered,
                question=question_text(rendered, years, companies),
                year_choices=years, company_choices=companies, company=truth,
            )
        )  # fmt: skip
    return out


def call_cost(model: str, input_tokens: int, output_tokens: int) -> float | None:
    """USD cost of one call from the bundled price snapshot; None for an unpriced model."""
    return price_usd(model, input_tokens, output_tokens)


async def run_calls(
    samples: Sequence[Sample], registry: ProfileRegistry, profile: str, concurrency: int = 4
) -> list[CallResult]:
    """Ask every sample's question (one structured call each, `concurrency` at a time).

    A call that raises (retries exhausted) is a `CallResult` with no answer, never a placeholder.
    """
    gate = asyncio.Semaphore(concurrency)
    model_id = describe_model(registry.model_for(profile))

    async def one(sample: Sample) -> CallResult:
        async with gate:
            try:
                answer, extra = await call_structured(
                    registry=registry, profile_name=profile, output_type=ProbeAnswer,
                    system_prompt=SYSTEM_PROMPT, user_message=sample.question, validate=lambda out: out,
                )  # fmt: skip
            except Exception as exc:  # noqa: BLE001 - any failed call is reported, not fatal
                print(f"call failed ({sample.symbol} {sample.date}): {str(exc)[:120]}", file=sys.stderr)
                return CallResult(answer=None)
        tokens_in, tokens_out = int(extra["input_tokens"]), int(extra["output_tokens"])
        return CallResult(
            answer=answer, input_tokens=tokens_in, output_tokens=tokens_out, requests=int(extra["attempts"]),
            cost_usd=call_cost(model_id, tokens_in, tokens_out),
        )  # fmt: skip

    return list(await asyncio.gather(*(one(s) for s in samples)))


def run_calls_sync(
    samples: Sequence[Sample], registry: ProfileRegistry, profile: str, concurrency: int = 4
) -> list[CallResult]:
    """`run_calls` from synchronous code."""
    return asyncio.run(run_calls(samples, registry, profile, concurrency))


def score_probe(
    samples: Sequence[Sample], results: Sequence[CallResult], market: str, profile: str,
    *, model: str | None = None, seed: int = 0,
) -> ProbeReport:
    """Hit rates against chance, usage and the validity verdict.

    An answer outside its question's lists, or a failed call, is a miss on every measure. Chance is
    the mean over questions of a uniform guess's hit probability: 1/K for the exact year, the share of
    candidate years within one year of the truth for within-one, 1/(number of companies) for the company.
    """
    exact = near = company = 0
    chance_exact: list[float] = []
    chance_near: list[float] = []
    chance_company: list[float] = []
    for sample, result in zip(samples, results, strict=True):
        truth = sample.date.year
        years = sample.year_choices
        chance_exact.append(1 / len(years))
        chance_near.append(sum(abs(y - truth) <= 1 for y in years) / len(years))
        chance_company.append(1 / len(sample.company_choices))
        answer = result.answer
        if answer is None:
            continue
        if answer.year in years:
            exact += answer.year == truth
            near += abs(answer.year - truth) <= 1
        company += answer.company == sample.company
    n = len(samples)
    costs = [r.cost_usd for r in results]
    cost = None if not costs or any(c is None for c in costs) else float(sum(c for c in costs if c is not None))
    year_within_one = hit_rate(near, n, float(np.mean(chance_near)) if n else 0.0)
    company_rate = hit_rate(company, n, float(np.mean(chance_company)) if n else 0.0)
    return ProbeReport(
        market=market, profile=profile, model=model or profile, seed=seed, calls=n,
        failed=sum(r.answer is None for r in results), requests=sum(r.requests for r in results),
        input_tokens=sum(r.input_tokens for r in results), output_tokens=sum(r.output_tokens for r in results),
        cost_usd=cost, cost_per_call_usd=None if cost is None or not n else cost / n,
        year_choices=len(samples[0].year_choices) if samples else 0,
        year_exact=hit_rate(exact, n, float(np.mean(chance_exact)) if n else 0.0),
        year_within_one=year_within_one, company=company_rate,
        verdict=backtest_validity(year_within_one, company_rate),
    )  # fmt: skip


def _line(label: str, h: HitRate) -> str:
    return f"{label:<22}{h.hits:>4}/{h.n:<4} {h.rate:6.1%}  95% [{h.lo:6.1%}, {h.hi:6.1%}]  chance {h.chance:6.1%}"


def render_text(report: ProbeReport) -> str:
    """The report as plain text."""
    cost = "unknown (model not priced)" if report.cost_usd is None else f"${report.cost_usd:.4f}"
    per_call = "" if report.cost_per_call_usd is None else f" (${report.cost_per_call_usd:.5f} per call)"
    lines = [
        f"Leakage probe: market {report.market}, profile {report.profile}, model {report.model}, seed {report.seed}",
        (
            f"calls {report.calls} ({report.failed} failed, {report.requests} requests), tokens "
            f"{report.input_tokens} in / {report.output_tokens} out, cost {cost}{per_call}"
        ),
        f"candidate years per question: {report.year_choices}",
        "",
        _line("year (exact)", report.year_exact),
        _line("year (within one year)", report.year_within_one),
        _line("company (1 of 10)", report.company),
        "",
        "backtest-valid: " + ("yes" if report.verdict.backtest_valid else "NO (leakage)"),
        *(f"  - {r}" for r in report.verdict.reasons),
    ]
    return "\n".join(lines)


def _names(store: Any, symbols: Sequence[str]) -> dict[str, str]:
    """Company names from the store's profiles; a symbol without one is left out (never sampled)."""
    names: dict[str, str] = {}
    for symbol in symbols:
        with contextlib.suppress(Exception):  # an unreadable profile only drops the symbol
            frame = store.query("profile", symbol).frame
            if not frame.empty and isinstance(name := frame.iloc[-1]["name"], str) and name:
                names[symbol] = name
    return names


async def _load(args: argparse.Namespace) -> tuple[PricePanel, dict[str, str]]:
    """The market's panel and names from the lab config's source store."""
    from alpha_nodes.evaluation.panel import load_panel
    from alpha_nodes.evaluation.report import load_lab_config
    from lensgraph.cli import store_root
    from lensgraph.sources import build_source_store
    from lensgraph.store.files import FileBlobStore

    config = load_lab_config(args.config)
    market = next((m for m in config.lab.markets if m.name == args.market), None)
    if market is None:
        raise SystemExit(f"market {args.market!r} not in {args.config}: {[m.name for m in config.lab.markets]}")
    root = store_root(args.store)
    store = build_source_store(config.sources, root, FileBlobStore(root / "blobs"), offline=args.offline or None)
    try:
        panel = await load_panel(config.lab, market, store, offline=args.offline or config.sources.offline)
        return panel, _names(store, list(panel.tr.columns))
    finally:
        store.close()


def main(argv: list[str] | None = None) -> int:
    """Run the probe: load the panel, draw the questions, ask the model, print and save the report."""
    from lensgraph.cli import load_env, store_root

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True, help="a lab YAML, e.g. runs/m9_lab.yaml")
    parser.add_argument("--market", required=True, help="a market name of the config's lab, e.g. GB")
    parser.add_argument("--n", type=int, default=100)
    parser.add_argument("--profile", default="dev")
    parser.add_argument("--store", type=Path, default=None)
    parser.add_argument("--offline", action="store_true", help="use only what the store holds")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--out", type=Path, default=None, help="JSON path (default <store>/probe/...)")
    parser.add_argument("--concurrency", type=int, default=4)
    args = parser.parse_args(argv)

    load_env()
    registry = ProfileRegistry()
    registry.require_credentials([args.profile])
    panel, names = asyncio.run(_load(args))
    lens = bound_lens()
    samples = draw_samples(panel, names, lens, n=args.n, seed=args.seed)
    if len(samples) < args.n:
        print(f"only {len(samples)} of {args.n} questions could be drawn from {panel.market}", file=sys.stderr)
    results = asyncio.run(run_calls(samples, registry, args.profile, args.concurrency))
    report = score_probe(
        samples, results, panel.market, args.profile,
        model=describe_model(registry.model_for(args.profile)), seed=args.seed,
    )  # fmt: skip
    print(render_text(report))
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out = args.out or store_root(args.store) / "probe" / f"probe_leakage-{panel.market}-{stamp}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report.model_dump_json(indent=2))
    print(f"\n{out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
