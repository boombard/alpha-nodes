#!/bin/zsh
# Headline run: the four portfolios (one process each, so time and peak RSS are per portfolio), then the sensitivities.
# From the repo root: zsh spikes/m13-portfolio/run_all.sh
set -e
R() { uv run --with skfolio==1.15.13 python spikes/m13-portfolio/run_backtest.py "$@"; }
for p in a b c d; do R $p > /dev/null; done
R e                                       # variant: hard turnover limit 0.25 (two-way, i.e. 12.5 % one-way) instead of the penalty
R c --no-patch --tag c_unpatched > /dev/null   # skfolio as-is on this machine (scipy #26388)
R d --no-patch --tag d_unpatched > /dev/null
R c --risk-aversion 0.25 --tag c_la0.25 > /dev/null
R c --risk-aversion 4 --tag c_la4 > /dev/null
R d --risk-aversion 0.25 --tag d_la0.25 > /dev/null
R d --risk-aversion 4 --tag d_la4 > /dev/null
uv run python spikes/m13-portfolio/table.py
