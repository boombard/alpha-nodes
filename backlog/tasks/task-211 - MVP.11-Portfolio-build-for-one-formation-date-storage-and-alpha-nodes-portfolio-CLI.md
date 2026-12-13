---
id: TASK-211
title: >-
  MVP.11 Portfolio build for one formation date, storage and alpha-nodes
  portfolio CLI
status: Done
assignee: []
created_date: '2026-12-12T05:21:09Z'
updated_date: '2026-12-13T03:29:16Z'
labels:
  - finance
  - portfolio
  - cli
milestone: m-16
dependencies:
  - TASK-207
  - TASK-208
  - TASK-209
  - TASK-210
ordinal: 205000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Part of milestone m-16. Wires the pieces into **one formation date**: a finished campaign's accepted names -> expected returns -> covariance -> policy -> trade list -> a stored `PortfolioResult`, plus an `alpha-nodes portfolio` command. This function is the step M13's backtest loop will call per month, so it takes the formation date and its inputs explicitly and reads nothing dated after it.

## Decisions taken in planning (user, 2026-12-12)
- The scores come from the campaign itself: the `signal_scores` output stored by the campaign's draw run (`CampaignRunLink` with stage `"draw"`), read through the run index and blob store. The formation date is that output's `effective_date`. No re-scoring, so the weights match what drove the draw. A campaign without a draw run is refused with a clear message (`draw: {node: signal_scores}` needed).
- `mu_i = D * composite_i` over the accepted names that have a composite; `D` from `return_dispersion` over the **whole screen's** daily base-currency levels (`load_levels` on `SignalScores.symbols`, `dispersion_windows` x `dispersion_window_sessions`). Accepted names with no composite, or excluded by the returns loader, are dropped from the optimisation with a note each.
- Covariance: `load_returns` (weekly, `cov_window`, `min_obs` = 80% of the window) -> `ledoit_wolf` -> scaled to monthly (weekly x 52/12, daily x 21).
- Walk-forward guard: any `SignalEvidence.window_end >= formation_date` raises `EvidenceAfterFormation`.
- Policies: `MeanVariancePolicy` (cvxpy optimiser with costs from `PortfolioSpec.cost` by listing country) and `TopNEqualPolicy` (equal weight on the `max_names` highest composites, sector cap respected by skipping, never relaxed). Chosen by `PortfolioSpec.policy`.
- Quotes for the trade list: latest close on or before the formation date from the store, converted to major units and to base currency with the `fx` dataset.
- Stored at `<store>/portfolios/<campaign_id>/<portfolio_id>.json`; `portfolio_id` = content hash of (campaign id, spec, evidence, holdings, formation date). Re-running with the same inputs rewrites the same file. JSON only, no pickle.
- Config: the campaign YAML gains a top-level `portfolio:` block (`PortfolioSpec`); the command reads it from the same file the campaign ran from.
- CLI: `alpha-nodes portfolio CONFIG --campaign ID [--holdings PATH] [--store PATH] [--offline]` prints a text summary (names, weights, sectors, ex-ante volatility, priors used, trades, total cost, notes) and the JSON path last. Exit 2 with the message on `PortfolioError`.

## Amendment (user, 2026-12-13): auto-build after the campaign
- When the campaign YAML has a `portfolio:` block, `alpha-nodes campaign` builds the portfolio once the campaign finishes, including a resumed campaign that finishes. It calls the same build and save path as `alpha-nodes portfolio` (one shared helper, no second code path) and prints the same summary and JSON path after the campaign's own output. `--no-portfolio` on `alpha-nodes campaign` skips the build. The manual command stays for rebuilds (new holdings, policy or costs without re-running the campaign).
- Holdings: the `portfolio:` block takes an optional holdings file path (resolved relative to the config file). `alpha-nodes portfolio --holdings` overrides it. The path is not part of `portfolio_id`; the holdings contents are, as before. Where the field lives (on `PortfolioSpec` or in a thin config wrapper around it) is the worker's call; keep path handling out of the contracts model if that is cleaner, and record the choice in portfolio.md.
- Fail before spend: a config with a `portfolio:` block but no `draw: {node: signal_scores}` is rejected when the campaign config is loaded, before any fetch or LLM call.
- A `PortfolioError` in the auto-build leaves the finished campaign as stored. The command prints the error and the exact `alpha-nodes portfolio ...` rebuild command, and exits 2.
- Only the finance CLI (`alpha_nodes`) does this; `lensgraph campaign` is unchanged (lensgraph knows nothing of portfolios).

## Files
- Create: `packages/alpha_nodes/src/alpha_nodes/portfolio/build.py`, `packages/alpha_nodes/src/alpha_nodes/portfolio/policies.py`, `packages/alpha_nodes/src/alpha_nodes/portfolio/store.py`, `packages/alpha_nodes/tests/portfolio/test_build.py`, `packages/alpha_nodes/tests/portfolio/test_policies.py`, `packages/alpha_nodes/tests/portfolio/test_portfolio_cli.py`
- Modify: `packages/alpha_nodes/src/alpha_nodes/cli.py` (the `portfolio` command, and the auto-build plus `--no-portfolio` on `campaign`), the alpha_nodes module that loads the campaign config (`portfolio:` block parsing and the draw check; the lensgraph campaign config stays untouched), `packages/alpha_nodes/tests/test_cli.py` (or a new `tests/portfolio/test_campaign_autobuild.py`), `documentation/operations.md` (the command), `documentation/design/finance/portfolio.md` (Build and storage section)

