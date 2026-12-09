---
id: TASK-140
title: Signal lab on a broad US screen (top 1000 by market cap)
status: In Progress
assignee: []
created_date: '2026-12-08T12:25:14Z'
updated_date: '2026-12-09T02:37:39Z'
labels:
  - finance
  - signal-lab
milestone: m-9
dependencies:
  - TASK-139
type: feature
ordinal: 136000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The M9 US leg is the spike's 99 hand-picked large caps (pinned `symbols` in `runs/m9_lab.yaml`). That is a tiny, survivor-only set, so the post-2009 US zero for momentum may partly come from its size. This task runs the lab on a broad US screen of current listings: follow-up 3 in documentation/research/signal-lab-momentum.md section 7 (TASK-136). It is still survivorship-biased. Measuring that bias is TASK-145 (research), not this task.

**Decision (user, 2026-12-08):** a broad US screen of the top 1000 US listings by market cap, kept beside the pinned 99 (which stay for the spike cross-check). Config and a real run only, no lab code change, unless the screen can't express it. If it can't, `ask` before adding code.

**Design rules:**
- New config `runs/lab_us_broad.yaml` (don't edit `runs/m9_lab.yaml`). Same lab settings as the M9 config: signals, horizons, rankings, history and formation start, periods, quantiles, `min_names`. One market `US_broad`:
  - `calendar_mic: XNYS`
  - `population`: countries `[US]`, `broker: ig_uk_share_dealing` (restricts the screen to venues), `min_mcap_usd: 3.0e8`, `min_adv_usd: 1.0e6`
  - `top_n_by_mcap: 1000`
  - cost 10/10 bps, as for US in `runs/m9_lab.yaml`
  - header comments as in the M9 configs: command, expected fetch time, the survivorship note
- If the screen's listings fetch or the price fetch would take more than about 90 minutes at the yfinance rate limit, `ask` before starting. Report the actual fetch time.
- Results go in a new note `documentation/research/signal-lab-us-broad.md`. Use the same shape as signal-lab-momentum.md sections 1 to 3 (header with commands, config, report paths; universe and coverage; a table for `mom_12_1`), plus:
  - one table with every signal's 3m and 12m IC and spread (NW t) per period, side by side with the pinned-99 numbers from TASK-136
  - a short "what changed" list
  - limits: survivorship, renamed tickers, late starts
  Facts only. No scoring decisions. Leave `vol_252` out of the config: volatility is a risk input, not a return signal (finance.md, Evaluation; user, 2026-12-08).

**Running on the shared store:** `ask` the coordinator for the store turn before the first live run (other workers may be reading the same DuckDB file; DuckDB allows one writer and no readers alongside it). Tell the coordinator when you're done. Then rerun with `--offline` and confirm the rows are identical.

## Files
- Create: `runs/lab_us_broad.yaml`, `documentation/research/signal-lab-us-broad.md`
- Modify: `documentation/design/finance.md` (Signal lab, "Running it": one sentence naming the US broad config)

## Steps
- [ ] Write the config. TASK-139's `test_lab_configs_load` (test_report.py) covers every `runs/*lab*.yaml`; run it.
- [ ] Ask for the store turn. Run `uv run alpha-nodes lab runs/lab_us_broad.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph`, then the same with `--offline`.
- [ ] Write the note, and the finance.md sentence.
- [ ] Run `uv run pytest -m ""`, `uv run ruff check`, `uv run pyright`.
- [ ] Commit: `docs(research): signal lab on a broad US screen (TASK-140)`.
- [ ] `worker_done` with the test output, the fetch and run times, and the note's "what changed" list.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 runs/lab_us_broad.yaml screens the top 1000 US listings by market cap and loads
- [ ] #2 The lab ran online then offline on the shared store with identical rows
- [ ] #3 documentation/research/signal-lab-us-broad.md compares every configured signal with the pinned 99 and states the limits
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
Worker: dispatch ctx_f48ade9945fb, worktree task-140

round 1 sent: 6 findings
<!-- SECTION:NOTES:END -->
