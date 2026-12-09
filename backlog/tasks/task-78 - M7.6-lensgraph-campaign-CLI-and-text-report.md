---
id: TASK-78
title: M7.6 lensgraph campaign CLI and text report
status: Done
assignee: []
created_date: '2026-11-30T09:05:33Z'
updated_date: '2026-12-05T08:32:23Z'
labels:
  - core
milestone: m-6
dependencies:
  - TASK-77
references:
  - documentation/design/core/campaigns.md
type: feature
ordinal: 78000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The `lensgraph campaign` CLI and the campaign text report: per-batch progress lines, the per-stratum table, the shortfall report and the stop reason, plus `campaign.json`. Each batch's final-stage and review runs keep their normal run-view report. A campaign page in the UI and the live view stay parked (user, 2026-11-30). After M7.5 (TASK-77). Spec: `documentation/design/core/campaigns.md`, Campaigns; Reporting.

## Files
- Create: `packages/lensgraph/src/lensgraph/campaign/report.py`
- Modify: `packages/lensgraph/src/lensgraph/cli.py` (`campaign` and `campaign-report` commands), `documentation/design/core/campaigns.md` (Campaigns: output and CLI)
- Test: `packages/lensgraph/tests/test_campaign_cli.py`, `packages/lensgraph/tests/test_campaign_report.py`

## Interfaces
Consumes (M7.5): `acampaign`, `BatchProgress`, `CampaignResult`, `CampaignConfig`, index campaign methods. Earlier: the cli.py helpers (`_STORE`, `_store_root`, `_load_wiring`-style loading, `_write_report`, `EXIT_*`), `load_object`, `default_campaign_registry`.

Produces:
```python
# campaign/report.py
def progress_line(p: BatchProgress) -> str
    # "batch 3: drew 20 (Energy 4, Industrials 6, ...) | accepted 17/50 | evaluated 60/400 | cost $1.20/$20.00"
def render_campaign_text(result: CampaignResult) -> str
    # header (campaign id, snapshot hash, stop reason, evaluated, cost); a fixed-width per-stratum table
    # (target, available, drawn, rejected per stage, rejected by review, accepted, pass rate);
    # "Shortfall" section (stratum, accepted/target, reason) or "Quotas met"; review rejections with reasons
def write_campaign_json(result: CampaignResult, out_dir: Path) -> Path    # <out_dir>/campaign.json
# cli.py
# lensgraph campaign CONFIG [--store DIR] [--profile NAME] [--offline] [--no-report] [--path DIR]...
# lensgraph campaign-report CAMPAIGN_ID [--store DIR]   # re-renders the text from the stored result blob
```
Semantics:
- `campaign` loads `CampaignConfig` and the registries (`campaign_registry` ref, or the default), then runs `acampaign` with `on_batch` printing `progress_line`.
- At the end it prints `render_campaign_text` and writes `<store>/campaigns/<campaign_id>/campaign.json`.
- With reports enabled and no `--no-report`, it writes run-view reports for each batch's last-stage and review runs only (not the gate stages) and prints their paths.
- `--offline` and `--profile` act as in `lensgraph run` (reuse the helpers; DRY, no copy-paste).
- Exit 0 on any stop reason, including a shortfall: a shortfall is a result, not an error. `RunAborted` exits with `EXIT_ABORTED` after printing what finished. A config error is a `CliError`.

## Steps
- [ ] Write the failing tests:
  - `test_progress_line_format`
  - `test_render_campaign_text_quotas_met` and `test_render_campaign_text_shortfall_lists_strata_and_reasons`
  - `test_render_lists_review_rejections`
  - `test_campaign_cli_toy_end_to_end` (CliRunner; toy campaign config; exit 0; progress lines; campaign.json parses back into CampaignResult)
  - `test_campaign_report_command_rerenders`
  - `test_campaign_cli_bad_policy_name_is_cli_error`
- [ ] Run the new tests. Expected: FAIL.
- [ ] Implement.
- [ ] Run `uv run pytest -q`, ruff, pyright. Expected: PASS.
- [ ] Commit: `feat(lensgraph): campaign CLI and text report (TASK-78)`.

Out of scope: a campaign page in the React run view, live events (TASK-23), and HTML campaign reports.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 lensgraph campaign prints per-batch progress, the per-stratum table, shortfall and stop reason, and writes campaign.json
- [x] #2 Run-view reports are written for each batch's last-stage and review runs only
- [x] #3 A shortfall exits 0; an abort exits EXIT_ABORTED; config errors are CliErrors
- [x] #4 lensgraph campaign-report re-renders a stored campaign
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
Worker: dispatch ctx_fad625a2e82c, worktree task-78

round 2 sent (user request): 2 findings (base 1c11175)

round 2 (user request) resolved: one-based batch in progress lines, duplicate campaign id line dropped, design/core/campaigns.md updated; verdict approve after 2 rounds
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Review summary (coordinator), 2 rounds, verdict: approve.

Round 2 (user request, fixed): progress lines are one-based ("batch 1" first); the duplicate "campaign id:" line is gone; design/core/campaigns.md updated.

Worker summary: `lensgraph campaign` and `lensgraph campaign-report` added; campaign/report.py provides progress_line, render_campaign_text (header, fixed-width stratum table with one rejection column per stage seen, Shortfall or Quotas met, review rejections) and write_campaign_json. run and campaign share _read_yaml_config and _wiring_overrides for --profile/--offline. design/core/campaigns.md gained Campaigns: Output and CLI. Commit 1c11175; pytest 1534 passed, ruff and pyright clean.

Open points / rulings for the human:
- Reported runs are taken from CampaignResult.decisions (stage[last] and review run_ids), since the index has no stage listing. Reports go to report.out_dir/<run_id> or <store>/reports/<run_id>.
- On RunAborted the CLI prints the aborted run's node status lines and exits 3; it cannot print the campaign id because acampaign only re-raises RunAborted.

Landed d511025..d511025 on main
<!-- SECTION:FINAL_SUMMARY:END -->
