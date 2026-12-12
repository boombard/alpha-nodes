---
id: TASK-203
title: >-
  MVP.3 Portfolio contracts: signal, evidence, expected-return, policy and trade
  models
status: Done
assignee: []
created_date: '2026-12-12T05:20:40Z'
updated_date: '2026-12-12T05:49:00Z'
labels:
  - finance
  - contracts
  - portfolio
milestone: m-16
dependencies: []
ordinal: 197000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Part of milestone m-16 (MVP: ranked universe to portfolio weights); this is M13.2 (library-evaluation-portfolio.md section 8) moved into the MVP. It fixes the shared interfaces the rest of the milestone fans out against, and M13's backtest reuses them unchanged: the portfolio step is **one formation date** of the future backtest loop.

Source of the design: documentation/research/expected-returns.md sections 2.1 and 9 (inputs, outputs, policy level, guards), library-evaluation-portfolio.md section 6 (placement: `alpha_nodes.portfolio`, kernels in `alpha_nodes.kernels`), portfolio-optimisation-methods.md section 2 (no Black-Litterman, CVaR or robust risk now).

## Decisions taken in planning (user, 2026-12-12)
- Signals in the MVP score: `mom_12_1` (price, listing-country peers, measured IC), `season_1y` (price, GB only, measured), `roic_pretax_mean` (fundamental sector rank, **prior** IC) and `earnings_yield` (fundamental sector rank, **prior** IC). Prior IC = half of momentum's measured IC in the same market; prior signals together capped at 40% of the blend weight.
- AI output never enters any model here (hard rule; expected-returns.md 5.1). `SignalSpec.source` is restricted to the two deterministic peer-distribution nodes.
- Defaults: base currency GBP; account value GBP 50,000 (assumption until the IG cost task reports); position cap 10%; at most 20 names; sector cap 25%; R1 dispersion scaling; R5 risk aversion as a fixed config value (default 1.0, the spike's `common.py`); covariance from **weekly** returns (Europe and US close at different times, which biases daily cross-market correlations down), 104 weeks, Ledoit-Wolf.
- Policies behind one protocol: `mean_variance` (default) and `top_n_equal` (proves the swap; M13 adds parametric and score-tilt).
- Evidence is dated: an evidence window ending on or after the formation date is an error (walk-forward guard, pinned later in the build task).

## Files
- Create: `packages/alpha_nodes/src/alpha_nodes/portfolio/__init__.py`, `packages/alpha_nodes/src/alpha_nodes/portfolio/models.py`, `packages/alpha_nodes/tests/portfolio/__init__.py` (if the test layout needs it), `packages/alpha_nodes/tests/portfolio/conftest.py` (toy fixtures: 8 symbols over 2 regions and 3 sectors, a toy `SignalScores`, a toy weekly returns frame, toy quotes), `packages/alpha_nodes/tests/portfolio/test_models.py`, `documentation/design/finance/portfolio.md`
- Create glossary entries (one file each under `packages/alpha_nodes/src/alpha_nodes/glossary/`): `signal-score`, `composite-score`, `expected-return-mu`, `information-coefficient-prior`, `return-dispersion`, `target-weight`, `ex-ante-volatility`, `ledoit-wolf-covariance`
- Modify: `documentation/design/finance/README.md` (index row), `documentation/design/finance/evaluation.md` (point the Portfolio backtest row at portfolio.md)

## Interfaces
- Produces (all pydantic, `extra="forbid"`, frozen; `pd`/`np` fields only where marked, with `arbitrary_types_allowed`):
  - `SignalSource = Literal["peer_distribution", "fundamental_peer_distribution"]`; `EvidenceStatus = Literal["measured", "prior", "unmeasured"]`
  - `SignalSpec(signal_id: str, source: SignalSource, field: str, sign: Literal[1, -1] = 1, markets: list[str] = [])`: `markets` are listing countries where the signal applies, empty = all; validator: `field` is in `PEER_FIELDS` or `FUNDAMENTAL_PEER_FIELDS` to match `source`
  - `SignalEvidence(signal_id: str, market: str, status: EvidenceStatus, ic_mean: float, ic_se: float | None = None, n_months: int | None = None, horizon_months: int = 1, window_start: date | None = None, window_end: date, source: str)`: `source` is `"lab:<report or research note>"` or `"prior:<ruling>"`; validator: `prior` and `measured` need a non-empty source
  - `BlendSpec(weighting: Literal["equal", "ic"] = "ic", shrink_to_equal: float = Field(0.25, ge=0, le=1), max_prior_weight: float = Field(0.4, ge=0, le=1))`
  - `SignalScores(effective_date: date, signals: list[SignalSpec], symbols: list[str], markets: list[str], sectors: list[str | None], percentiles: dict[str, list[float | None]], groups: dict[str, list[str | None]], weights_used: dict[str, dict[str, float]], composite: list[float | None], evidence: list[SignalEvidence])` with `score(candidate_id) -> float | None` (satisfies lensgraph's `DrawScores`) and `index_of(symbol) -> int | None`; `weights_used[market][signal_id]` is the blend coefficient `b`
  - `ExpectedReturns(formation_date: date, symbols: list[str], mu: list[float], composite: list[float], contributions: dict[str, list[float]], scale: float, coverage: list[int], flags: dict[str, list[str]])`: `mu` monthly decimal; flags per symbol from `{"prior_used", "no_rank:<signal_id>", "ic_unmeasured:<signal_id>"}`
  - `CostModel(buy_bps: dict[str, float], sell_bps: dict[str, float], flat_fee: dict[str, float], fx_bps: float = 0.0, source: str)`: keyed by listing country; `buy_bps["GB"]` includes stamp duty; `flat_fee` in the base currency
  - `PortfolioSpec(base_currency: str = "GBP", account_value: float = 50_000, policy: Literal["mean_variance", "top_n_equal"] = "mean_variance", max_weight: float = 0.10, max_names: int = 20, sector_cap: float | None = 0.25, risk_aversion: float = 1.0, cov_frequency: Literal["weekly", "daily"] = "weekly", cov_window: int = 104, dispersion_windows: int = 12, dispersion_window_sessions: int = 21, min_trade_value: float = 500.0, cost: CostModel)`
  - `TargetWeights(formation_date: date, policy: str, weights: dict[str, float], cash: float, solver_status: str | None, ex_ante_vol: float | None, binding: list[str])`: weights sum to `1 - cash` within 1e-9; annualised `ex_ante_vol`
  - `Holding(symbol: str, shares: float)`; `Quote(symbol: str, price: float, currency: str, fx_to_base: float, listing_country: str, as_of: date)`: `price` in major units
  - `Trade(symbol: str, side: Literal["buy", "sell"], shares: int, price: float, currency: str, value_base: float, cost_base: float)`; `SkippedTrade(symbol: str, reason: str)`; `TradeList(trades: list[Trade], skipped: list[SkippedTrade], total_cost_base: float, turnover: float)`
  - `PortfolioResult(portfolio_id: str, campaign_id: str, created_at: datetime, formation_date: date, spec: PortfolioSpec, scores_effective_date: date, expected: ExpectedReturns, target: TargetWeights, trades: TradeList, evidence: list[SignalEvidence], notes: list[str])`: `notes` always includes the survivorship note and a line per prior used
  - `class PortfolioPolicy(Protocol): name: ClassVar[str]; def target_weights(self, inputs: PolicyInputs) -> TargetWeights: ...`
  - `PolicyInputs(formation_date: date, expected: ExpectedReturns, cov_monthly: np.ndarray, sectors: list[str | None], current: dict[str, float], spec: PortfolioSpec)`: `cov_monthly` square, aligned with `expected.symbols`
  - Errors: `class PortfolioError(Exception)`, `EvidenceAfterFormation(PortfolioError)`, `InfeasibleConstraints(PortfolioError)`, `OptimiserFailed(PortfolioError)`
- Consumes: `alpha_nodes.peers.PEER_FIELDS`, `FUNDAMENTAL_PEER_FIELDS`; lensgraph's `DrawScores` arrives with the ranked-draw task, so check it structurally here (a test calls `score`), not by import.

## Steps
1. Read expected-returns.md 2.1, 2.3 and 9; library-evaluation-portfolio.md 6; design/finance/lenses.md (Peer ranking, Fundamental peer ranking).
2. Tests first: `test_signal_spec_field_must_match_source`, `test_signal_source_rejects_lens_or_ai_node` (only the two literals validate), `test_evidence_prior_needs_source`, `test_signal_scores_score_and_missing_symbol_none`, `test_target_weights_sum_check`, `test_portfolio_spec_defaults`, `test_models_roundtrip_json` (every model except `PolicyInputs`), `test_policy_protocol_toy_policy_type_checks`.
3. Write the models, the protocol and the fixtures.
4. Write design/finance/portfolio.md: purpose (MVP live portfolio = one formation date of M13's backtest), the pipeline (signal_scores -> ranked draw -> lenses accept/reject -> expected returns -> covariance -> policy -> trade list), the formulas from expected-returns.md 2.1 (score, blend with shrink and prior cap, scale, optimise), the boundary (no AI output), the defaults above with who ruled them, what is deferred to M13 (backtest loop, regression blend, own-volatility scaling arm, parametric and score-tilt policies, market-state overlay). Later tasks fill their own sections.
5. Glossary entries (instructions in design/core/glossary-units.md, Glossary). Draft status.
6. `uv run pytest -m ""`, ruff, pyright.

## Out of scope
Any computation (kernels, node, optimiser, loader, trades come in later tasks); cvxpy; CLI; web.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 alpha_nodes.portfolio.models defines the models and errors listed in Interfaces with validators and JSON round-trips
- [x] #2 SignalSpec.source accepts only the two deterministic peer-distribution nodes
- [x] #3 PortfolioPolicy protocol and PolicyInputs exist; toy fixtures in tests/portfolio/conftest.py
- [x] #4 design/finance/portfolio.md exists with the pipeline, formulas, defaults and what M13 defers; glossary entries added
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_33dcdc5087c2, worktree task-203

round 1 sent: 1 findings (head d7b114d)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-203 review summary

Worker summary: portfolio contracts in alpha_nodes/portfolio/models.py (signal, evidence, expected-return, policy and trade models, errors, policy protocol), toy fixtures in tests/portfolio/conftest.py, design/finance/portfolio.md, 8 glossary entries (category portfolio, Draft), README index row and the evaluation.md Portfolio backtest row pointing at portfolio.md. All 4 ACs met. Full suite 2692 passed, 1 skipped; ruff and pyright clean.

Rounds: 2. Round 1: 1 finding (tests for the two extra validators, plus ruff format). Round 2: resolved, NO FINDINGS.

Verdict: ready for human review.

Open points (rulings the task did not dictate):
1. Extra validators: SignalScores per-symbol lists must be equal length; PolicyInputs.cov_monthly must be square and sized to expected.symbols. Reviewer read them as within the spec's "aligned"/"square" wording. Cost if wrong: a later task relaxes them.
2. unmeasured SignalEvidence may have an empty source; only prior and measured need one.
3. Glossary entries use empty fields and implemented_by (portfolio models are not AI-lens inputs, so claim tests would call them stale); 13 existing entries already do this. Later tasks can add claims.
4. No tests/portfolio/__init__.py (importlib mode; no other test dir has one).
5. EvidenceAfterFormation is defined but not enforced here; portfolio.md says the guard is pinned in the build task.

Landed 0ac5255..0ac5255 on main
<!-- SECTION:FINAL_SUMMARY:END -->
