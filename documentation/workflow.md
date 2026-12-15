# Development workflow

Solo developer. An Opus coordinator runs on `main` and Sonnet workers run in Orca child
worktrees. The backlog lives in the repo (Backlog.md). There is no Linear.

## Worktree setup

A new Orca worktree starts with none of the gitignored files. `orca.yaml` runs
`scripts/orca-setup.sh` when the worktree is created. The script runs `uv sync --frozen`
to build a per-worktree `.venv`, runs `pnpm install` for `packages/alpha-nodes-ui`, and
symlinks `.env` to the main checkout's copy. Together these give VS Code the interpreter
and workspace TypeScript its settings point at.

**Stores (Postgres, `docker compose up -d`).** Every checkout shares one source-store database
(`lensgraph_sources`), so data fetched from providers survives a worktree and nothing is fetched
twice; there is no rule about fetching into main's store. A worktree gets its own run index so
campaigns and demos never contend with main's:
- setup first runs `lensgraph db prune`, then writes `.env.local` (`LENSGRAPH_INDEX_DB=wt_<name>`,
  `LENSGRAPH_RAW_BLOBS` = main's raw responses, `LENSGRAPH_SOURCES_DIVERGENCE=local_copy`) and runs
  `lensgraph db clone-index wt_<name> --owner <worktree>`: `pg_dump | pg_restore` of main's index,
  online, so main may be running a campaign. It also makes an APFS clone (`cp -c`) of main's
  `.lensgraph` without `raw/`, so memo hits and old campaigns carry over. Nothing is written back.
- setup is idempotent (`lensgraph db clone-index --claim`): a re-run keeps the database this worktree
  already owns; a database of that name left by a worktree that is gone, or with no recorded owner,
  is dropped and cloned afresh, never reused; one owned by another worktree that still exists (two
  folders mapping to the same name) stops setup with a message and drops nothing. A name that the
  folder name cannot carry exactly (upper case, `-`, `.`, over 63 bytes) gets a short hash of the
  folder's path appended, so `task-244` and `task_244` never share a database. `.env.local` is
  written only after the clone succeeded.
- **Schema divergence.** If the worktree's code changes a source dataset's schema, that dataset is
  served from the worktree's own database (`local_copy`) and main's data is untouched; main applies
  additive changes with `lensgraph sources upgrade` after the change lands (design/core/source-store.md,
  Schema hash and divergence).
- If Postgres does not answer, setup warns: run `docker compose up -d` and re-run the script.
- **Cleanup.** Each `wt_` database records its owning worktree folder; `lensgraph db prune [--dry-run]`
  drops those whose folder is gone or no longer a worktree of this repository, whoever removed it (Orca,
  `finish`, converge, `git worktree remove`, a deleted folder). Setup runs it, so it is the guarantee.
  Removal through Orca with hooks (the UI, or `orca worktree rm --run-hooks`) drops the database at
  once: `orca.yaml` `scripts.archive` runs `scripts/orca-archive.sh`, which calls
  `lensgraph db drop --current` (the worktree's own `wt_` database, only if it records this folder as
  owner). The hook runs before the removal, while the worktree is still registered, so it drops by
  name rather than pruning. This works only once the `scripts.archive` entry is on `main`, because
  Orca reads `orca.yaml` from the main checkout; until then prune is the only path. If Postgres is down it warns and exits 0, never blocking the removal.
  `lensgraph db status` lists the databases, their owners, orphans, databases with no owner and databases owned by another
  repository (`foreign`); the last two are never pruned.
  (design/core/artifact-store.md, Run index on Postgres; design/core/source-store.md, Storage.)

The worktree's `.env` symlink is the sanctioned source of API keys for workers: a live
check the task allows (for example a `dev`-profile smoke run) loads it as is, without
asking. It is not a credential taken from outside the worktree.

Agents launched with the worktree wait for setup to finish
(`setupAgentStartupPolicy: wait-for-setup`). Orca reads `orca.yaml` from the base branch,
so a change to it takes effect only after it lands on `main`. To repair a worktree, re-run
the script by hand: it is safe to run more than once.

## Backlog

- Tasks, milestones and the plan doc live in `backlog/`, which is plain Markdown + YAML
  frontmatter. The CLI is pinned: `npx -y backlog.md@1.57.4 <cmd>`.
  - `task list --plain`: all tasks
  - `task <id> --plain`: one task
  - `task edit <id> -s "In Progress"`: change status
  - `board`: kanban view
  - `browser`: web UI
- Statuses: `To Do` → `In Progress` (worker dispatched) → `In Review` (worker done,
  coordinator reviewed, awaiting human) → `Done` (merged to `main`).
- The plan overview, global constraints and review focus are in `backlog/docs/doc-1 - Implementation-plan.md`.

## Task rules

- One task = one reviewable diff:
  - it crosses one module boundary
  - about 150–500 lines including tests, written test-first
  - concrete acceptance: the named tests pass and the whole suite is green
- Every task lists **Files** (create/modify/test) and an **Interfaces** block (Consumes/Produces, exact signatures).
- Tasks that can run at the same time must touch disjoint files.
- Each milestone opens with a `contracts` task (shared models, protocols, toy fixtures).
  The rest of the milestone fans out against it.
- Split a task that needs more than one design decision. Merge a task that only makes sense alongside a sibling.
- Plan in rolling waves: only the next one or two milestones are detailed (see the `plan` tasks).
- Research tasks ask open questions and don't list candidate answers: see
  `research/README.md`, Writing a research task.

## Coordinator loop (Opus on `main`, `/orchestration`)

1. **Ready set.** List tasks in `To Do` whose dependencies are all `Done`.
2. **Dispatch** up to **3** at once, one Orca worker each (Sonnet, `--worktree new-child`).
   - The spec is the task file path plus: "follow the Steps; stay inside Files; on a missing
     interface, `ask` instead of inventing one; finish with `worker_done` including test output of the full run (`uv run pytest -m ""`; the plain
     `uv run pytest` skips the `e2e` tests and is for the inner loop only)".
   - Mirror the backlog dependencies with `task-create --deps` so Orca's DAG matches.
   - Set the task `In Progress`.
3. **Review.** When a worker reports done, the coordinator reviews the diff against the task
   (ACs, Interfaces, Global Constraints, Review Focus) and sends **one** round of feedback via
   `orchestration send` if needed. Then it sets the task `In Review` and tells the human.
4. **Human review in Orca.** Feedback goes to the coordinator, which relays it to the worker.
5. **Merge.** Merge in dependency order into `main` (`/backlog-converge`). For each task:
   - squash its commits into one `(TASK-<n>)` commit (the tree must not change)
   - rebase it onto `main`, resolving conflicts with the tests as arbiter
   - run the full suite **once**, on the rebased tree, and only if the rebase changed
     anything: a branch already on `main`'s tip was checked by its worker, and a
     fast-forward lands the tree that was checked, so nothing re-runs the suite after
   - rebase in-flight worker branches

   Then set the task `Done`, checking ACs and DoD in the task file (`task edit <id> --check-ac N`).
6. **Repeat** from 1. At a milestone's last task, stop for the **demo gate** described in
   the milestone file. The human signs off before the next milestone's tasks are dispatched.

## Prompts for the coordinator

Start the coordinator as a Claude (Opus) chat in the Orca workspace on `main`, after this
branch has been merged to `main`.

**Shortcut skills** (user-level, in `~/.claude/skills/`; they implement the loop above):
- `/backlog-unleash [task-ids]`: dispatch ready tasks (WIP cap 3), review in fix rounds
  until resolved, and leave them `In Review`.
- `/backlog-converge [task-ids]`: land approved `In Review` tasks onto `main` (squash,
  rebase, checks only if the rebase moved the branch, ff-only, remove worktree, mark Done),
  then report what's newly unblocked.

Start each skill in a **fresh session** (`/clear` first): every coordinator turn re-sends
the whole context, so a converge at the end of a long unleash session is expensive.

The skills hold no alpha-nodes specifics. Repo settings live in `.claude/backlog-ops.toml`
(`bl`, `base_branch`, `checks`, `read_first`, `wip_cap`, `worker_agent`/`worker_model`,
`squash_on_land`, `commit_trailer`); a missing file or key is an error. Every mechanical
step is a script in the skill's `scripts/` directory, run from the repo root, printing one
line per item (exit 0 ok, 1 error, 2 needs a decision):
- `uv run ~/.claude/skills/backlog-unleash/scripts/unleash_ops.py ready|start|check|review-done|note`
- `uv run ~/.claude/skills/backlog-converge/scripts/converge_ops.py discover|land|close`

The coordinator calls them and only judges what they report: there are no landing or
ready-set subagents. Script tests (temp git repos, fake `orca`/`BL`) run with
`uv run --with pytest --with click --with pydantic pytest ~/.claude/skills/backlog-unleash/scripts/tests ~/.claude/skills/backlog-converge/scripts/tests`;
they are not part of the repo's suite.

The longer prompts below do the same things by hand.

**Start or continue a tranche**
```text
/orchestration
You are the alpha-nodes coordinator on main. Read CLAUDE.md, documentation/workflow.md and
backlog/docs/doc-1 - Implementation-plan.md. Follow the coordinator loop in workflow.md:
find the ready set (To Do tasks whose dependencies are all Done), and dispatch up to 3 as Orca
workers (agent claude, model sonnet, --worktree new-child --name task-<id>, --keep-open), one
task each, mirroring backlog dependencies with --deps. Mark each In Progress. When a worker
finishes, review its diff against the task's ACs, Interfaces, Global Constraints and Review
Focus, send feedback rounds until its findings are resolved (ask me before escalating a stubborn one to Opus), then mark it In Review and tell me which worktree
to look at. Do not merge until I approve.
```

**Relay feedback**
```text
Feedback on task-<id>: <what to change>. Send it to that worker, then tell me when it's addressed.
```

**Merge approved work**
```text
task-<id> (and task-<id>) are approved. Merge them into main in dependency order. For each:
rebase the branch, run the full suite (`uv run pytest -m ""`, not the quick run), ruff check and pyright once on the rebased tree (skip them if
it needed no rebase), fast-forward, and resolve conflicts with the tests as arbiter (ask me if a conflict needs a design decision). Tick its ACs and DoD and mark it Done
in the backlog, then commit. After that, rebase in-flight worker branches onto main and dispatch
newly unblocked tasks (max 3 in flight). Stop at a milestone demo gate.
```

**Milestone gate passed, plan the next one**
```text
The M<n> demo gate is approved. Do the next plan task (task-<id>): create the detailed tasks for
that milestone per its description, show them to me, and wait for approval before dispatching.
```

**Resume after a restart**
```text
/orchestration
Resume as the alpha-nodes coordinator. Reconcile orca orchestration worker-list and
task-list with the backlog statuses, report what's in flight, in review and ready, and wait.
```

## Why not Linear

Agents read and update the task files directly, status changes show up in the same diffs
that get reviewed, and there's no MCP dependency. If collaborators or a mobile board
are ever needed, Linear can mirror the backlog.
