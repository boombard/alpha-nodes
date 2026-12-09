---
id: TASK-142
title: 'GB cost study: does any momentum spread survive stamp duty?'
status: Done
assignee: []
created_date: '2026-12-08T12:25:15Z'
updated_date: '2026-12-09T02:37:14Z'
labels:
  - finance
  - signal-lab
milestone: m-9
dependencies:
  - TASK-139
type: feature
ordinal: 138000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
In the M9 lab, GB costs (60 bps on buys: 50 bps stamp duty plus spread; 10 bps on sells) decide whether any GB momentum spread survives. Only the 12m post-2009 spread does (signal-lab-momentum.md section 5, item 4). The user's portfolio is long-only. A holding band cuts turnover: a name enters at the top quartile and stays while it is still in the upper half. That lowers the stamp duty paid. This task adds the band to the lab, for every market, and runs the GB study. Follow-up 6 in signal-lab-momentum.md section 7 (TASK-136).

**Decision (user, 2026-12-08):** an optional lab feature, not a one-off script.

**Design rules (design/finance/evaluation.md, Signal lab conventions, gets a *Band* bullet):**
- `BandSpec(exit_pct: float = 0.5)`. Entry is the top bucket: `pct >= (q - 1) / q`, the same rule as `bucket_of`. `exit_pct` must be in `(0, (q - 1) / q)`. `LabSpec.band: BandSpec | None = None`; None means no banded metrics, and existing output is unchanged.
- **Membership** (kernel, 2-D like the other cross-section kernels, NaN = absent). At row `t`, a name is a member if its pct is present and either `pct >= entry`, or it was a member at `t - step` and `pct >= exit`. Rows `t < step` use the entry rule only. `step` is the horizon `h` (rebalanced every `h` months, like the existing turnover, which compares with `t - h`). So each of the `h` interleaved chains is its own portfolio.
- **Banded excess** per date: equal-weight mean forward return of the members, minus the cross-section mean (`present_mean`). Absent when there are fewer than `min_names` names or no members. Inference: `tstats(series, h)`, as for the other series.
- **Turnover**:
  - buys: the share of members at `t` not members at `t - h`, over the member count at `t`
  - sells: the share of members at `t - h` not members at `t`, over the member count at `t - h`
  - a name absent at `t` that was a member counts as sold
- **Net** = mean banded excess − (mean buys × `buy_bps` + mean sells × `sell_bps`) / 1e4. Buys and sells are costed separately, because stamp duty is buy-only.
- `MetricRow` gains three fields, all None when `band` is None:
  - `banded_excess: TStats | None = None`
  - `banded_buy_turnover: float | None = None`
  - `banded_excess_net: float | None = None`
- Text report: when `spec.band` is set, the signal table gains `banded % (NW t)`, `banded net %` and `banded buys` after `turnover`. Without a band the table is unchanged; a test pins that.
- Speed: `scripts/lab_bench.py` must stay under budget with a band set. Report the timing; no new suite test.

**The GB study:**
- New config `runs/lab_gb_costs.yaml`: GB as in `runs/m9_lab.yaml`, with signals `mom_12_1`, `mom_6_1`, `pct_above_ma_200`, `ma_slope_200_20`, horizons `[3, 6, 12]`, `band: {exit_pct: 0.5}`.
- Run it `--offline` on the shared store (GB is fully stored; offline only reads). For sensitivity, run a second time from an uncommitted scratch copy with `exit_pct: 0.25`.
- Results go in a new note `documentation/research/signal-lab-gb-costs.md`:
  - header: date, commands, config, report paths
  - per signal, horizon and period: top excess gross and net, banded excess gross and net (NW t), and top vs banded buy turnover
  - the cost at which each net excess reaches zero
  - a verdict: does any long-only GB variant survive stamp duty, and at which horizon and band
  - limits, including that AIM shares have no stamp duty but the lab can't tell AIM from Main Market names; say how large that effect could be, as an open question, without guessing a number

**Store turn:** before any lab run on the shared store, `ask` the coordinator for the store turn, even for `--offline` runs. DuckDB allows one writer and no readers alongside it, and other workers may be fetching into the same file. Tell the coordinator when you're done.

## Interfaces
- `alpha_nodes.kernels.cross_section`:
  - `banded_members(pct: np.ndarray, quantiles: int, exit_pct: float, step: int) -> np.ndarray` (bool, `(T, N)`)
  - `member_mean(members: np.ndarray, fwd: np.ndarray, min_n: int = 20) -> np.ndarray` (`(T,)`)
  - `member_turnover(members: np.ndarray, lag: int) -> tuple[np.ndarray, np.ndarray]` (buys, sells; `(T,)` each, NaN when undefined)
- `evaluation/models.py`: `BandSpec`, `LabSpec.band`, and the three `MetricRow` fields above.

