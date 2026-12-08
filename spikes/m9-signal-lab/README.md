# M9.1 spike: US large-cap 12-1 momentum, 1995-2008

Throwaway code behind `documentation/research/library-evaluation-signal-lab.md` (TASK-126).
Nothing here is imported by `packages/`; data and stores live in `.spike_state/` (gitignored,
never the user's `.lensgraph`). Run from the repo root.

```sh
# 1. Prices for the pinned universe (network, yfinance via the real `prices` provider; ~minutes)
uv run python spikes/m9-signal-lab/fetch.py

# 2. Ken French size x prior 12-2 portfolios (network; writes .spike_state/french_size_mom.csv)
uv run python spikes/m9-signal-lab/french.py

# 3. The spike and both cross-checks (offline; statsmodels and alphalens are tried, not installed)
uv run --with statsmodels==0.15.0 --with alphalens-reloaded==0.5.1 \
    python spikes/m9-signal-lab/run_spike.py --french spikes/m9-signal-lab/.spike_state/french_size_mom.csv
```

```sh
# 4. Speed benchmark on a synthetic panel (no network; ~8 minutes for all four configs)
uv run python spikes/m9-signal-lab/bench.py all              # 500 / 3000 tickers x monthly / daily formation
uv run python spikes/m9-signal-lab/bench.py one 3000 monthly # a single config
uv run --with ml4t-diagnostic==0.2.1 python spikes/m9-signal-lab/bench.py ml4t 3000   # ml4t-diagnostic's equivalent
```

Step 3 also cross-checks ml4t-diagnostic's `compute_ic_hac_stats` when run with `--with ml4t-diagnostic==0.2.1`.

Files: `universe.py` (pinned tickers), `french.py` (Ken French download), `fetch.py` (spike store; widens the NYSE calendar, see the
report's findings), `lab.py` (panel, 12-1 via `skip_return`, forward returns, rank IC, quartile spread,
Newey-West), `run_spike.py` (report), `bench.py` (speed). The output is also written to `.spike_state/spike_report.txt`.
