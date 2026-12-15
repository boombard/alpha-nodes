"""Walk-forward portfolio backtest (M13): research tooling beside the lens path, never part of it.

The backtest runs outside the lens graph on the signal lab's price panels and reuses the live scoring,
kernels and portfolio policies. See documentation/design/finance/evaluation.md, Portfolio backtest.
`models` (spec and report) is the only part the web app may read; see `inputs` for the in-memory panel.
"""
