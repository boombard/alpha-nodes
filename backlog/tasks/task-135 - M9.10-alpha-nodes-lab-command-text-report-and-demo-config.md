---
id: TASK-135
title: M9.10 alpha-nodes lab command, text report and demo config
status: Done
assignee: []
created_date: '2026-12-08T04:50:12Z'
updated_date: '2026-12-08T10:01:58Z'
labels:
  - finance
  - cli
milestone: m-9
dependencies:
  - TASK-134
references:
  - documentation/design/finance/evaluation.md
type: feature
ordinal: 131000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
`alpha-nodes lab CONFIG`: one command from a YAML file to a printed text report and a saved `LabReport` JSON, plus the demo run config. This is the M9 demo gate's entry point (milestone m-9: "from one CLI command"). Conventions: design/finance/evaluation.md, Evaluation, "Signal lab"; the CLI's existing store handling (`lensgraph.cli.store_root`, `load_env`).

**Design rules (TASK-127 planning):**
- Config file shape: a `sources:` block (`SourcesConfig`, as the run YAMLs) and a `lab:` block (`LabSpec`); nothing else (unknown top-level keys raise).
- Store root: `--store`, else `LENSGRAPH_STORE_ROOT`, else `.lensgraph` (`store_root`), the same store the app uses, so prices fetched by campaigns are reused. `--offline` never calls a provider.
- Output: the text report on stdout; the JSON to `--out PATH`, default `<store>/lab/<config stem>-<created_at as YYYYmmddTHHMMSSZ>.json`. The path is printed last.
- Text report sections: header (date, config, markets); per market: coverage (members, with prices, exclusions by reason with counts, late starts, suspect bars, notes), then one table per signal with rows ranking x horizon x period and columns `names`, `IC` (mean and NW t), `t naive`, `lag`, `spread %` (mean and NW t), `top excess %` (gross, net), `turnover`; then timings; then notes. Percentages per horizon, two decimals; None prints as `-`.
- `runs/m9_lab.yaml`: the demo config: markets GB (`listing_screen` GB, `min_mcap_usd` 3e8, `min_adv_usd` 1e6), DE (`listing_screen` DE, same thresholds), US (pinned: the spike's 99 large caps from `spikes/m9-signal-lab/universe.py`, copied as a list, for the cross-check against the spike); signals all seven; horizons 1, 3, 6, 12; rankings market and sector; `history_start` 1993-06-01, `formation_start` 1995-01-01; periods `pre_2009` (1995-01-01 to 2008-12-31) and `post_2009` (2009-01-01 to the end); costs as assumptions with a comment each: GB buy 60 / sell 10 bps (50 bps stamp duty plus spread), DE 15/15, US 10/10. A header comment states the command, the expected fetch time and that the universe is survivorship-biased.

## Files
- Create:
  - `packages/alpha_nodes/src/alpha_nodes/evaluation/report.py`
  - `packages/alpha_nodes/tests/evaluation/test_report.py`
  - `runs/m9_lab.yaml`
- Modify:
  - `packages/alpha_nodes/src/alpha_nodes/cli.py` (`lab` command; the module docstring lists it). Import the evaluation package inside the command function, so importing the CLI module does not pull the lab in for `serve`.
  - `packages/alpha_nodes/tests/test_cli.py`
  - `documentation/design/finance/evaluation.md` (Evaluation, Signal lab: a short "Running it" paragraph with the command)

## Interfaces
Consumes: `LabSpec`, `LabReport` (contracts); `run_lab` (runner task); `SourcesConfig`, `build_source_store`, `FileBlobStore`, `lensgraph.cli.store_root`, `load_env`.

Produces:
```python
# evaluation/report.py
class LabConfig(BaseModel):               # frozen, extra="forbid": the YAML file
    sources: SourcesConfig
    lab: LabSpec
def load_lab_config(path: Path) -> LabConfig
def render_text(report: LabReport) -> str
# cli.py
@main.command("lab")   # alpha-nodes lab CONFIG [--store PATH] [--out PATH] [--offline]; exit 0 on success
```

## Steps
- [ ] Write the failing tests:
  - `test_load_lab_config_rejects_unknown_key`
  - `test_m9_lab_yaml_loads` (`runs/m9_lab.yaml` parses into `LabConfig`; 3 markets; US has 99 symbols)
  - `test_render_text_sections` (a hand-built `LabReport`: coverage, a table per signal, timings and the survivorship note appear; None prints `-`)
  - `test_render_text_numbers` (an IC of 0.0309 with t 1.95 renders as `0.031 (1.95)`; a spread of 0.00842 as `0.84 (1.85)`)
  - `test_cli_lab_offline_on_fake_store` (CliRunner on a store pre-filled through the fake feed, `--offline`: exit 0, JSON written where `--out` says and loads as `LabReport`, stdout ends with its path)
  - `test_cli_import_does_not_load_evaluation` (subprocess: `import alpha_nodes.cli`; `alpha_nodes.evaluation` not in `sys.modules`)
- [ ] Run the new tests. Expected: FAIL.
- [ ] Implement. Update design/finance/evaluation.md.
- [ ] Run `uv run pytest -q`, `uv run ruff check`, `uv run pyright`. Expected: PASS.
- [ ] Commit: `feat(alpha_nodes): alpha-nodes lab command and text report (TASK-<n>)`.

Out of scope: running the demo against Yahoo (next task); HTML or charts; showing lab reports in the app.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 alpha-nodes lab CONFIG [--store] [--out] [--offline] prints the text report and writes the LabReport JSON, printing its path last
- [x] #2 The lab YAML (sources + lab blocks) rejects unknown keys; runs/m9_lab.yaml loads with GB, DE and the 99 pinned US symbols and commented cost assumptions
- [x] #3 render_text shows coverage, a table per signal, timings and notes; undefined values print as -
- [x] #4 Importing alpha_nodes.cli does not import alpha_nodes.evaluation; design/finance/evaluation.md says how to run the lab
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
Worker: dispatch ctx_d42cf115fe9a, worktree task-135

round 1 sent: 2 findings

round 3 sent (user feedback): venue screens GB:XLON, DE:XETR; previous head f56c88b
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
TASK-135 review summary

Worker summary: added the `alpha-nodes lab` command (cli.py), a text report renderer and lab-config loader (evaluation/report.py), the runs/m9_lab.yaml demo config (GB, DE, US with 99 symbols) and a "Running it" bullet in design/finance/evaluation.md Signal lab. All 4 ACs met with tests. Full suite 2127 passed; ruff and pyright clean.

Rounds: 2.
- Round 1: 2 findings. (1) cli.py docstring line over 100 chars; (2) the report header lacked the config name. Fixed by re-wrapping, and lab_command now prints "config: <path>" before the report (asserted in test_cli_lab_offline_on_fake_store).
- Round 2: both findings resolved. The delta is 4 lines.

- Round 3 (user feedback): GB and DE populations in runs/m9_lab.yaml set broker: ig_uk_share_dealing, so the screens are the venues GB:XLON and DE:XETR (already stored from M7/M8) instead of whole countries (DE ~77k quotes). test_m9_lab_yaml_loads asserts the venue entities. No code change. Full suite 2127 passed; ruff and pyright clean.

Verdict: approve.

Open points (worker rulings for the human):
- The broker filter also drops GB/DE listings that IG UK share dealing does not offer, so the lab universe is the investable IG universe, not the whole market.
- A live smoke run (60 pinned names) flagged 759 suspect GB bars against 0 for US; under investigation, outside this task.
- post_2009 period ends 2100-01-01, because PeriodSpec requires an end date. The YAML needs changing if PeriodSpec later gets an optional end.
- Top excess prints gross and net as two columns. Turnover prints as a 2-decimal fraction, not a percent.
- The US list is the spike's full _ALL (99 symbols), as the task says, and includes the NO_HISTORY symbols.
- Tests were written after the code, not TDD.

Landed 4fe2f60..4fe2f60 on main
<!-- SECTION:FINAL_SUMMARY:END -->
