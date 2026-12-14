#!/usr/bin/env bash
# Orca worktree setup hook (run by `scripts.setup` in orca.yaml).
#
# A new Orca worktree is a bare git checkout: nothing gitignored comes across from the
# main checkout. This makes the worktree usable straight away, for agents and for VS Code:
#   - Python: a per-worktree .venv from uv.lock (uv links from its global cache, so it's fast).
#   - UI: packages/alpha-nodes-ui/node_modules from pnpm-lock.yaml (pnpm's global store).
#   - .env: symlinked to the main checkout's, so API keys have one source of truth.
#   - VS Code: .vscode/settings.json points at .venv and the UI's node_modules TypeScript;
#     both exist after the steps above.
#
# Orca runs this from the worktree root with ORCA_ROOT_PATH (main checkout) and
# ORCA_WORKTREE_PATH set. Safe to re-run by hand: `bash scripts/orca-setup.sh`.
set -euo pipefail

# Orca may run hooks with a minimal PATH; add the usual install locations.
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

worktree="${ORCA_WORKTREE_PATH:-$(git rev-parse --show-toplevel)}"
# The main checkout is the first entry of `git worktree list`.
root="${ORCA_ROOT_PATH:-$(git -C "$worktree" worktree list --porcelain | sed -n '1s/^worktree //p')}"
cd "$worktree"

step() { printf '\n==> %s\n' "$*"; }
warn() { printf 'WARNING: %s\n' "$*" >&2; }

step "Python: uv sync (from uv.lock)"
# --frozen: install exactly what the lockfile says and never rewrite uv.lock in a hook.
uv sync --frozen

step "UI: pnpm install (packages/alpha-nodes-ui)"
if command -v pnpm >/dev/null 2>&1; then
  pnpm -C packages/alpha-nodes-ui install --frozen-lockfile
else
  warn "pnpm not found; skipping UI deps (VS Code's TypeScript SDK and vitest need them)."
fi

step ".env"
if [[ -e .env || -L .env ]]; then
  echo ".env already present; leaving it alone."
elif [[ "$root" != "$worktree" && -f "$root/.env" ]]; then
  ln -s "$root/.env" .env
  echo "Linked .env -> $root/.env"
else
  warn "no .env in the main checkout ($root); live LLM checks will lack API keys."
fi

step "Store: per-worktree run index, shared source store"
# Every checkout shares one source-store database. A worktree gets its own run-index database
# `wt_<name>` (copied from main's, online) and a clone of main's run-output blobs and logs, so
# memo hits and old campaigns carry over; nothing is written back. Each database records its
# owning worktree, and `lensgraph db prune` drops those whose worktree is gone, so the sweep
# here (and in every removal hook) is what cleans up after however a worktree was removed.
# See documentation/workflow.md, Worktree setup.
if [[ "$root" == "$worktree" ]]; then
  echo "main checkout: uses the shared databases directly."
else
  # `set -e` must not stop the script when Postgres is down: probe with `if`.
  if uv run --frozen lensgraph db status >/dev/null 2>&1; then
    uv run --frozen lensgraph db prune || warn "db prune failed; orphaned worktree databases remain."
    name=$(uv run --frozen python -c 'import sys; from pathlib import Path; from lensgraph.db.admin import worktree_db_name; print(worktree_db_name(Path(sys.argv[1])))' "$worktree")
    # Idempotent: keeps this worktree's own database (a re-run), replaces one left by a gone
    # worktree, and fails loudly (dropping nothing) when a live worktree owns the name.
    # `.env.local` is written only after the clone succeeded, so it never names a missing database.
    uv run --frozen lensgraph db clone-index "$name" --owner "$worktree" --claim
    uv run --frozen python -c 'import sys; from pathlib import Path; from lensgraph.db.admin import write_env_local; write_env_local(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))' "$worktree" "$name" "$root/.lensgraph/raw"
    src="$root/.lensgraph"
    if [[ -e .lensgraph ]]; then
      echo ".lensgraph already present; leaving it alone."
    elif [[ ! -d "$src" ]]; then
      echo "no main-checkout store to clone; this worktree's store starts empty."
    else
      # Everything but raw/ (raw provider responses stay main's). `cp -c` is an APFS clonefile:
      # instant, blocks shared until written. Built under a temporary name and moved into place,
      # so an interrupted copy is never mistaken for a store.
      rm -rf .lensgraph.partial
      mkdir .lensgraph.partial
      (
        shopt -s nullglob dotglob
        for entry in "$src"/*; do
          [[ "$(basename "$entry")" == raw ]] && continue
          cp -cR "$entry" .lensgraph.partial/ 2>/dev/null || cp -R "$entry" .lensgraph.partial/
        done
      )
      mv .lensgraph.partial .lensgraph
      echo "Cloned $src without raw/."
    fi
  else
    warn "Postgres does not answer: run 'docker compose up -d' in $root, then re-run 'bash scripts/orca-setup.sh'."
  fi
fi

step "VS Code"
[[ -x .venv/bin/python ]] || warn ".venv/bin/python missing; VS Code won't find the interpreter."
[[ -d packages/alpha-nodes-ui/node_modules/typescript/lib ]] \
  || warn "workspace TypeScript missing; VS Code will fall back to its bundled TS."
echo "Ready. Open with: code \"$worktree\""
