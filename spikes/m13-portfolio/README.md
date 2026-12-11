# M13 portfolio spike (TASK-199)

Throwaway research code for `documentation/research/library-evaluation-portfolio.md`. Nothing here is imported by
`packages/`. Candidates are tried only through `uv run --with <pkg>==<version>`; the workspace gains no dependency.
State (cached panel, NAVs, result JSON) is in `.spike_state/` (gitignored).

## Data

The GB lab panel is loaded **offline** from the worktree's clone of the shared store (`<repo>/.lensgraph`, cloned
2026-12-11), never from the shared store, and nothing is fetched. `load_panel` with a population screen cannot run on a
read-only store (the store's `get` calls `ensure`, which needs write access), so the clone is opened writable with
`offline=True`.

```
uv run python spikes/m13-portfolio/load_panel.py          # panel -> .spike_state/gb_*.parquet / gb_meta.json
```

## Run

From the repo root:

```
zsh spikes/m13-portfolio/run_all.sh                       # a, b, c, d, e + sensitivities, then the table (about 10 min)
uv run --with skfolio==1.15.13 python spikes/m13-portfolio/run_backtest.py c      # one portfolio: a b c d e
uv run python spikes/m13-portfolio/table.py               # the saved results as a markdown table
uv run --with skfolio==1.15.13 python spikes/m13-portfolio/crosscheck.py            # cross-checks (a) to (d)
uv run --with skfolio==1.15.13 python spikes/m13-portfolio/crosscheck.py --no-patch # the same without the scipy workaround
uv run --with skfolio==1.15.13 --with pyportfolioopt==1.6.0 --with packaging --with riskfolio-lib==7.4.1 \
    python spikes/m13-portfolio/other_optimisers.py
uv run --with skfolio==1.15.13 --with bt==1.4.1 python spikes/m13-portfolio/backtester_check.py bt
uv run --with skfolio==1.15.13 --with vectorbt==1.2.2 python spikes/m13-portfolio/backtester_check.py vectorbt
```

Files: `common.py` (config, sanitising, signals, rebalance loop, metrics), `portfolios.py` (the four weight functions,
skfolio wrapper, scipy workaround), `run_backtest.py`, `crosscheck.py`, `other_optimisers.py`, `backtester_check.py`,
`table.py`, `run_all.sh`.

Install-weight and import checks were done in scratch virtual environments with
`uv venv --python 3.13` and `uv pip install "pandas>=3" <pkg>==<version>`, then `import <pkg>` (commands and results are in
the report, section 3).
