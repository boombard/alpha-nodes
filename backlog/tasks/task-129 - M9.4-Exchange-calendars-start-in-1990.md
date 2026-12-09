---
id: TASK-129
title: M9.4 Exchange calendars start in 1990
status: Done
assignee: []
created_date: '2026-12-08T04:49:46Z'
updated_date: '2026-12-08T05:03:13Z'
labels:
  - finance
milestone: m-9
dependencies:
  - TASK-127
references:
  - documentation/design/finance/providers.md
type: feature
ordinal: 125000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The source store cannot serve price history before 2006-12-08: `alpha_nodes.markets._calendar` builds each exchange calendar with `exchange_calendars`' default 20-year window, so `sessions()` raises `DateOutOfBounds` for earlier dates (finding 1 of the M9 spike, documentation/research/library-evaluation-signal-lab.md, section 5; the spike patched it in `spikes/m9-signal-lab/fetch.py`). The lab needs history from the early 1990s. Fix it once, for every MIC.

**Design rules (TASK-127 planning):**
- A pinned `CALENDAR_START = date(1990, 1, 2)`: every calendar is built with `start=max(CALENDAR_START, the calendar's own lower bound)`. 1990 gives the 12-month warm-up before a 1995 formation start with room to spare; earlier dates are not needed (Yahoo history rarely goes further).
- `sessions(mic, start, end)` clamps `start`/`end` to the calendar's first and last session instead of raising (an empty list when the range lies wholly outside). `is_session` already returns False out of range.
- Nothing else changes: `settled_through`, `session_close` and the yfinance provider's truncation check keep their behaviour.

## Files
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/markets.py`: `CALENDAR_START`, the `_calendar` start, `sessions` clamping
  - `documentation/design/finance/providers.md`: Prices and point-in-time (one bullet: calendars start in 1990)
- Test: `packages/alpha_nodes/tests/test_markets.py`

## Interfaces
Consumes: `exchange_calendars.get_calendar(name, start=...)`.

Produces:
```python
# markets.py
CALENDAR_START: date = date(1990, 1, 2)   # first date any calendar covers (or the calendar's own bound, if later)
def sessions(mic: str, start: date, end: date) -> list[date]   # now clamps to the calendar's range; never raises DateOutOfBounds
```

## Steps
- [ ] Write the failing tests in `test_markets.py`:
  - `test_calendars_reach_1990` (parametrised over `MICS`: `sessions(mic, date(1995,1,1), date(1995,1,31))` is non-empty; first session of XNYS is 1990-01-02)
  - `test_sessions_clamps_before_first_session` (`sessions("XNYS", date(1980,1,1), date(1990,1,5))` starts at 1990-01-02)
  - `test_sessions_wholly_out_of_range_is_empty`
  - `test_settled_through_unchanged` (an existing expectation still holds, i.e. no regression from the longer calendar)
- [ ] Run `uv run pytest packages/alpha_nodes/tests/test_markets.py -q`. Expected: FAIL.
- [ ] Implement. If a calendar's own lower bound is after 1990, record that MIC and its bound in the design/finance/providers.md bullet.
- [ ] Measure the import/first-use cost of building all calendars (before vs after, one line in the commit message); it must stay under one second in total on this machine.
- [ ] Run `uv run pytest -q`, `uv run ruff check`, `uv run pyright`. Expected: PASS.
- [ ] Commit: `fix(alpha_nodes): exchange calendars start in 1990 (TASK-<n>)`.

Out of scope: the panel loader and the "no bars" / renamed-ticker findings (the panel-loader task); the spike's own patch (deleted with the spike at the demo gate).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Every calendar in markets.MICS serves sessions from 1990-01-02 (or its own later bound, recorded in design/finance/providers.md)
- [x] #2 sessions() clamps to the calendar range and never raises DateOutOfBounds
- [x] #3 settled_through and the yfinance provider behave as before; design/finance/providers.md Prices and point-in-time states the calendar start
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
Worker: dispatch ctx_dc53aa8e99e5, worktree task-129

force-started despite m-8 wait (TASK-118 open), user approved 2026-12-08; no file overlap with TASK-118
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Worker summary: exchange calendars now start in 1990 (CALENDAR_START); `sessions` clamps requests before the first session and returns empty for wholly out-of-range windows; settled_through unchanged. design/finance/providers.md Prices and point-in-time gained a bullet. One commit (fe74d60). pytest 2006 passed, ruff and pyright clean.

Rounds: 1. Verdict: NO FINDINGS from review.

Open points:
- Ruling (a): no MIC has its own lower bound (bound_min() is None for all), so `_calendar` builds with start=CALENDAR_START directly, not max(CALENDAR_START, bound). A future calendar with a later bound would need that max.
- Ruling (b): building all calendars costs 0.528s (was 0.515s).
- Branch is 4 commits behind main (backlog commits only); rebase on land.

Landed 8055e8e..8055e8e on main
<!-- SECTION:FINAL_SUMMARY:END -->
