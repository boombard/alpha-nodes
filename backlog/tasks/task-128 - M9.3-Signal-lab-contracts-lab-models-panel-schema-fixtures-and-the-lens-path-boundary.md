---
id: TASK-128
title: >-
  M9.3 Signal-lab contracts: lab models, panel schema, fixtures and the
  lens-path boundary
status: In Review
assignee: []
created_date: '2026-12-08T04:49:46Z'
updated_date: '2026-12-08T07:01:44Z'
labels:
  - finance
  - contracts
milestone: m-9
dependencies:
  - TASK-127
references:
  - documentation/design/finance.md
  - documentation/research/library-evaluation-signal-lab.md
type: feature
ordinal: 124000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The M9 contracts: the lab's pydantic models, the wide panel frame schema, toy fixtures and a fake feed for the evaluation tests, and the test that keeps `alpha_nodes.evaluation` out of the lens path (D20). Every later M9 task builds against these names. Spec: finance.md, Evaluation, "Signal lab: library decision and design"; overview.md D20, D28; the approved report documentation/research/library-evaluation-signal-lab.md (sections 4 and 6).

**Design rules (TASK-127 planning, 2026-12-08):**
- All models are frozen with `extra="forbid"`, so a typo in a lab config fails at load time.
- Undefined statistics (too few dates, zero variance) are `None`, never NaN or a placeholder.
- `MarketSpec` takes exactly one of `population` (a `listing_screen`) or `symbols` (a pinned list, e.g. the spike's US large caps for the cross-check in the demo).
- `PricePanel` frames are wide: a `DatetimeIndex` of bar dates (the union over symbols, ascending, unique) and one float column per symbol, NaN where that symbol has no bar.

## Files
- Create:
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/__init__.py` (package docstring: what the lab is, that the lens path never imports it; exports the models)
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/models.py`
  - `packages/alpha_nodes/tests/evaluation/__init__.py` (empty, if the test layout needs it; `tests/web` is the precedent)
  - `packages/alpha_nodes/tests/evaluation/conftest.py`: fixtures below
  - `packages/alpha_nodes/tests/evaluation/test_models.py`
  - `packages/alpha_nodes/tests/evaluation/test_boundary.py`

## Interfaces
Consumes: `alpha_nodes.universe.ListingScreen`, `alpha_nodes.markets.MICS`, `lensgraph.sources` (`build_source_store`, `FakeClock`, `ProviderCapabilities`, `RateLimitPolicy`, `FetchOutcome`, `WorkItem`), the `FakeFeed` pattern in `tests/test_universe.py` (copy what is needed; do not edit that file).

Produces:
```python
# evaluation/models.py  (all BaseModel, frozen=True, extra="forbid" unless noted)
SignalName = Literal["mom_12_1", "mom_6_1", "rev_1m", "vol_252", "pct_above_ma_200",
                     "ma_slope_200_20", "max_dd_756"]
Ranking = Literal["market", "sector"]

class CostSpec(BaseModel):
    buy_bps: float = Field(ge=0)    # one-way cost of a buy incl. taxes (UK stamp duty is 50 bps)
    sell_bps: float = Field(ge=0)
    def round_trip(self) -> float   # (buy_bps + sell_bps) / 1e4, as a fraction

class PeriodSpec(BaseModel):
    name: str; start: date; end: date          # formation dates in [start, end]; start <= end

class MarketSpec(BaseModel):
    name: str                                  # report label, e.g. "GB"
    calendar_mic: str                          # formation calendar; must be in markets.MICS
    population: ListingScreen | None = None    # exactly one of population / symbols
    symbols: list[str] | None = None           # pinned list (non-empty, unique)
    top_n_by_mcap: int | None = Field(default=None, gt=0)   # population only: keep the largest n
    cost: CostSpec

class LabSpec(BaseModel):
    markets: list[MarketSpec]                  # >= 1, unique names
    signals: list[SignalName]                  # >= 1, unique
    horizons: list[int] = [1, 3, 6, 12]        # months; unique, each > 0
    rankings: list[Ranking] = ["market", "sector"]
    quantiles: int = Field(default=4, ge=2)
    history_start: date                        # first bar requested
    formation_start: date
    formation_end: date | None = None          # None: last month-end that has a 1-month forward return
    periods: list[PeriodSpec] = []             # extra splits; the whole window is always reported as period "all"
    min_names: int = Field(default=20, ge=2)   # fewer names on a date -> that date is absent
    min_group: int = Field(default=5, ge=1)    # sector ranking: smaller sectors are absent on that date
    bar_tolerance_days: int = Field(default=7, ge=0)
    # validators: history_start <= formation_start; formation_start <= formation_end when set;
    # period names unique and != "all"

class PanelExclusion(BaseModel):
    symbol: str; reason: str                   # e.g. "listed after the history window", "no bars", "fetch error: ..."

class PanelCoverage(BaseModel):
    market: str
    members: int                               # after top_n_by_mcap
    with_prices: int
    exclusions: list[PanelExclusion]
    late_start: list[str]                      # first bar after formation_start + bar_tolerance_days (listed later, or renamed)
    suspect_bars: int
    notes: list[str] = []                      # population notes (e.g. listings not covered)

class PricePanel(BaseModel):                   # frozen, arbitrary_types_allowed; not serialised
    market: str
    tr: pd.DataFrame                           # PANEL_SCHEMA: total-return index
    close: pd.DataFrame                        # PANEL_SCHEMA, same index and columns as tr
    sectors: dict[str, str | None]             # symbol -> canonical sector (profile), None when unknown
    formation: pd.DatetimeIndex                # formation dates (month-end sessions), ascending
    coverage: PanelCoverage

PANEL_SCHEMA: pa.DataFrameSchema   # index: datetime64, unique, monotonic increasing;
                                   # columns: any name, float64, nullable, > 0

class TStats(BaseModel):
    mean: float | None; t_naive: float | None; t_nw: float | None
    nw_lag: int | None; n: int                 # n = dates with a value

class MetricRow(BaseModel):
    market: str; signal: SignalName; ranking: Ranking; horizon: int; period: str
    names_median: float | None                 # median names per formation date with signal and forward return
    ic: TStats
    spread: TStats                             # top minus bottom bucket, per horizon
    top_excess: TStats                         # top bucket minus the cross-section mean, per horizon
    top_turnover: float | None                 # mean share of the top bucket new since t - h
    spread_net: float | None                   # spread.mean - (top + bottom turnover) * round_trip
    top_excess_net: float | None               # top_excess.mean - top_turnover * round_trip

class StageTiming(BaseModel):
    stage: str; seconds: float                 # e.g. "panel:GB", "signals", "metrics"

class LabReport(BaseModel):
    spec: LabSpec
    created_at: datetime                       # UTC-aware, from the store clock
    coverage: list[PanelCoverage]
    rows: list[MetricRow]
    timings: list[StageTiming]
    notes: list[str]                           # always includes the survivorship note
```
Fixtures (`tests/evaluation/conftest.py`):
- `toy_panel() -> PricePanel`: 6 symbols, 3 sectors, ~3 years of business-day bars with one symbol listed late and one with a gap; hand-checkable values.
- `lab_spec() -> LabSpec`: one market (pinned symbols), two signals, horizons [1, 3].
- `price_feed(tmp_path)`: a fake provider serving `listings`, `profile`, `fx` and `prices` from dicts (prices from a seeded random walk per symbol between a listing date and the clock's today) plus a `DuckDBSourceStore` over it on a `FakeClock`; per-symbol switches for "no bars" and "error". Used by the panel-loader tests.

## Steps
- [ ] Write the failing tests:
  - `test_lab_spec_roundtrips_json` (model_dump_json -> model_validate_json equal)
  - `test_unknown_field_rejected` (a misspelt key in a LabSpec dict raises ValidationError)
  - `test_market_needs_exactly_one_universe` (both or neither of population/symbols raises)
  - `test_unknown_calendar_mic_rejected`
  - `test_duplicate_signals_horizons_markets_rejected`
  - `test_dates_ordered` (history_start > formation_start raises; formation_start > formation_end raises)
  - `test_period_named_all_rejected`
  - `test_cost_round_trip` (buy 50, sell 10 -> 0.006)
  - `test_panel_schema_accepts_toy_panel` and `test_panel_schema_rejects_duplicate_dates_and_nonpositive`
  - `test_lens_path_never_imports_evaluation`: in a subprocess, import `alpha_nodes.registry`, `alpha_nodes.campaigns`, `alpha_nodes.lenses`, `alpha_nodes.nodes`, `alpha_nodes.web` (and their submodules via `pkgutil.walk_packages`) and assert `"alpha_nodes.evaluation" not in sys.modules`
  - `test_price_feed_serves_prices` (the fixture: ensure + query a symbol returns bars from its listing date; a "no bars" symbol returns none)
- [ ] Run `uv run pytest packages/alpha_nodes/tests/evaluation -q`. Expected: FAIL.
- [ ] Implement `models.py` and the fixtures. Docstrings on every model and non-obvious field (CLAUDE.md).
- [ ] Run `uv run pytest -q`, `uv run ruff check`, `uv run pyright`. Expected: PASS.
- [ ] Commit: `feat(alpha_nodes): signal-lab contracts (TASK-<n>)`.

Out of scope: any computation (kernels, loader, metrics, runner); the CLI; changes to finance.md (the design is already there, written by TASK-127).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 alpha_nodes.evaluation.models defines LabSpec, MarketSpec, CostSpec, PeriodSpec, PricePanel, PanelCoverage, PanelExclusion, TStats, MetricRow, StageTiming, LabReport and PANEL_SCHEMA as in Interfaces
- [ ] #2 Lab models are frozen with extra=forbid; invalid specs (unknown key, both or neither universe, unknown MIC, duplicates, misordered dates, period named all) raise
- [ ] #3 A subprocess test shows the lens path (registry, campaigns, lenses, nodes, web) never imports alpha_nodes.evaluation
- [ ] #4 tests/evaluation/conftest.py provides toy_panel, lab_spec and a price_feed fake provider with no-bars and error switches
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_beb0febad69d, worktree task-128

force-started despite m-8 wait (TASK-118 open), user approved 2026-12-08; no file overlap with TASK-118

round 1 sent: 1 finding

round 1 fix interrupted: worker hit Claude 5-hour usage limit (resets 2026-12-08 07:00Z); worktree left as is

worker never reported (usage limit); coordinator verified c98228e
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: signal-lab contracts in alpha_nodes.evaluation (models.py: lab spec models + PANEL_SCHEMA, frozen, extra=forbid), a subprocess test that the lens path never imports alpha_nodes.evaluation, and test fixtures (toy_panel, lab_spec, price_feed with no_bars/errors switches). Commits 2d199e6 and c98228e. Round 1 worker run: pytest 2000 passed, ruff and pyright clean.

Rounds: 2. Round 1 found toy_panel's late-start symbol E was not late by the PanelCoverage rule (first bar 3 days after formation_start, tolerance 7); fixed in c98228e by moving TOY_LATE_START to 2021-03-01. Verdict: no open findings.

Open points:
- The worker hit Claude's 5-hour usage limit right after committing c98228e, so it never reported. The coordinator verified the fix: evaluation tests 17 passed and ruff clean in the worktree. The full suite was not rerun after c98228e (a one-line fixture change).
- Rulings the worker added beyond the task (reviewer found no conflict with TASK-131..136): PeriodSpec start <= end; symbols non-empty and unique; top_n_by_mcap rejected together with symbols; rankings unique. PANEL_SCHEMA accepts any column name (regex column). Price-feed tests live in test_models.py.
- Branch is behind main (backlog commits and TASK-129); rebase on land.
<!-- SECTION:FINAL_SUMMARY:END -->
