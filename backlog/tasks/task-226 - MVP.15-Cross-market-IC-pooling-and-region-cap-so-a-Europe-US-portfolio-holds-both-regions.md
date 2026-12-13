---
id: TASK-226
title: >-
  MVP.15 Cross-market IC pooling and region cap so a Europe + US portfolio holds
  both regions
status: In Progress
assignee: []
created_date: '2026-12-13T04:37:57Z'
updated_date: '2026-12-13T04:46:16Z'
labels:
  - finance
  - portfolio
milestone: m-16
dependencies: []
references:
  - documentation/research/mvp-demo.md
  - documentation/design/finance/portfolio.md
ordinal: 219000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Follow-up to the MVP demo (TASK-214, documentation/research/mvp-demo.md sections 5 and 6): the portfolio held 13 names, all GB, although 18 US and 18 Europe names were accepted. `mu = D x composite` and the composite's coefficients are each market's own IC (US momentum 0.007 against GB 0.025, DE 0.027), so US composites are about 5x smaller and the optimiser never buys them. This task adds two opt-in switches, both off by default so existing runs and memo keys behave as before: partial pooling of each signal's IC across markets, and a region cap in the portfolio constraints.

## Decisions taken in planning (user, 2026-12-13)
- **Pool ICs across markets.** A noisy per-market IC is shrunk towards the signal's cross-market mean: `ic_used[m] = (1 - p) * ic[m] + p * mean(ic over pooled markets)`, with `p = BlendSpec.pool_markets` in [0, 1], default 0 (no pooling). The pooled markets of a signal are those with an **admitted** evidence row (`measured` or `prior`, `ic > 0`, market within the signal's `markets`); equal weight per market. A market with no admitted row for the signal stays at weight 0 (pooling never admits a signal; signs are never flipped). `prior` status is kept per market, so `max_prior_weight` still applies as now. Pooling happens before `blend_coefficients` (its shrink-to-equal and prior cap are unchanged).
- **Region cap.** `PortfolioSpec.region_cap: float | None = None`; when set, `sum(w[region]) <= region_cap` per region, exactly like `sector_cap`. A name's region is the UN M49 region (`geography.countries()[country].un_region`) of its listing country (its `SignalScores.markets` entry); an unknown country or None region is region `"unknown"`. Both the mean-variance optimiser and `TopNEqualPolicy` honour it; feasibility is checked before solving and a cap is never relaxed silently.
- The IC evidence, the expected-returns formula and the optimiser's objective are not changed.
- `runs/mvp.yaml` is TASK-214's file and is **not** touched here: after this task, TASK-214 is rebased onto it, sets the switches and reruns the demo.

## Files
- Modify: `packages/alpha_nodes/src/alpha_nodes/kernels/portfolio.py`, `packages/alpha_nodes/src/alpha_nodes/portfolio/models.py`, `packages/alpha_nodes/src/alpha_nodes/nodes/signal_scores.py`, `packages/alpha_nodes/src/alpha_nodes/portfolio/optimise.py`, `packages/alpha_nodes/src/alpha_nodes/portfolio/policies.py`, `packages/alpha_nodes/src/alpha_nodes/portfolio/build.py`, `documentation/design/finance/portfolio.md`
- Tests: `packages/alpha_nodes/tests/test_kernels_portfolio.py`, `packages/alpha_nodes/tests/test_signal_scores.py`, `packages/alpha_nodes/tests/portfolio/test_models.py`, `packages/alpha_nodes/tests/portfolio/test_optimise.py`, `packages/alpha_nodes/tests/portfolio/test_policies.py`, `packages/alpha_nodes/tests/portfolio/test_build.py`, `packages/alpha_nodes/tests/portfolio/conftest.py`

