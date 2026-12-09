---
id: TASK-130
title: M9.5 Cross-section and inference kernels
status: Done
assignee: []
created_date: '2026-12-08T04:49:47Z'
updated_date: '2026-12-08T07:08:53Z'
labels:
  - finance
  - kernels
milestone: m-9
dependencies:
  - TASK-127
references:
  - documentation/design/finance/evaluation.md
type: feature
ordinal: 126000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The lab's statistics as numpy kernels: cross-section kernels (peer percentile, forward returns, rank IC, bucket means, bucket turnover) and inference kernels (Newey-West t, its lag rule, naive t). M10 reuses `peer_percentile` in the lens path and M12 reuses all of them, so they live in `alpha_nodes.kernels`, not in the evaluation package. Conventions: design/finance/evaluation.md, Evaluation, "Signal lab: library decision and design" (Conventions) and Calculation layers (the 2-D exception). The spike's versions are in `spikes/m9-signal-lab/lab.py`; the report (section 5) has the numbers they matched.

**Design rules (TASK-127 planning):**
- Cross-section kernels take 2-D float64 `(dates, assets)` arrays; **NaN = absent**, `±inf` raises `ValueError`. `groups` is a 1-D int array (one code per asset column, `-1` = no group, which makes that asset absent under grouping).
- **No per-date Python loop** over a pandas object (the spike's `qcut` loop was 60-90% of its runtime). Rank with `scipy.stats.rankdata(..., axis=1, nan_policy="omit")` (average ties); loop over groups (about 11), not dates. Bucket means use masks and `nanmean`-style sums along the asset axis.
- `scipy` becomes an explicit dependency of `alpha-nodes` (already installed through `yfinance[repair]`, so no new weight); `statsmodels` joins the workspace `dev` group as the oracle and is never imported outside tests.
- Inference kernels follow the 1-D finite rule: the caller drops absent dates first.

## Files
- Create:
  - `packages/alpha_nodes/src/alpha_nodes/kernels/cross_section.py`
  - `packages/alpha_nodes/src/alpha_nodes/kernels/inference.py`
  - `packages/alpha_nodes/tests/test_kernels_cross_section.py`
  - `packages/alpha_nodes/tests/test_kernels_inference.py`
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/kernels/__init__.py` (exports; docstring mentions the 2-D exception)
  - `packages/alpha_nodes/src/alpha_nodes/kernels/_validate.py` (a 2-D check: `as_panel(x, name)` -> float64 2-D, raises on inf, allows NaN)
  - `packages/alpha_nodes/pyproject.toml` (`scipy`), root `pyproject.toml` (`statsmodels==0.15.0` in `dev`), `uv.lock`

## Interfaces
Consumes: numpy, `scipy.stats.rankdata`.

Produces:
```python
# kernels/cross_section.py   (T dates x N assets; NaN = absent)
def peer_percentile(values: np.ndarray, groups: np.ndarray | None = None, min_group: int = 1) -> np.ndarray
    # (T, N). Per row and group: average rank r of ties among present values, pct = (r-1)/(n-1); n == 1 -> 0.5.
    # Groups with fewer than min_group present members, and assets with group -1, are NaN.
def forward_returns(levels: np.ndarray, horizon: int) -> np.ndarray
    # (T, N): levels[t+h] / levels[t] - 1; NaN if either is absent; the last h rows NaN. levels > 0 where present.
def rank_ic(signal: np.ndarray, fwd: np.ndarray, groups: np.ndarray | None = None,
            min_group: int = 1, min_n: int = 20) -> np.ndarray
    # (T,): on the names present in both, Pearson of peer_percentile(signal) and peer_percentile(fwd)
    # (same groups); NaN when fewer than min_n such names or zero variance.
def bucket_of(pct: np.ndarray, quantiles: int) -> np.ndarray
    # (T, N) float: min(floor(pct * q), q - 1); NaN where pct is NaN.
def bucket_means(pct: np.ndarray, fwd: np.ndarray, quantiles: int, min_n: int = 20) -> np.ndarray
    # (T, q): equal-weight mean fwd per bucket over names with both; a row with < min_n such names is NaN.
def present_mean(pct: np.ndarray, fwd: np.ndarray, min_n: int = 20) -> np.ndarray
    # (T,): mean fwd over names with both; NaN under min_n (the cross-section mean for top excess).
def bucket_turnover(pct: np.ndarray, quantiles: int, bucket: int, lag: int) -> np.ndarray
    # (T,): share of names in `bucket` at t that were not in it at t - lag; NaN for t < lag or an empty bucket.

# kernels/inference.py   (1-D finite)
def nw_lag(n: int, horizon: int = 1) -> int
    # clamp(max(floor(4 * (n / 100) ** (2 / 9)), horizon - 1), 1, max(1, n // 2))
def naive_t(x: np.ndarray) -> float              # mean / (std(ddof=1) / sqrt(n)); nan if n < 2 or std == 0
def newey_west_t(x: np.ndarray, lags: int, small_sample: bool = True) -> float
    # Bartlett weights 1 - k/(lags+1); variance x n/(n-1) when small_sample; nan if n < 2 or variance <= 0
```

## Steps
- [ ] Write the failing tests:
  - cross-section: `test_peer_percentile_hand_values` (a 2x5 array with a tie and a NaN, by hand), `test_peer_percentile_groups_and_min_group`, `test_peer_percentile_lone_member_half`, `test_peer_percentile_rejects_inf`, `test_forward_returns_hand_values_and_tail_nan`, `test_rank_ic_matches_spearmanr` (random 40x60 panel with ~20% NaN: each row equals `scipy.stats.spearmanr` on the jointly present names to 1e-12), `test_rank_ic_grouped_is_within_group_spearman` (hand construction: two groups each perfectly ranked -> IC 1.0), `test_rank_ic_below_min_n_is_nan`, `test_bucket_of_edges` (pct 0, 0.25, 0.7499, 0.75, 1.0 with q=4), `test_bucket_means_matches_qcut_loop` (equals a plain per-row loop with `pd.qcut(rank(method="first"))` where buckets have equal sizes; documents that ties at a boundary may differ), `test_present_mean`, `test_bucket_turnover_hand_values`
  - inference: `test_nw_lag_rule` (n=168,h=1 -> 4; n=168,h=3 -> 4; n=168,h=12 -> 11; n=6,h=12 -> 3; n=1 -> 1), `test_naive_t_hand_value`, `test_newey_west_matches_statsmodels` (AR(1) series T=500 seeded, lags 5: equals `sm.OLS(x, ones).fit(cov_type="HAC", cov_kwds={"maxlags": 5}).tvalues[0]` to 1e-10 with `small_sample=False`), `test_newey_west_small_sample_factor` (equals the uncorrected t times sqrt((n-1)/n)), `test_newey_west_lag0_equals_naive_up_to_ddof`, `test_constant_series_nan`, `test_inference_rejects_nonfinite`
  - speed guard: `test_cross_section_kernels_vectorised` (a 400 x 3000 panel through peer_percentile with 11 groups, rank_ic and bucket_means runs in under 5 s; a loose guard against a per-date loop, not a benchmark)
- [ ] Run `uv run pytest packages/alpha_nodes/tests/test_kernels_cross_section.py packages/alpha_nodes/tests/test_kernels_inference.py -q`. Expected: FAIL.
- [ ] Implement. Each docstring states the formula and conventions (Calculation layers). `uv add` scipy to alpha-nodes and `uv add --group dev statsmodels==0.15.0` at the root; commit `uv.lock`.
- [ ] Run `uv run pytest -q`, `uv run ruff check`, `uv run pyright`. Expected: PASS.
- [ ] Commit: `feat(alpha_nodes): cross-section and inference kernels (TASK-<n>)`.

Out of scope: frame adapters and metric assembly (the metrics task); signal kernels (the signals task); a block bootstrap; design/finance/evaluation.md (conventions already written by TASK-127; fix the doc only if the implementation must differ, and say why).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 kernels.cross_section provides peer_percentile, forward_returns, rank_ic, bucket_of, bucket_means, present_mean and bucket_turnover on 2-D arrays with NaN as absent and inf rejected
- [x] #2 rank_ic equals scipy.stats.spearmanr per date to 1e-12 on a random panel with missing values
- [x] #3 kernels.inference provides nw_lag, naive_t and newey_west_t; newey_west_t equals statsmodels HAC to 1e-10 and applies the n/(n-1) factor when small_sample
- [x] #4 No per-date Python loop: a 400 x 3000 panel with 11 groups runs through the cross-section kernels in under 5 s
- [x] #5 scipy is a declared alpha-nodes dependency and statsmodels==0.15.0 is in the dev group only; uv.lock updated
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
Worker: dispatch ctx_61f56fa7947d, worktree task-130

force-started despite m-8 wait (TASK-118 open), user approved 2026-12-08; no file overlap with TASK-118

round 1 sent: 3 findings

round 2 sent: 1 finding (round 1 resolved)
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: cross-section kernels (kernels/cross_section.py: peer_percentile, forward_returns, rank_ic, bucket_of, bucket_means, present_mean, bucket_turnover) and inference kernels (kernels/inference.py: naive_t, newey_west_t, nw_lag) on 2-D arrays with NaN = absent and inf rejected (as_panel in _validate.py). rank_ic equals scipy spearmanr to 1e-12; Newey-West t equals statsmodels HAC to 1e-10 (statsmodels==0.15.0 in dev only, used only as a test oracle); scipy>=1.18.1 added to alpha-nodes. A vectorisation test (400x3000, 11 groups) runs under 5 s. Commits bad61e3, 015fdd0 and the round 2 commit. Full pytest 2010 passed after round 1; ruff and pyright clean.

Rounds: 3. Round 1: validate lags/n/horizon in inference kernels, validate bucket in bucket_turnover, extract a shared _paired helper. Round 2: anchor the error-message match in test_nw_lag_rejects_bad_arguments. Verdict: no open findings.

Open points (worker rulings, accepted by review):
- Kernels validate more than the task listed: groups (1-D int, length N), int parameters, quantiles >= 2, forward_returns levels > 0 where present (ValueError).
- rank_ic ranks only jointly-present names (needed to equal spearmanr); grouped rank_ic = pooled Pearson of within-group percentiles; min_n counts names that survive min_group.
- naive_t / newey_west_t return NaN for a constant series (ptp == 0), because float rounding made std != 0.
- bucket_turnover: a name absent at t-lag counts as not in the bucket.
- design/finance/evaluation.md unchanged (implementation matches it).
- uv.lock adds statsmodels' transitive packages; branch is behind main, rebase on land.

Landed 54c08cb..54c08cb on main
<!-- SECTION:FINAL_SUMMARY:END -->
