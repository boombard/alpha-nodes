---
id: TASK-138
title: M9.12 Drop yfinance holiday filler bars; suspect reasons in lab coverage
status: Done
assignee: []
created_date: '2026-12-08T10:01:41Z'
updated_date: '2026-12-08T10:13:20Z'
labels:
  - finance
  - data-quality
milestone: m-9
dependencies:
  - TASK-135
references:
  - documentation/design/finance/providers.md
type: bug
ordinal: 134000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Yahoo fills some exchange holidays with fake bars. A live signal-lab smoke run (30 FTSE large caps, 2003 onwards) reported 759 suspect GB bars against 0 for 30 US names. An investigation on 2026-12-08 found:
- 726 `non_session_bar` bars: holiday filler before 2006, plus 2011-04-29 (royal wedding). 720 have zero volume and 657 are flat (open = high = low = close = previous close). Example: LLOY.L on 2003-04-18 and 2003-04-21 (Easter), volume 0, the previous day's prices.
- 31 `missing_sessions:1`: genuine Yahoo gaps (2012-05-28 missing on all 30 symbols; IMB.L 2024-06-10). These are correct flags.
- NWG.L 2009-01-19 (-66.6%, the RBS crash) flagged `split_like_jump`: a false positive. TSCO.L 2021-02-15 `dividend_yield_gt_25pct`: a real special dividend with a consolidation; the total-return index is right.
- No `jump_x100` (no GBp/GBP glitches), no stale bars, no rejected bars.
- The main store shows the same holiday pattern on `.DE` and `.VI` symbols (182 and 138 suspect bars), so it is not UK-only.

Impact today: a filler bar's total-return factor is 1, so returns are unchanged. The bars still add zero-return rows that shift bar-count lookbacks (21 and 252 bars) by 1-2 bars and dilute volatility, and the inflated suspect count reads as a data failure in the lab report. Investigation notes and scripts: scratchpad only (not kept); the facts above are the record.

**Design rules:**
- Provider quirks are handled in the adapter; contracts stay provider-neutral (design/finance/providers.md, Data quality: yfinance quirks; "Repair what's certain, flag what isn't").
- A **filler bar** is a bar on a non-session day (per `markets.is_session`) with zero or missing volume and open = high = low = close = the previous kept bar's close, and no dividend or split. The adapter drops it (it is not a bar) and records the drop. A non-session bar with volume, a price change, a dividend or a split stays and is still `non_session_bar` suspect.
- Recording a drop: dropped rows are not stored, so record them where the attempt or normalisation log already records adapter decisions. If no such place exists, keep it simple: the count of dropped filler bars goes in the attempt message, and the decision is stated in design/finance/providers.md. Ask the coordinator before adding a schema field.
- Bump `PRICES_NORMALISER_VERSION` so `renormalise` rewrites stored prices from the raw responses (no re-download).
- `split_like_jump` is a label only; leave it unless a simple, tested rule clearly removes the NWG-style false positive (a ratio match with no split column and a volume spike is a crash, not a split). If unsure, leave it and say so.
- Do not change `MISSING_SESSIONS_LIMIT`: the gaps it finds are real.
- Lab coverage: report suspect bars by reason (`PanelCoverage.suspect_reasons: dict[str, int]`, keeping `suspect_bars` as the total), and the text report prints the reasons with counts.

## Files
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/providers/yfinance/history.py` (filler drop in `normalise_prices`/`_price_checks`; `PRICES_NORMALISER_VERSION`)
  - `packages/alpha_nodes/tests/test_yf_history.py`
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/models.py` (`PanelCoverage.suspect_reasons`)
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/panel.py` (count reasons)
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/report.py` (print them)
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/synthetic.py` (empty reasons)
  - `packages/alpha_nodes/tests/evaluation/test_panel.py`, `packages/alpha_nodes/tests/evaluation/test_report.py`
  - `documentation/design/finance/providers.md` (Data quality: yfinance quirks table, a "holiday filler bars" row; Signal lab coverage bullet)

## Steps
- [ ] Write the failing tests: `test_holiday_filler_bar_dropped` (a flat zero-volume bar on an XLON holiday is not returned and is counted as dropped); `test_non_session_bar_with_volume_kept_suspect`; `test_non_session_bar_with_price_change_kept_suspect`; `test_filler_rule_needs_previous_close` (a holiday bar whose close differs from the previous close is kept); a renormalise test showing the version bump rewrites stored rows; `test_panel_counts_suspect_reasons`; `test_render_text_prints_suspect_reasons`.
- [ ] Implement the filler drop in the adapter and bump the normaliser version.
- [ ] Add `suspect_reasons` to `PanelCoverage`, count it in the panel loader, print it in the text report.
- [ ] Optional, only with a clear tested rule: the `split_like_jump` false positive.
- [ ] Update design/finance/providers.md.
- [ ] Run `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright` (full run: this touches stores and normalisation).
- [ ] Commit: `fix(alpha_nodes): drop yfinance holiday filler bars, suspect reasons in lab coverage (TASK-<n>)`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A flat, zero-volume bar on a non-session day equal to the previous close is dropped by the yfinance price adapter and the drop is recorded
- [x] #2 Non-session bars with volume, a price change, a dividend or a split are kept and stay suspect
- [x] #3 PRICES_NORMALISER_VERSION is bumped and renormalise rewrites stored prices without a re-download
- [x] #4 Lab coverage reports suspect bars by reason and the text report prints them
- [x] #5 design/finance/providers.md Data quality table has a holiday filler row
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
Worker: dispatch ctx_e551db08c7a7, worktree task-138

round 1 sent: 2 findings
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: the yfinance adapter drops holiday filler bars. A filler bar has no volume, OHLC flat at the previous kept close, and no corporate action. PRICES_NORMALISER_VERSION is now 3. Non-session bars that have volume, a price change or a corporate action are kept and marked suspect. The fetch attempt message records "dropped n holiday filler bars" through a shared helper, filler_bar_days. Lab coverage counts suspect reasons, and the text report prints them sorted with counts. design/finance/providers.md is updated.

Rounds: 2.
- Round 1: the AC #4 tests (panel and report suspect reasons) were missing even though the worker had reported them, and one docstring line ran too long.
- Round 2: both fixed. The reviewer read the new tests and judged they would fail without the panel and report change, but did not run that check. The worker reports both fail when panel.py and report.py are reverted to main. The worker's checks: pytest -m '' 2139 passed, ruff clean, pyright 0 errors.

Verdict: accepted.

Open points:
- Decided with the user, option (a): existing stores keep filler rows they already hold, because renormalise and fetches only append versions and settled coverage is never re-fetched. The demo DB needs those rows deleted, or a rebuild, before the TASK-136 demo gate. design/finance/providers.md documents this.
- providers/yfinance/provider.py is outside the Files list. The +8 lines are needed: it is the only place that builds the price-fetch attempt message.
- Worker rulings, judged sound in review:
  - a filler's previous close is the last kept positive close, padding rows included;
  - the filler scan runs twice per fetch, once in the provider and once in normalise;
  - the NWG split_like_jump false positive is left unchanged;
  - the test_panel suspect reasons are injected by monkeypatching feed.normalise, because the conftest is not in Files.

Landed ed53d83..ed53d83 on main
<!-- SECTION:FINAL_SUMMARY:END -->
