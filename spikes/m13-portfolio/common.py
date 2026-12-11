"""Shared pieces of the M13 portfolio spike: config, data prep, signals, the rebalance loop and metrics.

Throwaway research code (TASK-199), not part of the product. The loop is deliberately plain numpy so the
report can say what "writing our own" costs. Run the scripts from the repo root with `uv run ...`
(see README.md); state lives in `.spike_state/` (gitignored).
"""

import json
import math
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd
from alpha_nodes.kernels.cross_section import peer_percentile
from alpha_nodes.kernels.returns import skip_return
from alpha_nodes.kernels.risk import max_drawdown
from pydantic import BaseModel, ConfigDict, Field

REPO = Path(__file__).resolve().parents[2]
STATE = Path(__file__).resolve().parent / ".spike_state"
LAB_REPORT = REPO / ".lensgraph/lab/m9_lab-20261209T084832Z.json"  # the worktree clone's copy of the GB report

MONTH = 21  # sessions per month (alpha_nodes.conventions.BARS_PER_MONTH)
YEAR = 252


class SpikeConfig(BaseModel):
    """Every assumption of the spike in one place; printed with the results."""

    model_config = ConfigDict(frozen=True)

    exec_delay: int = 3  # sessions between the formation close and the trade close
    cov_window: int = YEAR  # trailing daily returns for the covariance
    mom_lookback: int = YEAR
    mom_skip: int = MONTH
    top_n: int = 20
    max_names: int = 25
    cap: float = 0.10
    buy_bps: float = 60.0  # the lab's GB cost (runs/m9_lab.yaml): 50 bps stamp duty + spread
    sell_bps: float = 10.0
    fee_gbp: float = 5.0  # ASSUMPTION: flat fee per trade in GBP
    account_gbp: float = 50_000.0  # ASSUMPTION: account size in GBP
    min_trade_weight: float = 1e-4  # a weight change below this is not a trade
    risk_aversion: float = 1.0  # utility = mu'w - risk_aversion * w'Sigma_monthly w
    turnover_penalty: float = 0.0035  # per unit |dw|: the mean of the buy and sell costs (35 bps)
    glitch_up: float = 1.0  # a daily return above +100 % is a data glitch (set to 0)
    glitch_down: float = -0.8  # ... and so is one below -80 %
    min_names: int = 200
    max_turnover: float | None = None  # variant e: hard L1 turnover limit (two-way) instead of a penalty


class Metrics(BaseModel):
    """Headline numbers of one backtest (report table row)."""

    model_config = ConfigDict(frozen=True)

    name: str
    ann_return: float
    ann_vol: float
    sharpe: float
    max_drawdown: float
    monthly_turnover: float  # mean one-way turnover per rebalance, first (build-up) rebalance excluded
    ann_cost_drag: float  # gross minus net annualised return
    names_held: float  # mean number of positions
    ann_return_gross: float
    seconds: float = 0.0
    peak_rss_mb: float = 0.0


class Backtest(BaseModel):
    """Output of the rebalance loop: daily NAV and per-rebalance diagnostics."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    nav: pd.Series
    turnover: list[float] = Field(default_factory=list)
    names: list[int] = Field(default_factory=list)
    cost_frac: list[float] = Field(default_factory=list)
    exec_dates: list[pd.Timestamp] = Field(default_factory=list)


class Prepared(BaseModel):
    """The panel after sanitising: returns, level, eligibility, formation rows."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    ret: pd.DataFrame  # cleaned daily returns, glitches and missing = 0
    level: pd.DataFrame  # cumulative product of (1 + ret), rebased to 1
    has_history: pd.DataFrame  # bool: full cov window + momentum history present at the row
    formation_rows: list[int]  # row positions of the monthly formation dates (the longest >= min_names window)
    glitches: int
    dropped_rows: int
    sectors: dict[str, str | None]


def gb_ic() -> float:
    """Measured GB 12-1 rank IC at the 1-month horizon, market ranking, whole sample (signal-lab-momentum.md)."""
    report = json.loads(LAB_REPORT.read_text())
    for row in report["rows"]:
        if (row["market"], row["signal"], row["ranking"], row["horizon"], row["period"]) == (
            "GB", "mom_12_1", "market", 1, "all",
        ):
            return float(row["ic"]["mean"])
    raise LookupError("GB mom_12_1 IC row not found")