## Files
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/kernels/cross_section.py`, `packages/alpha_nodes/src/alpha_nodes/kernels/__init__.py` (exports, if the package exports these kernels)
  - `packages/alpha_nodes/tests/test_kernels_cross_section.py`
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/models.py`
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/metrics.py`
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/report.py` (`_signal_table` columns only)
  - `packages/alpha_nodes/tests/evaluation/test_models.py`, `packages/alpha_nodes/tests/evaluation/test_metrics.py`, `packages/alpha_nodes/tests/evaluation/test_report.py`
  - `scripts/lab_bench.py` (an option to set a band)
  - `documentation/design/finance/evaluation.md` (Signal lab conventions: *Band* bullet; the report columns)
- Create: `runs/lab_gb_costs.yaml`, `documentation/research/signal-lab-gb-costs.md`

## Steps
- [ ] Write the failing kernel tests:
  - `test_banded_members_enters_at_top_bucket`
  - `test_banded_members_holds_above_exit`
  - `test_banded_members_drops_below_exit`
  - `test_banded_members_chains_are_independent` (step 3: rows 0, 3, 6 never see rows 1, 4, 7)
  - `test_banded_members_absent_is_not_member`
  - `test_member_mean_min_n`
  - `test_member_turnover_buys_and_sells`
  - `test_band_exit_at_entry_equals_top_bucket` (`exit_pct` just under entry gives the top bucket's members and turnover)
  - input validation (bad `exit_pct`, `step`)
- [ ] Implement the kernels (vectorised over assets; looping over dates is fine, since the state depends on `t - step`).
- [ ] Write the failing model, metrics and report tests: `BandSpec` validation against `quantiles`; band None leaves rows and report unchanged; banded net uses `buy_bps` and `sell_bps` separately (an asymmetric-cost toy case); the report shows the band columns only with a band.
- [ ] Implement the model, metrics and report changes; add the band option to `lab_bench.py` and record its timing.
- [ ] Write the config. TASK-139's `test_lab_configs_load` covers it. Run the study (`--offline`, exit 0.5 and the 0.25 scratch variant). Write the note and the design/finance/evaluation.md bullet.
- [ ] Run `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.
- [ ] Commit: `feat(alpha_nodes): holding band in the signal lab, GB stamp-duty study (TASK-142)`.
- [ ] `worker_done` with the test output, the bench timing and the note's verdict.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Kernels banded_members, member_mean and member_turnover exist with their own tests, including independent chains and the exit-at-entry equivalence
- [x] #2 LabSpec.band (BandSpec) adds banded excess (NW t), banded buy turnover and banded net to MetricRow; without a band rows and report are unchanged
- [x] #3 Banded net charges buy_bps on buys and sell_bps on sells separately
- [x] #4 lab_bench.py with a band stays within the speed budget
- [x] #5 documentation/research/signal-lab-gb-costs.md answers whether any long-only GB variant survives stamp duty, with break-even costs and the AIM caveat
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
Worker: dispatch ctx_ca521a4735a5, worktree task-142

round 1 sent: 5 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
## TASK-142 review summary

**Worker summary.** Adds an optional holding band to the signal lab:
- `BandSpec(exit_pct)` on `LabSpec.band`. With no band set, the output is unchanged.
- Kernels `banded_members`, `member_mean` and `member_turnover`.
- Banded excess, buys and sells, each costed separately for buys and sells.
- Report columns for the band, and a `lab_bench --band` option.

It also runs a GB stamp-duty study: `runs/lab_gb_costs.yaml`, written up in `documentation/research/signal-lab-gb-costs.md`. The bench with the band: 500 symbols in 2.05 s, 3000 symbols in 13.62 s (budgets 15 s and 30 s).

Last checks: pytest -m "" 2207 passed, ruff clean, pyright 0 errors.

**Verdict.**
- A long-only top quartile at 12m, post-2009, survives stamp duty for all four signals. Net it earns 2.7 to 3.3% a year, with gross NW t 2.1 to 3.2. The break-even round trip is 440 to 530 bps, against 70 assumed.
- The band does not help. It cuts buys from 0.72 to 0.49, but gross excess falls by more: banded net is 1.7 to 2.3% at exit 0.5, and 0.0 to 0.7% at exit 0.25.
- 3m and 6m are weaker, and nothing pre-2009 is robust.

**Rounds.** 2.
- Round 1: 5 findings.
  - The defined mask now comes from the banded excess, with a regression test.
  - The `min_n` count difference is documented.
  - Buys and sells are averaged over the same dates.
  - `BandSpec` is exported.
  - The note's wording is fixed.
- The offline rerun gave identical numbers, which the reviewer checked against the JSON.
- Round 2: no findings.

**Open points**
- Excess is measured against the free equal-weight cross-section mean, not an investable benchmark.
- Survivorship bias applies: today's listings. Per TASK-145, the top bucket is overstated where names were picked for later success.
- The AIM stamp-duty exemption is an open question, not sized.
- The 0.25-exit config was a scratch copy outside the repo; only the 0.5 config is committed.
- The break-even banded buy cost is derived from the reported net; it is not stored in `MetricRow`.

Landed 6dade7d..6dade7d on main
<!-- SECTION:FINAL_SUMMARY:END -->
