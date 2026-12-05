---
id: TASK-87
title: 'Token-cheap unleash/converge: backlog_ops CLI and slimmer skills'
status: To Do
assignee: []
created_date: '2026-12-05T02:09:09Z'
labels:
  - tooling
dependencies: []
references:
  - documentation/workflow.md
type: feature
ordinal: 87000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Make `/backlog-unleash` and `/backlog-converge` cheap in tokens. One converge of two clean tasks used about 5% of the user's 5-hour budget (user, 2026-12-05). The cost comes from three things:
- two cold Haiku landing subagents (about 49k tokens each) re-deriving fixed git steps;
- about 20 separate coordinator tool calls, each re-sending the whole context;
- running converge at the end of a long unleash session.

Fix: put every mechanical step into one deterministic CLI, `scripts/backlog_ops.py`. Its output is compact, one line per item, so the model calls it and only judges what it reports. The skills then shrink to "run X, read the result, decide".

**Do this as the coordinator, directly on `main`, in a fresh session after `/clear`. Do not dispatch it.** It rewrites the coordinator's own skills, so a worker can't test them end to end. After landing, demonstrate it on the next real wave (`/backlog-unleash 78 86`).

## Plan
**Converge**
1. `land <n> --message-file F`: in the task's worktree, squash to one commit; check the tree is unchanged; `rebase main` (on conflict: `rebase --abort`, exit 2, print the conflicting files); run pytest, ruff and pyright once, but only if the rebase moved the branch; `merge --ff-only` from the main checkout; then `orca worktree rm` (never `--force`) and delete the branch. It replaces the Haiku landing subagent. The squash is built in, because skipping it slipped 6 times (memory: feedback-alpha-nodes-workflow).
2. `close <n> --landed A..B`: set Done, tick every AC and DoD, append "Landed A..B on main", commit `chore(backlog): TASK-<n> done`.
3. `discover [ids]`: one table with task, status, worktree, branch, ahead/behind, clean, subject check, and the dispatch from its notes. Also releases settled dispatches (`--release`).
4. The skill runs converge in a fresh session and drops the separate git re-verification, since `land` already checks that the sha it landed is the sha it checked.

**Unleash**
1. `ready [ids]`: ready set, in-flight count and free slots, dropped list (plan / already started / over cap / Files overlap with the lower-numbered task), milestone-gate flags, and each candidate's Files. It replaces the Haiku ready-set subagent.
2. `start <ids>`: write the specs (template from SKILL.md), `run-create`, `task-create` with deps mirrored, parallel `worker-start` (`--base-branch main --agent claude --model sonnet --keep-open --worktree new-child --name task-<n>`). For successful starts only, set In Progress with a "Worker: dispatch <id>, worktree task-<n>" note, and commit. Print one line per task: dispatch or `failedStage`.
3. `check <n>`: clean, commits ahead, `(TASK-<n>)` in every subject, files outside the task's Files list, then `diff --stat`, and the source paths vs test paths, with line counts. `--since <sha>` limits it to the delta of a fix round. It replaces the post-worker Haiku subagent.
4. `review-done <n> --summary-file F`, `note <n> TEXT`: one call per status change, each with its commit.
5. Skill text: inline the few Orca commands the coordinator uses (`send --body-file`, `reply`, `worker-read`, `worker-release`), so it no longer loads `orca skills get orchestration`. Review reads `git diff` of source paths only, plus test names (`def test_`), never full new files. worker.md: targeted tests while iterating, the full suite once at Finish, and a `worker_done` body under about 40 lines.

**Shared**
- Orca branch names are `boom/task-<n>`: resolve the branch from the worktree (`orca worktree list --json` / `git worktree list`), never assume it.
- The Files list is parsed from the task's `## Files` section (backticked paths, brace expansion `{a.py, b.py}`, trailing directories as prefixes).
- `BL` is `npx -y backlog.md@1.57.4`; `orca` comes from `PATH`. Both executables can be overridden by environment variable (`BACKLOG_OPS_BL`, `BACKLOG_OPS_ORCA`), so tests use fakes.
- Exit codes: 0 ok, 2 needs a decision (conflict, overlap, refusal), 1 error.

## Files
- Create: `scripts/backlog_ops.py` (click; pydantic models for task/worktree records, no dataclasses)
- Create: `scripts/tests/test_backlog_ops.py`, `scripts/tests/conftest.py` (temp git repos with a worktree; fake `BL`/`orca` executables that log their argv)
- Modify: `pyproject.toml` (`testpaths` += `scripts/tests`)
- Modify: `.claude/skills/backlog-unleash/SKILL.md`, `.claude/skills/backlog-unleash/worker.md`, `.claude/skills/backlog-converge/SKILL.md`
- Modify: `documentation/workflow.md` (Coordinator loop: the scripts; "start each skill in a fresh session")

## Steps
- [ ] Failing tests first (no network; fake orca/BL):
  - `test_files_list_parsing` (backticks, braces, directories)
  - `test_ready_drops_plan_started_overcap_overlap`, `test_ready_flags_milestone_gate`
  - `test_start_marks_only_successful_workers_in_progress`
  - `test_check_flags_subject_and_outside_files`, `test_check_since_limits_to_delta`
  - `test_land_squashes_rebases_and_fast_forwards` (tree unchanged by squash; checks skipped when 0 behind)
  - `test_land_conflict_aborts_and_exits_2`, `test_land_never_forces_worktree_removal`
  - `test_close_ticks_all_acs_and_dod_and_commits`
- [ ] Implement `scripts/backlog_ops.py` until green; ruff, pyright.
- [ ] Rewrite the two skills and worker.md around the commands; cut the parts the scripts now enforce. Target: each SKILL.md under about 60% of its current size.
- [ ] Update workflow.md.
- [ ] Commit: `feat(scripts): backlog_ops CLI for cheap unleash/converge (TASK-87)`.
- [ ] Dry-run: `uv run scripts/backlog_ops.py ready 78 86` and `discover` against the real repo (read-only).

Out of scope: changing review judgment (rounds, stubborn findings, escalation), worker model choice, Linear.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 backlog_ops.py provides ready, start, check, review-done, note, discover, land and close; each prints compact one-line-per-item output and uses exit 2 for a needed decision
- [ ] #2 land squashes, verifies the tree, rebases, runs checks only when the branch moved, fast-forwards and removes the worktree without --force; a conflict aborts the rebase and exits 2
- [ ] #3 No Haiku subagents remain in either skill; the coordinator no longer loads the orchestration guide; review reads source diffs and test names only
- [ ] #4 Both SKILL.md files are under about 60% of their current size and workflow.md says to start each skill in a fresh session
- [ ] #5 Tests use fake orca/BL executables and temp git repos; no network
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 `uv run pytest` passes (whole workspace)
- [ ] #2 `uv run ruff check` and `uv run pyright` are clean
- [ ] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [ ] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->
