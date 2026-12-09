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

step "Store: clone the main checkout's .lensgraph"
# Each worktree gets its own copy of the store, so workers can run campaigns and demos on
# real data without contending for the main checkout's DuckDB locks (one writer process,
# no readers from other processes) or re-fetching from providers. `cp -c` uses APFS
# clonefile: instant, and blocks are shared until either side writes. The copy diverges
# from main from then on; nothing is written back. See documentation/workflow.md.
src="$root/.lensgraph"
if [[ -e .lensgraph ]]; then
  echo ".lensgraph already present; leaving it alone."
elif [[ "$root" == "$worktree" || ! -d "$src" ]]; then
  echo "no main-checkout store to clone; this worktree's store starts empty."
else
  # A DuckDB file another process holds for writing can be mid-write, so its copy could
  # be torn. Opening read-only fails exactly when a writer holds it.
  locked=$(find "$src" -name '*.duckdb' -print0 | xargs -0 uv run --frozen python -c '
import sys, duckdb
for path in sys.argv[1:]:
    try:
        duckdb.connect(path, read_only=True).close()
    except duckdb.Error:
        print(path)
')
  if [[ -n "$locked" ]]; then
    warn "not cloning the store: another process holds (or can't open)"
    printf '  %s\n' $locked >&2
    warn "re-run 'bash scripts/orca-setup.sh' once that campaign or run has finished."
  else
    rm -rf .lensgraph.partial
    if cp -cR "$src" .lensgraph.partial 2>/dev/null; then
      echo "Cloned $src (APFS clone)."
    else
      rm -rf .lensgraph.partial
      cp -R "$src" .lensgraph.partial
      echo "Copied $src (clonefile unavailable: full copy)."
    fi
    mv .lensgraph.partial .lensgraph
  fi
fi

step "VS Code"
[[ -x .venv/bin/python ]] || warn ".venv/bin/python missing; VS Code won't find the interpreter."
[[ -d packages/alpha-nodes-ui/node_modules/typescript/lib ]] \
  || warn "workspace TypeScript missing; VS Code will fall back to its bundled TS."
echo "Ready. Open with: code \"$worktree\""