## Interfaces
- Produces:
  - `async build_portfolio(campaign_id: str, spec: PortfolioSpec, *, store_root: Path, sources: SourceStore, holdings: Sequence[Holding] = (), offline: bool = False) -> PortfolioResult`
  - `expected_returns(scores: SignalScores, symbols: Sequence[str], dispersion: float) -> ExpectedReturns`
  - `class MeanVariancePolicy`, `class TopNEqualPolicy` (both `PortfolioPolicy`); `policy_for(spec: PortfolioSpec) -> PortfolioPolicy`
  - `save_portfolio(store_root: Path, result: PortfolioResult) -> Path`; `latest_portfolio(store_root: Path, campaign_id: str) -> PortfolioResult | None` (newest `created_at`); `list_portfolios(store_root: Path, campaign_id: str) -> list[PortfolioResult]`
- Consumes: `CampaignReader.campaign_runs`, `campaign_decisions` / the campaign result blob for the accepted list; `RunReader.node_results` and the blob store; contracts models; `load_returns`, `load_levels`; `ledoit_wolf`, `return_dispersion`; `optimise_mean_variance`; `trade_list`, `load_holdings`.

## Steps
1. Read design/finance/portfolio.md as it stands, design/core/artifact-store.md (reads), web/finance/sections.py (`merged_results`, how outputs are read from runs).
2. Tests first (toy store with a fake finished campaign: a draw run holding a toy `SignalScores`, seeded prices and fx): `test_build_end_to_end_toy_campaign`, `test_formation_date_is_scores_effective_date`, `test_evidence_after_formation_raises`, `test_campaign_without_draw_run_refused`, `test_accepted_without_composite_or_returns_dropped_with_note`, `test_expected_returns_mu_is_dispersion_times_composite`, `test_mean_variance_and_top_n_policies_swap_by_config`, `test_top_n_respects_sector_cap_without_relaxing`, `test_saved_json_roundtrip_and_latest`, `test_same_inputs_same_portfolio_id`, `test_cli_prints_summary_and_path`, `test_cli_portfolio_error_exit_2`, `test_build_reads_nothing_after_formation_date` (store holds later bars; results unchanged when they are removed), `test_campaign_command_builds_portfolio_when_block_present`, `test_campaign_command_no_portfolio_flag_skips`, `test_campaign_without_portfolio_block_builds_nothing`, `test_portfolio_block_without_draw_rejected_before_run`, `test_auto_build_error_keeps_campaign_and_prints_rebuild_command`, `test_holdings_path_from_block_and_cli_override` (fake provider; toy store).
3. Implement.
4. operations.md and portfolio.md sections.
5. `uv run pytest -m ""`, ruff, pyright.

## Out of scope
The backtest loop (M13); web view; scheduling; executing trades.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 build_portfolio reads the campaign's stored signal_scores, accepted names, returns and fx, and returns a PortfolioResult
- [x] #2 Evidence dated on or after the formation date raises; nothing after the formation date is read
- [x] #3 Mean-variance and top-N equal policies swap by config; results saved as JSON per campaign with a content-hash id
- [x] #4 alpha-nodes portfolio prints a summary and the JSON path; operations.md and portfolio.md updated
- [x] #5 alpha-nodes campaign builds and saves the portfolio when the YAML has a portfolio: block (--no-portfolio skips it); a portfolio block without a signal_scores draw is rejected before any spend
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
Worker: dispatch ctx_bedbaf09fd89, worktree task-211

round 1 sent: 3 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-211 summary (coordinator)

Worker summary: build_portfolio wires one formation date. It reads the campaign's stored signal_scores from the draw run (the formation date is their effective_date) and the accepted names, then computes mu = D x composite (D from return_dispersion over the whole screen's levels), the Ledoit-Wolf covariance scaled to monthly, the policy (MeanVariancePolicy via cvxpy, or TopNEqualPolicy), the trade list, and a stored PortfolioResult JSON at <store>/portfolios/<campaign_id>/<portfolio_id>.json. `alpha-nodes portfolio CONFIG --campaign ID [--holdings PATH]` prints the summary and the path. Auto-build (amendment 2026-12-13): `alpha-nodes campaign` builds and saves the portfolio when the YAML has a `portfolio:` block (`--no-portfolio` skips it). The block and draw check and the holdings load run before any spend, and a PortfolioError after the campaign prints the rebuild command and exits 2. Walk-forward: evidence dated on or after formation raises, and quotes, fx, levels and returns all end at the formation date.

Rounds: 2. Round 1 had 3 findings (holdings validated before spend, a test pinning the same campaign id for the stripped YAML, imports); all fixed. Checks: pytest -m '' 2858 passed, 1 skipped; ruff and pyright clean.
Verdict: good.

Open points / rulings:
- lensgraph's CampaignConfig forbids unknown keys, so `alpha-nodes campaign` runs a temp copy of the YAML without the `portfolio:` block. The campaign id is unchanged (tested), but the stored campaign config doesn't include the block; the manual rebuild reads it from the YAML file.
- policy_for(spec, listings=...) takes a symbol -> Listing(country, currency) map, which mean-variance needs for per-country costs; M13 must pass it.
- New modules outside the original Files list: portfolio/config.py (PortfolioBlock = PortfolioSpec plus a holdings path, the draw check, read_holdings) and tests/portfolio/conftest.py.
- portfolio_id = the first 16 hex characters of the content hash. TopNEqual weight = min(1/k, max_weight); names skipped by a cap leave cash.
- The block and draw check runs even with --no-portfolio.
- Sectors reach the CLI summary via SavedPortfolio (PortfolioResult has no sectors); TASK-212's view may need the same.
- TASK-214 step 4 (manual `alpha-nodes portfolio`) is now redundant after the auto-build; harmless.

Landed ce47117..ce47117 on main
<!-- SECTION:FINAL_SUMMARY:END -->
