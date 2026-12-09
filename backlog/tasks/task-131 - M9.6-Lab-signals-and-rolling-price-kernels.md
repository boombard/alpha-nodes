---
id: TASK-131
title: M9.6 Lab signals and rolling price kernels
status: Done
assignee: []
created_date: '2026-12-08T04:49:57Z'
updated_date: '2026-12-08T08:50:51Z'
labels:
  - finance
  - kernels
milestone: m-9
dependencies:
  - TASK-128
  - TASK-130
references:
  - documentation/design/finance/evaluation.md
type: feature
ordinal: 127000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The lab's signals: rolling versions of the price calc nodes' maths as kernels, and `alpha_nodes.evaluation.signals`, which turns a `PricePanel` into one `(formation dates x symbols)` frame per signal. The research questions the lab must answer (documentation/research/price-behaviour.md, section 7 task 1) need each `price_behaviour` component alone, so the set is the lens's components plus two classic controls. Conventions: design/finance/evaluation.md, Evaluation, "Signal lab" (Signals, Formation dates).

**Design rules (TASK-127 planning):**
- A signal is computed on each symbol's **own bars** (drop NaN rows of its column first) with the same windows and kernels as the calc node, then sampled at formation dates: the value at the symbol's last bar on or before the date, if that bar is at most `bar_tolerance_days` calendar days earlier.
- Signals need their **full** window (unlike the nodes' `min_returns` / `min_bars`); a shorter history is absent.
- Each rolling kernel's value at bar `t` must equal the node's computation on the trailing slice ending at `t` (oracle test). That is what lets M12 check that as-of lens runs reproduce the lab.
- `max_dd_756` is evaluated only at the sampled bars (`max_drawdown_at`), since a full rolling max drawdown is O(n x window).

| Signal | Input | Definition (bars) | Node it mirrors |
|---|---|---|---|
| `mom_12_1` | tr_index | `rolling_skip_return(x, 252, 21)` | `Momentum` |
| `mom_6_1` | tr_index | `rolling_skip_return(x, 126, 21)` | control |
| `rev_1m` | tr_index | `rolling_skip_return(x, 21, 0)` | control (short-term reversal) |
| `vol_252` | tr_index | `rolling_volatility(x, 252, 252)` (log returns, ddof 1) | `Volatility` |
| `pct_above_ma_200` | close | `pct_above_ma(x, 200)` | `Trend.pct_above_ma` |
| `ma_slope_200_20` | close | `ma_log_slope(x, 200, 20, 252)` | `Trend.ma_slope` |
| `max_dd_756` | tr_index | `max_drawdown_at(x, 756, at)` | `Drawdown` |

## Files
- Create:
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/signals.py`
  - `packages/alpha_nodes/tests/evaluation/test_signals.py`
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/kernels/returns.py` (`rolling_skip_return`)
  - `packages/alpha_nodes/src/alpha_nodes/kernels/rolling.py` (`pct_above_ma`, `ma_log_slope`)
  - `packages/alpha_nodes/src/alpha_nodes/kernels/risk.py` (`rolling_volatility`, `max_drawdown_at`)
  - `packages/alpha_nodes/src/alpha_nodes/kernels/__init__.py` (exports)
  - `packages/alpha_nodes/tests/test_kernels_returns.py`, `test_kernels_rolling.py`, `test_kernels_risk.py`

## Interfaces
Consumes: `PricePanel`, `SignalName`, `LabSpec.bar_tolerance_days` (contracts task); existing kernels `skip_return`, `sma`, `linreg_slope`, `log_returns`, `realised_volatility`, `max_drawdown`; the calc nodes in `nodes/price_calcs.py` (read only, for the oracle tests).

Produces:
```python
# kernels (1-D finite input, length-n output with leading-NaN warm-up unless noted)
def rolling_skip_return(x: np.ndarray, lookback: int, skip: int) -> np.ndarray     # [t] = x[t-skip]/x[t-lookback]-1
def rolling_volatility(x: np.ndarray, window: int, periods_per_year: int = BARS_PER_YEAR) -> np.ndarray
    # [t] = realised_volatility(log_returns(x[t-window : t+1]), periods_per_year)
def pct_above_ma(x: np.ndarray, window: int) -> np.ndarray                         # x / sma(x, window) - 1
def ma_log_slope(x: np.ndarray, ma_window: int, slope_window: int,
                 periods_per_year: int = BARS_PER_YEAR) -> np.ndarray
    # [t] = linreg_slope(log(sma(x, ma_window)), slope_window)[t] * periods_per_year (as Trend)
def max_drawdown_at(x: np.ndarray, window: int, at: np.ndarray) -> np.ndarray
    # (len(at),): max_drawdown(x[i-window+1 : i+1]) for each index i; nan when i < window - 1

# evaluation/signals.py
class SignalDef(BaseModel):        # frozen
    name: SignalName; input: Literal["tr_index", "close"]; bars_needed: int; description: str
SIGNALS: dict[SignalName, SignalDef]
def sample_positions(bar_dates: pd.DatetimeIndex, formation: pd.DatetimeIndex,
                     tolerance_days: int) -> np.ndarray
    # (len(formation),) int: position of the last bar on or before each date, -1 when none within tolerance
def compute_signal(name: SignalName, panel: PricePanel, tolerance_days: int) -> pd.DataFrame
    # index panel.formation, columns panel.tr.columns; NaN = absent
def sample_levels(panel: PricePanel, tolerance_days: int) -> pd.DataFrame
    # tr_index sampled the same way (formation x symbols): the levels forward returns are computed from
```

## Steps
- [ ] Write the failing tests:
  - kernels: `test_rolling_skip_return_matches_scalar` (every t equals `skip_return(x[:t+1], lookback, skip)`; warm-up NaN), `test_rolling_skip_return_skip_zero`, `test_rolling_volatility_matches_volatility_node_maths`, `test_pct_above_ma_hand_values`, `test_ma_log_slope_matches_trend_maths` (at several t: equals the `Trend` node's computation on the trailing `ma_window + slope_window - 1` closes), `test_max_drawdown_at_matches_max_drawdown`, plus too-short and non-finite cases for each
  - signals: `test_signal_table_complete` (`SIGNALS` keys == `SignalName` args), `test_sample_positions_tolerance` (a bar 8 days before with tolerance 7 -> -1; exactly 7 -> found), `test_compute_signal_late_listing_absent_until_full_window` (toy panel: the late symbol is NaN until it has `bars_needed` bars), `test_compute_signal_gap_symbol_absent_in_gap`, `test_sample_levels_uses_same_rule`, `test_compute_signal_mom_12_1_equals_momentum_node` (for two symbols and two formation dates, equals running the `Momentum` node maths on the slice)
- [ ] Run the new tests. Expected: FAIL.
- [ ] Implement. Loop over symbols (columns), never over dates.
- [ ] Run `uv run pytest -q`, `uv run ruff check`, `uv run pyright`. Expected: PASS.
- [ ] Commit: `feat(alpha_nodes): lab signals and rolling price kernels (TASK-<n>)`.

Out of scope: forward returns and metrics; changing any calc node or `price_behaviour` (research task 2, the trend basis, is later); a combined lens score (that needs the lens path: M12).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Kernels rolling_skip_return, rolling_volatility, pct_above_ma, ma_log_slope and max_drawdown_at exist and equal the calc nodes' maths on the trailing slice at every tested bar
- [x] #2 evaluation.signals defines all seven SignalName entries in SIGNALS, with compute_signal, sample_levels and sample_positions as in Interfaces
- [x] #3 A signal is absent until the symbol has its full window, in gaps longer than bar_tolerance_days, and before listing
- [x] #4 compute_signal loops over symbols, never over dates; no calc node or lens changes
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
Worker: dispatch ctx_7135909f50b7, worktree task-131

round 1 sent: 1 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: rolling price kernels (rolling_skip_return, rolling_volatility, pct_above_ma, ma_log_slope, max_drawdown_at) and the lab signal table (7 SIGNALS, compute_signal, sample_positions, sample_levels) in evaluation/signals.py. Commits 20bb1a8, a5ec929. All ACs met per worker; worker reports pytest -m '' 2090 passed, ruff and pyright clean; reviewer reran test_signals.py (20 passed).

Rounds: 2. Round 1: bars_needed only tested for one signal and windows duplicated as literals; fixed with a test parametrized over all SignalName values and shared window constants. Round 2: NO FINDINGS.

Rulings reviewed: private _windows import from kernels/rolling.py in kernels/risk.py (accepted, same package); rolling_volatility requires window >= 2 (accepted); bars_needed 253/127/22/253/200/219/756 verified correct; max_drawdown_at raises ValueError on bad 'at' (accepted); design docs unchanged (design/finance/evaluation.md already covers it).

Incident: the worker accidentally swept a repo-wide ruff format into its first commit and undid it; the reviewer confirmed the diff touches only the 9 task files. A worker command that would have run rmdir on the workspaces parent and git reset --hard was denied by the coordinator.

Open points: none.

Landed d8ddea9..d8ddea9 on main
<!-- SECTION:FINAL_SUMMARY:END -->
