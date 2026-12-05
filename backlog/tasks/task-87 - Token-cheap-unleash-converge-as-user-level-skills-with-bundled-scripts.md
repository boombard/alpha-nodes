---
id: TASK-87
title: Token-cheap unleash/converge as user-level skills with bundled scripts
status: Done
assignee: []
created_date: '2026-12-05T02:09:09Z'
updated_date: '2026-12-05T08:34:25Z'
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
Make `/backlog-unleash` and `/backlog-converge` cheap in tokens, and move them out of this repo into user-level skills (user, 2026-12-05). One converge of two clean tasks used about 5% of the user's 5-hour budget. The cost comes from three things:
- two cold Haiku landing subagents (about 49k tokens each) re-deriving fixed git steps;
- about 20 separate coordinator tool calls, each re-sending the whole context;
- running converge at the end of a long unleash session.

Fix: put every mechanical step into deterministic scripts that live in the skills' own directories. Their output is compact, one line per item, so the model calls them and only judges what they report. The skills then shrink to "run X, read the result, decide".

**Do this as the coordinator, directly on `main`, in a fresh session after `/clear`. Do not dispatch it.** It rewrites the coordinator's own skills and writes outside the repo, so a worker can't do it. After landing, demonstrate it on the next real wave (`/backlog-unleash 78 86`).

## Layout (outside the repo)
- `~/.claude/skills/backlog-unleash/`: `SKILL.md`, `worker.md`, and `scripts/`:
  - `unleash_ops.py`
  - `backlog_common.py` (shared: config, BL/orca wrappers, Files parsing, worktree/branch resolution)
  - `tests/`
- `~/.claude/skills/backlog-converge/`: `SKILL.md` and `scripts/`:
  - `converge_ops.py`, which imports `backlog_common` from `../../backlog-unleash/scripts` (a documented sibling dependency: one copy of the shared code)
  - `tests/`