def prepare(cfg: SpikeConfig) -> Prepared:
    """Load the cached panel, sanitise obvious data glitches and find the formation window.

    The panel keeps flagged suspect bars (unit changes, splits that the total-return build did not
    absorb): a daily return outside [glitch_down, glitch_up] is set to 0. Formation months are the
    longest contiguous run with at least `min_names` names holding a full history.
    """
    tr = pd.read_parquet(STATE / "gb_tr.parquet")
    meta = json.loads((STATE / "gb_meta.json").read_text())
    # The panel's index is the union of every symbol's bar dates, so a few rows are non-session days that
    # only 1-2 names have a bar on. They would break "252 rows = a year": drop rows with under half the usual names.
    count = tr.notna().sum(axis=1)
    usual = count.rolling(41, center=True, min_periods=1).median()
    keep = count >= 0.5 * usual
    tr = tr.loc[keep]
    valid = tr.notna()
    raw = tr.ffill().pct_change(fill_method=None)
    bad = (raw > cfg.glitch_up) | (raw < cfg.glitch_down)
    ret = raw.mask(bad).fillna(0.0)
    level = (1.0 + ret).cumprod()
    need = max(cfg.cov_window, cfg.mom_lookback) + 1
    # eligible: first bar at least `need` rows ago (internal gaps are forward-filled, i.e. a 0 return)
    has = valid.cummax().shift(need - 1, fill_value=False).astype(bool)
    formation = pd.DatetimeIndex(meta["formation"])
    rows = sorted({int(tr.index.searchsorted(d, side="right")) - 1 for d in formation if d >= tr.index[0]})
    count = [int(has.iloc[i].sum()) for i in rows]
    best: tuple[int, int] = (0, 0)
    start = None
    for k, c in enumerate(count + [0]):
        if c >= cfg.min_names:
            start = k if start is None else start
        elif start is not None:
            if k - start > best[1] - best[0]:
                best = (start, k)
            start = None
    window = rows[best[0] : best[1]]
    return Prepared(
        ret=ret, level=level, has_history=has, formation_rows=window, glitches=int(bad.sum().sum()), dropped_rows=int((~keep).sum()),
        sectors=meta["sectors"],
    )


def momentum(prep: Prepared, row: int, cfg: SpikeConfig) -> np.ndarray:
    """12-1 momentum of every name at `row`: `level[row-skip] / level[row-lookback] - 1`."""
    lv = prep.level.to_numpy()
    return lv[row - cfg.mom_skip] / lv[row - cfg.mom_lookback] - 1.0


def momentum_kernel_check(prep: Prepared, row: int, cfg: SpikeConfig, cols: list[int]) -> float:
    """Max abs difference between the vectorised momentum and `alpha_nodes.kernels.returns.skip_return`."""
    lv = prep.level.to_numpy()
    fast = momentum(prep, row, cfg)
    diffs = [
        abs(skip_return(lv[: row + 1, c], cfg.mom_lookback, cfg.mom_skip) - fast[c]) for c in cols
    ]
    return max(diffs)


def score_percentile(mom: np.ndarray, eligible: np.ndarray) -> np.ndarray:
    """Percentile of the momentum among the eligible names, in [0, 1] (the lab's `peer_percentile`)."""
    values = np.where(eligible, mom, np.nan)[None, :]
    return peer_percentile(values)[0]


def cross_sectional_dispersion(prep: Prepared, row: int, eligible: np.ndarray, cfg: SpikeConfig) -> float:
    """Mean over the last 12 non-overlapping 21-session windows of the cross-sectional std of window returns."""
    lv = prep.level.to_numpy()
    sds = []
    for j in range(12):
        end = row - j * MONTH
        r = lv[end, eligible] / lv[end - MONTH, eligible] - 1.0
        sds.append(float(np.std(r, ddof=1)))
    return float(np.mean(sds))


def expected_returns(pct: np.ndarray, ic: float, scale: np.ndarray | float) -> np.ndarray:
    """Monthly expected return `IC * scale * s`, with `s = (pct - 0.5) * sqrt(12)` (a unit-variance uniform score).

    `scale` is the cross-sectional return dispersion (one number) in the main variant.
    """
    s = (pct - 0.5) * math.sqrt(12.0)
    return ic * scale * s


