#!/usr/bin/env bash
# Orca worktree archive hook (run by `scripts.archive` in orca.yaml, with `orca worktree rm --run-hooks`).
#
# Drops this worktree's run-index database (`wt_<name>`) right away, instead of waiting for the next
# `lensgraph db prune` (which stays the guarantee; see documentation/workflow.md, Cleanup). The hook
# runs before the folder is removed, while the worktree is still registered, so a prune here would
# not see it as an orphan: `lensgraph db drop --current` drops the worktree's own database by name.
#
# A cleanup failure must never block a removal (with --run-hooks Orca refuses to remove a worktree
# when its archive hook fails), so this warns and exits 0 whatever happens.
set -uo pipefail

export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

worktree="${ORCA_WORKTREE_PATH:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
cd "$worktree" || { echo "WARNING: cannot enter $worktree; run \`lensgraph db prune\` later." >&2; exit 0; }

# The main checkout has a plain .git directory; a linked worktree has a .git file. Never touch main's index.
if [[ -d .git ]]; then
  echo "Main checkout: no worktree database to drop."
  exit 0
fi

if ! uv run lensgraph db drop --current; then
  echo "WARNING: could not drop this worktree's database (Postgres down, or the database has no owner or another owner); \`lensgraph db prune\` will clean it up later." >&2
fi
exit 0