- The scripts are standalone [PEP 723](https://peps.python.org/pep-0723/) uv scripts (`# /// script` with `dependencies = ["click", "pydantic"]`, `requires-python = ">=3.12"`), run as `uv run <skill>/scripts/<x>.py ...` from the repo root. Tests run with `uv run --with pytest --with click --with pydantic pytest ~/.claude/skills/backlog-unleash/scripts/tests ~/.claude/skills/backlog-converge/scripts/tests`. They are not part of the repo's suite.
- Nothing alpha-nodes-specific remains in the skills. Repo settings come from `.claude/backlog-ops.toml` in the repo:
  - `bl` (`npx -y backlog.md@1.57.4`) and `base_branch` (`main`)
  - `checks` (`uv run pytest`, `uv run ruff check`, `uv run pyright`)
  - `read_first` (`CLAUDE.md`, `documentation/workflow.md`, `backlog/docs/doc-1 - Implementation-plan.md`)
  - `wip_cap` (3), `worker_agent` / `worker_model` (`claude` / `sonnet`), `squash_on_land` (true)
  - `commit_trailer` (the Co-Authored-By line)

  Missing file or key: a clear error naming it. No silent defaults for `checks` and `bl`.
- Then delete `.claude/skills/backlog-unleash/` and `.claude/skills/backlog-converge/` from the repo.
- Check that no other user-level skill has the same name. `orca-unleash*` and `orca-converge` exist and are different skills: leave them alone.

## Commands
**unleash_ops.py**
1. `ready [ids]`: prints the ready set, the in-flight count and free slots, and a dropped list with reasons (plan, already started, over cap, Files overlap with the lower-numbered task). It also flags milestone gates and lists each candidate's Files. It replaces the Haiku ready-set subagent.
2. `start <ids>` does the whole start of a wave:
   - writes the specs from the template in SKILL.md, with absolute paths, including the path to worker.md;
   - `run-create`, then `task-create` with the backlog dependencies mirrored;
   - parallel `worker-start` (`--base-branch <base> --agent/--model from config --keep-open --worktree new-child --name task-<n>`);
   - for successful starts only: In Progress plus the note "Worker: dispatch <id>, worktree task-<n>";
   - one commit.

   It prints one line per task: the dispatch id or `failedStage`.
3. `check <n> [--since <sha>]` replaces the post-worker Haiku subagent. It reports: clean, commits ahead, `(TASK-<n>)` in every subject, and files outside the task's Files list. It then prints `diff --stat` and the source vs test paths with line counts. `--since` limits it to a fix round's delta.
4. `review-done <n> --summary-file F` and `note <n> TEXT`: one call per status change, each with its commit.

**converge_ops.py**
1. `discover [ids] [--release]`: one row per task with status, worktree, branch, ahead/behind, clean, subject check, and the dispatch from its notes. `--release` releases settled dispatches.
2. `land <n> --message-file F` replaces the Haiku landing subagent:
   - squash (when `squash_on_land`), and check the tree is unchanged;
   - `rebase <base>`; on a conflict, `rebase --abort`, print the files, exit 2;
   - run the configured checks once, only if the rebase moved the branch;
   - `merge --ff-only` in the main checkout, then check the landed sha equals the checked sha;
   - `orca worktree rm` (never `--force`; a refusal prints `status --porcelain -uall` and exits 2), then delete the branch.

   Squashing is built in because skipping it slipped 6 times (memory: feedback-alpha-nodes-workflow).
3. `close <n> --landed A..B`: Done, tick every AC and DoD item, append "Landed A..B on <base>", and commit.

**Shared rules**
- Orca branch names are `boom/task-<n>`. Resolve the branch from the worktree (`orca worktree list --json` / `git worktree list`); never assume it.
- Files lists are parsed from the task's `## Files` section: backticked paths, brace expansion `{a.py, b.py}`, and trailing directories as prefixes.
- Both executables can be overridden by environment variable (`BACKLOG_OPS_BL`, `BACKLOG_OPS_ORCA`), so tests use fakes.
- Exit codes: 0 ok, 2 needs a decision (conflict, overlap, refusal), 1 error.

**Skill text**
- Inline the few Orca commands the coordinator uses (`send --body-file`, `reply`, `worker-read`, `worker-release`), so it no longer loads `orca skills get orchestration`.
- Review reads `git diff` of source paths and test names (`def test_`) only, never whole new files.
- Start each skill in a fresh session.
- worker.md: targeted tests while iterating, the configured checks once at Finish, and a `worker_done` body under about 40 lines.
- Each SKILL.md ends up under about 60% of its current size.

## Files
- Create (outside the repo): the two skill directories above, with their scripts and tests.
- Create: `.claude/backlog-ops.toml`
- Delete: `.claude/skills/backlog-unleash/`, `.claude/skills/backlog-converge/`
- Modify: `documentation/workflow.md` (the shortcut skills are user-level now; the config file; the scripts; start each skill in a fresh session)

## Steps
- [ ] Failing tests first (temp git repos with a worktree; fake `BL`/`orca` executables that log their argv; no network):
  - `test_config_missing_key_errors`, `test_files_list_parsing` (backticks, braces, directories)
  - `test_ready_drops_plan_started_overcap_overlap`, `test_ready_flags_milestone_gate`
  - `test_start_marks_only_successful_workers_in_progress`
  - `test_check_flags_subject_and_outside_files`, `test_check_since_limits_to_delta`
  - `test_land_squashes_rebases_and_fast_forwards` (tree unchanged by squash; checks skipped when 0 behind)
  - `test_land_conflict_aborts_and_exits_2`, `test_land_never_forces_worktree_removal`
  - `test_close_ticks_all_acs_and_dod_and_commits`
- [ ] Implement until green; ruff and pyright on the scripts (`uv run --with ruff ruff check <dirs>`, and the same for pyright).
- [ ] Write the two SKILL.md files and worker.md in `~/.claude/skills/`, based on the current repo copies, cutting what the scripts now enforce.
- [ ] Add `.claude/backlog-ops.toml`, delete the repo skill dirs, update workflow.md.
- [ ] Commit (repo side): `feat(tooling): move backlog skills to user level with backlog-ops config (TASK-87)`.
- [ ] Dry-run against the real repo (read-only): `unleash_ops.py ready 78 86` and `converge_ops.py discover`. Show the user the output and the new skill sizes.

Out of scope: changing review judgment (rounds, stubborn findings, escalation), worker model choice, Linear, putting `~/.claude/skills` under version control (mention it to the user as an option).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 unleash_ops.py (ready, start, check, review-done, note) and converge_ops.py (discover, land, close) live in their skills' scripts/ dirs, share backlog_common.py, print compact output and exit 2 when a decision is needed
- [x] #2 land squashes, verifies the tree, rebases, runs checks only when the branch moved, fast-forwards, verifies the landed sha and removes the worktree without --force; a conflict aborts and exits 2
- [x] #3 Both skills live in ~/.claude/skills with no alpha-nodes specifics; repo settings come from .claude/backlog-ops.toml; the repo skill dirs are deleted
- [x] #4 No Haiku subagents remain; the coordinator no longer loads the orchestration guide; review reads source diffs and test names only; each SKILL.md is under about 60% of its old size
- [x] #5 Script tests use temp git repos and fake orca/BL executables, no network, and pass with uv run --with pytest
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 `uv run pytest` passes (whole workspace)
- [x] #2 `uv run ruff check` and `uv run pyright` are clean
- [x] #3 New tests are pytest functions/fixtures; no network or real LLM calls
- [x] #4 documentation/design updated in the same change if behaviour differs from it
<!-- DOD:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Coordinator-implemented on main (not dispatched). Repo commit 8f2cb41: .claude/backlog-ops.toml added, .claude/skills/backlog-{unleash,converge} deleted, documentation/workflow.md updated (user-level skills, config, scripts, fresh session, squash on landing).
Outside the repo: ~/.claude/skills/backlog-unleash/{SKILL.md, worker.md, scripts/{unleash_ops.py, backlog_common.py, tests/}} and ~/.claude/skills/backlog-converge/{SKILL.md, scripts/{converge_ops.py, tests/}}. converge_ops imports backlog_common from the sibling skill; the converge tests reuse the unleash test kit.
Tests: 17 script tests (temp git repos with worktrees, fake orca/BL that log argv, no network) pass with uv run --with pytest; ruff and pyright clean on the scripts. Repo: pytest 1520 passed, ruff and pyright clean.
Dry run on the real repo: `unleash_ops.py ready 78 86` gives both READY with disjoint Files, 3 free slots, exit 0. `converge_ops.py discover` prints "no In Review tasks".
Sizes: unleash SKILL.md 13278 to 6490 bytes (49%), converge SKILL.md 9162 to 4574 (50%), worker.md 3447 to 2561.
Rulings: (a) Orca ids are found by prefix (run_, task_, ctx_) in the receipts, not by key name, since the run-create and task-create JSON shapes weren't observed live. The first real `start` is the test. (b) Task data is read from the task files' frontmatter (a small parser for the YAML subset backlog.md writes); BL is used only for writes. (c) In Files lists, parenthesised annotations are ignored, and a bare file name takes the directory of the previous path on its line (TASK-86's `test_universe.py`). (d) The worker spec template lives in SKILL.md and `start` fills it, with `{read_first}` and `{checks}` from the config. (e) `start` flags STALE BASE when a new worktree doesn't contain the base branch. (f) `land` removes worktrees with `--worktree path:<path>` rather than `name:`, because names can repeat across repos.
Open points: `start`, `land` and `close` haven't run against real Orca/BL yet; the first real wave (/backlog-unleash 78 86) is the demo. ~/.claude/skills is not under version control.

Landed 8f2cb41..8f2cb41 on main
<!-- SECTION:FINAL_SUMMARY:END -->