## Interfaces
Produces:
- `kernels.portfolio.pool_ic(ic: np.ndarray, admitted: np.ndarray, pool: float) -> np.ndarray`: `(M,)` ICs of one signal across markets and the admitted mask; returns the pooled ICs, unchanged where not admitted; `pool` outside [0, 1] raises `ValueError`; no admitted market returns `ic` unchanged.
- `BlendSpec.pool_markets: float = Field(default=0.0, ge=0, le=1)`.
- `PortfolioSpec.region_cap: float | None = None` (positive when set).
- `PolicyInputs.regions: list[str | None]` aligned with `expected.symbols` (validated like `sectors`).
- `optimise_mean_variance(..., regions: Sequence[str | None] | None = None, region_cap: float | None = None)` and `check_feasible(..., regions=None, region_cap=None)`; `binding` gains `region_cap:<region>`.
Consumes: `geography.countries()` (country -> `un_region`), `SignalScores.markets`.

## Steps
1. `pool_ic` kernel with hand-value tests: `test_pool_ic_zero_pool_is_identity`, `test_pool_ic_full_pool_gives_the_admitted_mean`, `test_pool_ic_leaves_non_admitted_untouched`, `test_pool_ic_rejects_pool_outside_unit_interval`.
2. `BlendSpec.pool_markets`; `SignalScoresNode._coefficients` computes the signal's admitted ICs across **all** evidence markets, pools them with `pool_ic`, then calls `blend_coefficients` with the pooled IC for the market. Add `pool_ic` to `code_deps`. Tests: `test_pool_markets_zero_matches_current_composites`, `test_pool_markets_raises_low_ic_market_weights` (US 0.007 / GB 0.025 fixture: with p = 1 both markets get the same momentum weight), `test_pooling_never_admits_a_signal_without_evidence`. Check whether adding a defaulted field to `BlendSpec` changes the memo salt of existing configs; if it does, say so in the summary (do not work around it).
3. Generalise the sector-cap group constraint in `optimise.py` into one helper used for both sectors and regions (DRY: constraint, feasibility room, binding labels). Tests: `test_region_cap_limits_each_region`, `test_region_cap_infeasible_raises_naming_regions`, `test_region_cap_binding_is_reported`, `test_no_region_cap_matches_previous_weights`.
4. `PortfolioSpec.region_cap`, `PolicyInputs.regions`; `MeanVariancePolicy` passes them through; `TopNEqualPolicy` skips a name whose region would pass the cap (as for sectors). Tests in test_policies.py and test_models.py.
5. `build.py` maps each name's market to its UN region and fills `PolicyInputs.regions`; the result notes name the region cap when set. `test_build_region_cap_spreads_weights_across_regions` (offline fixture store with GB and US names where US composites are smaller: without the cap all weight is GB, with `region_cap: 0.6` at least 40% is US).
6. Update design/finance/portfolio.md: Kernels table (`pool_ic`), Signal scores (Evidence keys: pooling), Optimiser (region cap), Policies, Build (regions). Full run `uv run pytest -m ""`, ruff, pyright.

## Out of scope
- Changing IC evidence values, the expected-returns formula, the optimiser objective or the default `PortfolioSpec`/`BlendSpec` behaviour.
- `runs/mvp.yaml` and the demo rerun (TASK-214 does that after rebasing on this task).
- UI changes (the Portfolio tab already shows the region split).
- Min-weight-per-region floors, the regression blend (M13), cost-cap overshoot.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 pool_ic kernel pools a signal's admitted ICs across markets with hand-value tests; pool 0 is the identity
- [ ] #2 BlendSpec.pool_markets (default 0) applies pooling in signal_scores; default composites are unchanged
- [ ] #3 PortfolioSpec.region_cap (default None) caps each UN region's weight in mean-variance and top_n_equal, with feasibility checks and binding labels
- [ ] #4 build fills regions from listing country; a fixture build with region_cap 0.6 holds at least 40% US where it held none without
- [ ] #5 design/finance/portfolio.md documents pooling and the region cap
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 New tests are cheap: no test >1s in the quick run (`--durations`) without a reason; campaign/notebook/subprocess tests are e2e
- [ ] #5 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Worker: dispatch ctx_bb0990d2101d, worktree task-226

round 1 sent: 4 findings
<!-- SECTION:NOTES:END -->