WeightFn = Callable[[int, np.ndarray, np.ndarray], np.ndarray]
"""(formation row, eligible mask, drifted pre-trade weights) -> target weights over all columns."""


def run_backtest(
    prep: Prepared, cfg: SpikeConfig, weight_fn: WeightFn, *, costs: bool = True, flat_fee: bool = True
) -> Backtest:
    """Monthly rebalance loop: weights from `weight_fn` at the formation close, traded `exec_delay` sessions later.

    Between trades the holdings drift with their own daily returns. A trade costs
    `buys * buy_bps + sells * sell_bps` of NAV plus `fee_gbp / (account_gbp * NAV)` per trade
    (a weight change above `min_trade_weight`). NAV starts at 1 at the first execution close.
    """
    ret = prep.ret.to_numpy()
    dates = prep.ret.index
    n = ret.shape[1]
    exec_rows = [r + cfg.exec_delay for r in prep.formation_rows]
    end_row = ret.shape[0] - 1
    out = Backtest(nav=pd.Series(dtype=float))
    nav = 1.0
    h = np.zeros(n)  # holdings in NAV units
    navs: list[float] = []
    nav_dates: list[pd.Timestamp] = []
    for k, (f_row, e_row) in enumerate(zip(prep.formation_rows, exec_rows)):
        if e_row > end_row:
            break
        eligible = prep.has_history.iloc[f_row].to_numpy()
        total = h.sum()
        drifted = h / total if total > 0 else np.zeros(n)
        w = weight_fn(f_row, eligible, drifted)
        delta = w - drifted
        buys, sells = float(delta.clip(min=0).sum()), float((-delta).clip(min=0).sum())
        trades = int((np.abs(delta) > cfg.min_trade_weight).sum())
        cost = 0.0
        if costs:
            cost = buys * cfg.buy_bps / 1e4 + sells * cfg.sell_bps / 1e4 + (trades * cfg.fee_gbp / (cfg.account_gbp * nav) if flat_fee else 0.0)
        nav = nav * (1.0 - cost) if k else 1.0 - cost
        h = nav * w
        if k:
            out.turnover.append((buys + sells) / 2.0)
        out.names.append(int((w > cfg.min_trade_weight).sum()))
        out.cost_frac.append(cost)
        out.exec_dates.append(dates[e_row])
        nxt = exec_rows[k + 1] if k + 1 < len(exec_rows) and exec_rows[k + 1] <= end_row else end_row
        navs.append(nav)
        nav_dates.append(dates[e_row])
        for i in range(e_row + 1, nxt + 1):
            h = h * (1.0 + ret[i])
            nav = float(h.sum())
            navs.append(nav)
            nav_dates.append(dates[i])
        if nxt == end_row:
            break
    series = pd.Series(navs, index=pd.DatetimeIndex(nav_dates), name="nav")
    out.nav = pd.Series(series[~series.index.duplicated(keep="last")])
    return out


def ann_return(nav: pd.Series) -> float:
    """Geometric annualised return of a daily NAV over its calendar span."""
    index = pd.DatetimeIndex(nav.index)
    years = (index[-1].to_pydatetime() - index[0].to_pydatetime()).days / 365.25
    return float((float(nav.iloc[-1]) / float(nav.iloc[0])) ** (1.0 / years) - 1.0)


def summarise(name: str, net: Backtest, gross: Backtest) -> Metrics:
    """Headline metrics from the net and gross backtests of one portfolio (risk-free rate 0 for Sharpe)."""
    daily = net.nav.pct_change().dropna()
    vol = float(np.std(daily.to_numpy(), ddof=1)) * math.sqrt(YEAR)
    arith = float(daily.mean()) * YEAR
    return Metrics(
        name=name,
        ann_return=ann_return(net.nav),
        ann_vol=vol,
        sharpe=arith / vol,
        max_drawdown=max_drawdown(net.nav.to_numpy()),
        monthly_turnover=float(np.mean(net.turnover)),
        ann_cost_drag=ann_return(gross.nav) - ann_return(net.nav),
        names_held=float(np.mean(net.names)),
        ann_return_gross=ann_return(gross.nav),
    )
