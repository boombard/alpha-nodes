"""A guide to the signal lab: what it measures and how it judges a signal (TASK-153).

A marimo notebook for a human reader. It computes with the lab's own code
(`alpha_nodes.kernels.cross_section`, `alpha_nodes.kernels.inference`, `alpha_nodes.evaluation`)
and never re-implements a lab formula, so when the lab changes and this guide does not, the
guide shows it. It uses no network and no store, only seeded synthetic data.

Open it:  uv run --group notebooks marimo edit notebooks/signal_lab_guide.py
Read only: uv run --group notebooks marimo run notebooks/signal_lab_guide.py
Smoke test (every simulation shrunk): SIGNAL_LAB_GUIDE_FAST=1

Design: documentation/design/finance/evaluation.md, Signal lab (Guide). Evidence:
documentation/research/signal-lab-inference.md and signal-lab-momentum.md.
"""
# pyright: reportInvalidTypeForm=false, reportUnusedExpression=false
# (marimo passes imports between cells as parameters, and a cell shows its last expression.)

import marimo

__generated_with = "0.26.0"
app = marimo.App(width="medium", app_title="Signal lab guide")


@app.cell
def _():
    import marimo as mo

    return (mo,)


@app.cell
def _():
    import math
    import os
    from datetime import UTC, date, datetime
    from pathlib import Path

    import altair as alt
    import numpy as np
    import pandas as pd
    from alpha_nodes.evaluation import LabReport, LabSpec
    from alpha_nodes.evaluation.metrics import evaluate_profile, evaluate_signal
    from alpha_nodes.evaluation.report import FWER, MARKERS, P_T3, Family, render_text, tier
    from alpha_nodes.evaluation.run import SURVIVORSHIP_NOTE, StageTimer, evaluate_panel
    from alpha_nodes.evaluation.signals import compute_signal, sample_levels
    from alpha_nodes.evaluation.synthetic import synthetic_panel
    from alpha_nodes.kernels.cross_section import (
        bucket_means,
        bucket_of,
        forward_returns,
        peer_percentile,
        present_mean,
        rank_ic,
    )
    from alpha_nodes.kernels.inference import (
        FIXED_B_REPS,
        ewc_dof,
        ewc_p,
        ewc_t,
        llsw_nw_lag,
        naive_t,
        newey_west_t,
        nw_fixed_b_crit,
        nw_fixed_b_null,
        nw_fixed_b_p,
    )
    from pydantic import BaseModel
    from scipy import signal as scipy_signal
    from scipy import stats

    _ = (
        alt.data_transformers.disable_max_rows()
    )  # no row cap on chart data (a cell must not display it)
    return (
        FIXED_B_REPS,
        FWER,
        Family,
        LabReport,
        LabSpec,
        MARKERS,
        Path,
        P_T3,
        SURVIVORSHIP_NOTE,
        StageTimer,
        UTC,
        BaseModel,
        alt,
        bucket_means,
        bucket_of,
        compute_signal,
        date,
        datetime,
        evaluate_panel,
        evaluate_profile,
        evaluate_signal,
        ewc_dof,
        ewc_p,
        ewc_t,
        forward_returns,
        llsw_nw_lag,
        math,
        naive_t,
        newey_west_t,
        np,
        nw_fixed_b_crit,
        nw_fixed_b_null,
        nw_fixed_b_p,
        os,
        pd,
        peer_percentile,
        present_mean,
        rank_ic,
        render_text,
        sample_levels,
        scipy_signal,
        stats,
        synthetic_panel,
        tier,
    )


@app.cell
def _(BaseModel, os):
    FAST = os.environ.get("SIGNAL_LAB_GUIDE_FAST") == "1"

    class Sizes(BaseModel):
        """How big the guide's simulations are; the default is for reading, FAST for the smoke test."""

        names: int  # names in the synthetic panel
        years: int  # years of daily bars in the synthetic panel
        hist_reps: int  # replications of a sampling-distribution histogram
        null_reps: int  # replications of a null study (sections 5 and 10)
        null_names: int  # names per cross-section in a null study
        null_dates: int  # dates (n) in a null study
        crit_grid: tuple[int, ...]  # values of n for the fixed-b critical-value curve
        pool: int  # null EWC t-statistics drawn for the many-tests figure
        report_names: int  # names in section 11's example run
        report_years: int
        planted_dates: int  # monthly dates of section 9's planted-effect panel
        planted_names: int

    SIZES = (
        Sizes(
            names=60,
            years=6,
            hist_reps=200,
            null_reps=20,
            null_names=30,
            null_dates=60,
            crit_grid=(24, 48, 96),
            pool=400,
            report_names=60,
            report_years=6,
            planted_dates=72,
            planted_names=60,
        )
        if FAST
        else Sizes(
            names=300,
            years=15,
            hist_reps=3000,
            null_reps=150,
            null_names=100,
            null_dates=120,
            crit_grid=(24, 48, 72, 120, 180, 288, 480),
            pool=5000,
            report_names=200,
            report_years=12,
            planted_dates=240,
            planted_names=300,
        )
    )
    return FAST, SIZES, Sizes


@app.cell
def _(alt, math, np, pd, rank_ic, forward_returns, scipy_signal):
    """Simulation and plotting helpers: data generators and charts, no lab formula."""

    def null_study(
        n: int, hs: tuple[int, ...], reps: int, names: int, phi: float, seed: int
    ) -> dict[int, np.ndarray]:
        """Per-date rank-IC series under no skill, for each horizon `h` in `hs`: `{h: (reps, n)}`.

        The design of research/signal-lab-inference.md, check 1: monthly log returns are normal
        (6 % volatility) and independent of the signal, which is an AR(1) with persistence `phi` per
        name. Every IC comes from the lab's `forward_returns` and `rank_ic`.
        """
        rng = np.random.default_rng(seed)
        total, burn = n + max(hs), 50
        out = {h: np.empty((reps, n)) for h in hs}
        scale = math.sqrt(1 - phi**2)
        for r in range(reps):
            eps = rng.standard_normal((total + burn, names))
            sig = scipy_signal.lfilter([scale], [1.0, -phi], eps, axis=0)[burn:]
            levels = np.exp(np.cumsum(0.06 * rng.standard_normal((total, names)), axis=0))
            for h in hs:
                out[h][r] = rank_ic(sig, forward_returns(levels, h))[:n]
        return out

    def acf(x: np.ndarray, max_lag: int) -> np.ndarray:
        """Sample autocorrelations of `x` at lags 1..max_lag."""
        e = x - x.mean()
        denom = float(e @ e)
        return np.array([float(e[k:] @ e[:-k]) / denom for k in range(1, max_lag + 1)])

    def density_chart(
        values: np.ndarray, curves: dict, x_title: str, lo: float, hi: float, bins: int = 40
    ) -> alt.LayerChart:
        """A density histogram of `values` on `[lo, hi]` with reference density curves over it.

        `curves` maps a label to a vectorised pdf.
        """
        edges = np.linspace(lo, hi, bins + 1)
        counts, _ = np.histogram(values, bins=edges)
        dens = counts / (len(values) * (edges[1] - edges[0]))
        bars_df = pd.DataFrame({"lo": edges[:-1], "hi": edges[1:], "density": dens})
        x_scale = alt.Scale(domain=[lo, hi])
        bars = (
            alt.Chart(bars_df)
            .mark_bar(opacity=0.45)
            .encode(
                x=alt.X("lo:Q", title=x_title, scale=x_scale),
                x2="hi:Q",
                y=alt.Y("density:Q", title="density"),
                y2=alt.datum(0),
            )
        )
        grid = np.linspace(lo, hi, 200)
        lines_df = pd.concat(
            [
                pd.DataFrame({"x": grid, "density": pdf(grid), "curve": name})
                for name, pdf in curves.items()
            ]
        )
        lines = (
            alt.Chart(lines_df)
            .mark_line()
            .encode(
                x=alt.X("x:Q", scale=x_scale), y="density:Q", color=alt.Color("curve:N", title=None)
            )
        )
        return bars + lines

    def rule(
        value: float, label: str, color: str = "firebrick", align: str = "left"
    ) -> alt.LayerChart:
        """A vertical rule at `value` with a text label, to layer over a chart with a quantitative x."""
        df = pd.DataFrame({"x": [value], "label": [label]})
        line = alt.Chart(df).mark_rule(color=color, strokeDash=[4, 3]).encode(x="x:Q")
        text = (
            alt.Chart(df)
            .mark_text(
                color=color, align=align, dx=4 if align == "left" else -4, dy=-4, baseline="bottom"
            )
            .encode(x="x:Q", y=alt.value(0), text="label:N")
        )
        return line + text

    return acf, density_chart, null_study, rule


@app.cell
def _(mo):
    mo.md(
        r"""
        # The signal lab, explained

        This guide explains what the signal lab measures and how it decides whether a signal
        predicts returns. It assumes you know what a stock return is, not what a HAC standard error is.

        Every number and figure below is **computed by the lab's own code**
        (`alpha_nodes.kernels.cross_section`, `alpha_nodes.kernels.inference`,
        `alpha_nodes.evaluation`) on **seeded synthetic data**: no network, no store. Where a
        section shows a formula it is the one the code runs; when the lab changes, the guide changes
        with it. Each term comes in the same order: plain words, the formula, a worked example, a
        figure. Move the sliders to see what a parameter does.

        Evidence for the method lives in the research notes
        (`documentation/research/signal-lab-inference.md`, `signal-lab-momentum.md`); the guide cites
        them instead of repeating them. The design rules are in
        `documentation/design/finance/evaluation.md`, Signal lab.

        **Contents.** 1 What the lab asks, 2 Ranking within peers, 3 Rank IC, 4 The t-statistic,
        5 Overlapping returns, 6 Newey-West, 7 EWC, 8 Do the tests hold their size?,
        9 Comparing horizons, 10 Many tests, 11 Reading a lab report, 12 Glossary.
        """
    )
    return


@app.cell
def _(SIZES, compute_signal, sample_levels, synthetic_panel):
    # One synthetic market shared by sections 1 to 3: persistent winners and losers are planted
    # (drift_dispersion), so 12-1 momentum has a positive rank IC. See evaluation/synthetic.py.
    TOLERANCE_DAYS = 7  # LabSpec.bar_tolerance_days default
    panel = synthetic_panel(SIZES.names, SIZES.years, seed=7, sectors=4, drift_dispersion=0.1)
    levels = sample_levels(panel, TOLERANCE_DAYS)
    momentum = compute_signal("mom_12_1", panel, TOLERANCE_DAYS)
    sig_arr, lev_arr = momentum.to_numpy(dtype=float), levels.to_numpy(dtype=float)
    return TOLERANCE_DAYS, lev_arr, levels, momentum, panel, sig_arr


@app.cell
def _(mo):
    h_demo = mo.ui.slider(1, 12, value=3, label="horizon h (months)", show_value=True)
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-1"></a>
        ## 1. What the lab asks

        **The question.** If at the end of a month we rank stocks by some *signal* (say, how much
        each rose over the last year), do the stocks ranked high go on to beat the ones ranked low
        over the following `h` months?

        The lab answers it on a **panel**: many stocks at once, observed on many **formation dates**
        (the last trading day of each month). At each formation date `t`:

        1. compute each stock's signal from data up to `t` only (a *fundamental* signal such as
           `earnings_yield` uses only the statements already filed or, if the filing date is unknown,
           90 days past the period end by `t`, over the market cap on `t`; the two *profitability*
           signals, `gross_profitability` (gross profit over total assets) and `roic_pretax_mean` (the
           production mean pre-tax ROIC), use the same known-on-`t` statements but divide by no market
           cap, so a price move leaves them unchanged);
        2. look at the **forward return** over the next `h` months,
           $r_{i,t\to t+h} = \dfrac{P_{i,t+h}}{P_{i,t}} - 1$, with $P$ the total-return index
           (dividends reinvested);
        3. ask how well the signal's ordering across stocks matches the ordering of forward returns.

        **Why a cross-section** (many names on one date)? Market-wide moves hit every stock at once
        and are unrelated to the signal. Comparing stocks *with their peers on the same date*
        removes them, so what is left is whether the signal sorts winners from losers. A single date
        is noisy, so the lab repeats the comparison on every formation date and looks at the average
        (sections 3 and 4).

        Pick a horizon; it is used in sections 1 to 3.
        """
            ),
            h_demo,
        ]
    )
    return (h_demo,)


@app.cell
def _(TOLERANCE_DAYS, alt, forward_returns, h_demo, lev_arr, levels, mo, np, panel, pd):
    _h = h_demo.value
    _fwd = forward_returns(lev_arr, _h)
    _i = 24  # the formation date of the worked example
    _ok = np.where(np.isfinite(lev_arr[_i]) & np.isfinite(_fwd[_i]))[0]
    _j = int(_ok[0])
    _symbol, _t0, _t1 = levels.columns[_j], levels.index[_i], levels.index[_i + _h]
    _p0, _p1 = lev_arr[_i, _j], lev_arr[_i + _h, _j]

    _shown = [c for c in panel.tr.columns[:200] if panel.tr[c].loc[_t0:_t1].notna().all()][:6]
    _daily = panel.tr[_shown].iloc[::5].reset_index(names="date").melt("date", var_name="symbol")
    _daily["indexed"] = _daily["value"] / _daily.groupby("symbol")["value"].transform("first")
    _lines = (
        alt.Chart(_daily)
        .mark_line(opacity=0.8)
        .encode(
            x=alt.X("date:T", title="date"),
            y=alt.Y(
                "indexed:Q", title="total-return index (first bar = 1)", scale=alt.Scale(type="log")
            ),
            color=alt.Color("symbol:N", title="stock"),
        )
    )
    _marks = (
        alt.Chart(
            pd.DataFrame({"date": [_t0, _t1], "what": ["formation date t", f"t + {_h} months"]})
        )
        .mark_rule(strokeDash=[4, 3], color="black")
        .encode(x="date:T", tooltip="what:N")
    )
    mo.vstack(
        [
            mo.md(
                f"""
                **Worked example.** Stock `{_symbol}` at the formation date {_t0:%d %b %Y} has total-return
                index {_p0:,.2f}. {_h} months later ({_t1:%d %b %Y}) it is {_p1:,.2f}. The forward return is
                {_p1:,.2f} / {_p0:,.2f} - 1 = **{_p1 / _p0 - 1:+.1%}**; the lab's `forward_returns` gives
                {_fwd[_i, _j]:+.1%}. This panel has {len(levels)} formation dates and {levels.shape[1]} names;
                the last {_h} dates have no forward return yet.

                Figure: six stocks' total-return indices (log scale), with the formation date and the
                end of the horizon marked.
                """
            ),
            _lines + _marks,
        ]
    )
    return


@app.cell
def _(mo):
    t_demo = mo.ui.slider(14, 36, value=24, label="formation date (row number)", show_value=True)
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-2"></a>
        ## 2. Ranking within peers

        **Plain words.** A signal's raw value (a momentum of 40 %) means little on its own. The lab
        replaces it with a **peer percentile**: where the stock stands among the stocks present
        that date, 0 for the lowest signal and 1 for the highest. Forward returns get the same
        treatment, so one wild return cannot dominate.

        **Formula.** With $r$ the rank of a stock among $n$ present names (ties share the average
        rank): $\text{pct} = \dfrac{r - 1}{n - 1}$. Stocks are then cut into
        **buckets** (quartiles by default): $\min(\lfloor \text{pct}\cdot q\rfloor,\; q-1)$, bucket 0
        the bottom and $q-1$ the top.

        Two summaries of one date use the buckets:

        - the **quartile spread**: mean forward return of the top bucket minus the bottom bucket;
        - the **top excess**: top bucket minus the mean of all names, the long-only view (a
          long-only investor holds the top and is judged against the market, not against a short
          position).

        Pick a formation date.
        """
            ),
            t_demo,
        ]
    )
    return (t_demo,)


@app.cell
def _(
    alt,
    bucket_means,
    bucket_of,
    forward_returns,
    h_demo,
    lev_arr,
    levels,
    mo,
    np,
    pd,
    peer_percentile,
    present_mean,
    sig_arr,
    t_demo,
):
    _h, _i = h_demo.value, t_demo.value
    _fwd = forward_returns(lev_arr, _h)[_i : _i + 1]
    _sig = sig_arr[_i : _i + 1]
    _both = np.isfinite(_fwd) & np.isfinite(_sig)
    _pct = peer_percentile(np.where(_both, _sig, np.nan))
    _bucket = bucket_of(_pct, 4)
    _means = bucket_means(_pct, _fwd, 4)[0]
    _all = present_mean(_pct, _fwd)[0]
    _names = ["Q1 (bottom)", "Q2", "Q3", "Q4 (top)"]
    _df = pd.DataFrame(
        {
            "peer percentile of signal": _pct[0][_both[0]],
            f"forward {_h}m return (%)": 100 * _fwd[0][_both[0]],
            "bucket": [_names[int(b)] for b in _bucket[0][_both[0]]],
        }
    )
    _chart = (
        alt.Chart(_df)
        .mark_circle(size=60, opacity=0.8)
        .encode(
            x=alt.X("peer percentile of signal:Q", scale=alt.Scale(domain=[0, 1])),
            y=alt.Y(f"forward {_h}m return (%):Q"),
            color=alt.Color("bucket:N", sort=_names, title="bucket"),
        )
    )
    mo.vstack(
        [
            mo.md(
                f"""
                **Worked example, {levels.index[_i]:%b %Y}.** {int(_both.sum())} names have both a signal
                and a {_h}-month forward return. Mean forward return by bucket, bottom to top:
                {", ".join(f"{m:+.1%}" for m in _means)}. So the **spread** is
                {_means[3] - _means[0]:+.1%} and the **top excess** is {_means[3]:+.1%} - {_all:+.1%} =
                **{_means[3] - _all:+.1%}**.

                One date proves little: move the date slider and watch the spread change sign.
                """
            ),
            _chart,
        ]
    )
    return


@app.cell
def _(mo):
    outlier_pct = mo.ui.slider(
        0, 1000, step=100, value=400, label="outlier return (%)", show_value=True
    )
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-3"></a>
        ## 3. Rank IC

        **Plain words.** The **information coefficient (IC)** of a date is the correlation between the
        signal and the forward return across the stocks. The lab uses the **rank IC**: correlate the
        *peer percentiles* of the two (this is the Spearman correlation), not the raw values. It
        measures "does the ordering agree", and a single freak return cannot swing it.

        **Formula.** On one date, over the stocks with both values,
        $\text{IC} = \text{corr}\big(\text{pct}(\text{signal}),\ \text{pct}(\text{forward return})\big)$,
        between -1 and 1, absent if fewer than 20 names have both.

        **Spearman against Pearson.** Take the date chosen in section 2 and replace one
        stock's forward return by an outlier (the stock with the lowest signal gets the return below).
        """
            ),
            outlier_pct,
        ]
    )
    return (outlier_pct,)


@app.cell
def _(forward_returns, h_demo, lev_arr, levels, mo, np, outlier_pct, rank_ic, sig_arr, t_demo):
    _h, _i = h_demo.value, t_demo.value
    _fwd = forward_returns(lev_arr, _h)[_i].copy()
    _sig = sig_arr[_i]
    _both = np.isfinite(_fwd) & np.isfinite(_sig)
    _worst = np.where(_both)[0][np.argmin(_sig[_both])]
    _bad = _fwd.copy()
    _bad[_worst] = outlier_pct.value / 100

    def _both_correlations(f: np.ndarray) -> tuple[float, float]:
        ok = np.isfinite(f) & np.isfinite(_sig)
        return (
            float(np.corrcoef(_sig[ok], f[ok])[0, 1]),
            float(rank_ic(_sig[None], f[None], min_n=2)[0]),
        )

    _p0, _s0 = _both_correlations(_fwd)
    _p1, _s1 = _both_correlations(_bad)
    mo.md(
        f"""
        | {levels.index[_i]:%b %Y}, h = {_h} | Pearson (raw values) | Spearman = **rank IC** |
        |---|---|---|
        | as observed | {_p0:+.3f} | {_s0:+.3f} |
        | one stock's return set to {outlier_pct.value:+.0f} % | {_p1:+.3f} | {_s1:+.3f} |

        The raw correlation is moved by one stock; the rank IC barely moves because that stock is still just
        "the highest return", one rank away from where it was.
        """
    )
    return


@app.cell
def _(alt, forward_returns, h_demo, lev_arr, levels, mo, np, pd, rank_ic, sig_arr):
    _h = h_demo.value
    _fwd = forward_returns(lev_arr, _h)
    ic_series = pd.Series(rank_ic(sig_arr, _fwd), index=levels.index).dropna()
    _names = int(np.nanmedian((np.isfinite(sig_arr) & np.isfinite(_fwd)).sum(axis=1)))
    _df = ic_series.rename("rank IC").rename_axis("formation date").reset_index()
    _line = (
        alt.Chart(_df)
        .mark_line(point=True)
        .encode(x="formation date:T", y=alt.Y("rank IC:Q", title="rank IC (per date)"))
    )
    _mean_rule = (
        alt.Chart(pd.DataFrame({"y": [ic_series.mean()]}))
        .mark_rule(color="firebrick")
        .encode(y="y:Q")
    )
    _hist = (
        alt.Chart(_df)
        .mark_bar()
        .encode(
            x=alt.X("rank IC:Q", bin=alt.Bin(maxbins=25), title="rank IC"),
            y=alt.Y("count()", title="dates"),
        )
    )
    mo.vstack(
        [
            mo.md(
                f"""
                **The IC series.** Repeating the comparison on every formation date gives a series of ICs
                (here {len(ic_series)} dates, h = {_h}, 12-1 momentum on the synthetic panel). Red line: the
                mean IC, **{ic_series.mean():+.3f}**.

                **Why one date is noise.** With about N = {_names} names and no skill at all, one date's IC varies
                by about $1/\\sqrt{{N}}$ = {1 / np.sqrt(_names):.3f}. The spread of the actual series is
                {ic_series.std():.3f}, against a mean of {ic_series.mean():+.3f}; {(ic_series < 0).mean():.0%} of
                the dates have an IC of the wrong sign. A single date can say almost anything. The evidence is in
                the **mean over dates**: if the signal works, the ICs lean the same way date after date, and the
                question becomes whether that lean is big compared with its own noise. That is the t-statistic of
                section 4.
                """
            ),
            _line + _mean_rule,
            _hist,
        ]
    )
    return (ic_series,)


@app.cell
def _(mo):
    n_sim = mo.ui.slider(10, 240, step=10, value=60, label="number of dates n", show_value=True)
    mo.md(
        r"""
        <a id="sec-4"></a>
        ## 4. The t-statistic

        **Plain words.** The **mean** IC is a number; the **standard error** says how far a mean of
        that many noisy dates typically lands from the truth. The **t-statistic** is their ratio: how many
        standard errors the mean sits from zero.

        **Formula.** For a series $x_1,\dots,x_n$ (the per-date ICs):
        $\bar x = \tfrac1n\sum x_t$, $\;\text{se} = s/\sqrt n$ with $s$ the sample standard
        deviation, and the **naive t** $= \bar x / \text{se}$. It is "naive" because it assumes the dates
        are independent (section 5 shows that is false for overlapping returns).
        """
    )
    return (n_sim,)


@app.cell
def _(ic_series, mo, naive_t, np, stats):
    _x = ic_series.to_numpy()
    _n, _t = len(_x), naive_t(_x)
    _se = _x.std(ddof=1) / np.sqrt(_n)
    mo.md(
        f"""
        **Worked example** (the IC series of section 3). n = {_n}, mean = {_x.mean():+.4f},
        s = {_x.std(ddof=1):.4f}, so se = {_se:.4f} and the naive t is {_x.mean():+.4f} / {_se:.4f} =
        **{_t:+.2f}** (the lab's `naive_t` says {_t:+.2f}). Under the hypothesis "the signal has no skill"
        (true mean IC = 0) a t this far from zero is rare. A **p-value** is how rare: the probability, if there
        were no effect, of a |t| at least this large. Here p = {2 * stats.t.sf(abs(_t), _n - 1):.2g} (from Student
        t with n - 1 degrees of freedom).

        **A 5 % test** rejects "no effect" when p < 0.05, that is when |t| exceeds a
        **critical value**: {stats.t.isf(0.025, _n - 1):.2f} for this n (about 1.96 for large n). If
        the null is true, 5 % of experiments still reject it by chance (a false positive). A good test keeps that rate at
        its nominal 5 %: it "holds its size".
        """
    )
    return


@app.cell
def _(SIZES, density_chart, mo, n_sim, naive_t, np, rule, stats):
    _n = n_sim.value
    _rng = np.random.default_rng(4)
    _t = np.array([naive_t(_rng.standard_normal(_n)) for _ in range(SIZES.hist_reps)])
    _crit = stats.t.isf(0.025, _n - 1)
    _chart = density_chart(
        _t,
        {"N(0, 1)": stats.norm.pdf, f"Student t, {_n - 1} dof": lambda x: stats.t.pdf(x, _n - 1)},
        "naive t under no effect",
        -5,
        5,
    ) + rule(1.96, "1.96")
    mo.vstack(
        [
            mo.md(
                f"""
                **Sampling distribution under no effect.** The histogram is the naive t of
                {SIZES.hist_reps:,} simulated series of n = {_n} independent standard-normal values
                (true mean zero). It follows Student's t with n - 1 degrees of freedom (a little
                wider than the normal when n is small, nearly equal when n is large). The 5 % test
                rejected {np.mean(np.abs(_t) > 1.96):.1%} of them at 1.96 and
                {np.mean(np.abs(_t) > _crit):.1%} at the Student critical value {_crit:.2f}. Slide n to see the
                two curves merge.
                """
            ),
            n_sim,
            _chart,
        ]
    )
    return


@app.cell
def _(SIZES, mo):
    phi_slider = mo.ui.slider(
        0.0, 0.95, step=0.05, value=0.9, label="signal persistence phi", show_value=True
    )
    n_dates_slider = mo.ui.slider(
        60, 300, step=30, value=SIZES.null_dates, label="dates n", show_value=True
    )
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-5"></a>
        ## 5. Overlapping returns and autocorrelation

        **The problem.** On monthly formation dates, the 12-month forward returns of January and
        February share 11 of their 12 months, so the two ICs are nearly the same number. In general
        `h`-month returns on monthly dates share `h - 1` months. The per-date ICs are then
        **autocorrelated**: neighbouring dates are not independent pieces of evidence. A mean
        over 120 such dates carries much less information than 120 independent ones, but the naive t
        counts all 120. It is too eager, and it rejects true nulls too often.

        The simulation below follows research/signal-lab-inference.md (check 1): monthly returns are
        independent of the signal, so the true IC is zero. The signal is an AR(1) with persistence
        `phi` per stock (a signal such as 12-month momentum changes slowly, so `phi` is high). The IC
        series come from the lab's `forward_returns` and `rank_ic`.
        """
            ),
            mo.hstack([phi_slider, n_dates_slider]),
        ]
    )
    return n_dates_slider, phi_slider


@app.cell
def _(SIZES, n_dates_slider, null_study, phi_slider):
    H_STUDY = (1, 2, 3, 6, 9, 12)
    study5 = null_study(
        n_dates_slider.value,
        H_STUDY,
        SIZES.null_reps,
        SIZES.null_names,
        phi_slider.value,
        seed=5,
    )
    return H_STUDY, study5


@app.cell
def _(H_STUDY, acf, alt, mo, np, pd, study5):
    _lags = 18
    _df = pd.DataFrame(
        [
            {"lag (dates)": k + 1, "mean autocorrelation": v, "horizon": f"h = {h}"}
            for h in (1, 3, 6, 12)
            for k, v in enumerate(np.mean([acf(x, _lags) for x in study5[h]], axis=0))
        ]
    )
    _chart = (
        alt.Chart(_df)
        .mark_line(point=True)
        .encode(
            x=alt.X("lag (dates):Q", title="lag (months between formation dates)"),
            y=alt.Y("mean autocorrelation:Q", title="IC series autocorrelation"),
            color=alt.Color("horizon:N", title=None, sort=[f"h = {h}" for h in H_STUDY]),
        )
    )
    mo.vstack(
        [
            mo.md(
                f"""
                **Autocorrelation of the IC series** (average over {len(study5[1])} simulated series
                with no skill). At h = 1 the ICs of different months are close to independent. With longer
                horizons the autocorrelation at lag 1 is high and decays over about `h` months, exactly the
                shared months.
                """
            ),
            _chart,
        ]
    )
    return


@app.cell
def _(mo):
    h_slider = mo.ui.slider(1, 12, value=6, label="horizon h (months)", show_value=True)
    h_slider
    return (h_slider,)


@app.cell
def _(H_STUDY, alt, h_slider, mo, naive_t, np, pd, study5):
    _rates = {h: float(np.mean([abs(naive_t(x)) > 1.96 for x in study5[h]])) for h in H_STUDY}
    _df = pd.DataFrame({"h": [f"{h}" for h in _rates], "false positives": list(_rates.values())})
    _df["selected"] = _df["h"] == str(h_slider.value)
    _bars = (
        alt.Chart(_df)
        .mark_bar()
        .encode(
            x=alt.X(
                "h:N",
                title="horizon h (months)",
                sort=[str(h) for h in H_STUDY],
                axis=alt.Axis(labelAngle=0),
            ),
            y=alt.Y(
                "false positives:Q",
                title="share of null series with |naive t| > 1.96",
                axis=alt.Axis(format="%"),
            ),
            color=alt.condition("datum.selected", alt.value("firebrick"), alt.value("steelblue")),
        )
    )
    _nominal = alt.Chart(pd.DataFrame({"y": [0.05]})).mark_rule(strokeDash=[4, 3]).encode(y="y:Q")
    _near = min(_rates, key=lambda h: abs(h - h_slider.value))
    mo.vstack(
        [
            mo.md(
                f"""
                **False-positive rate of the naive t** when there is no skill (slider picks the nearest simulated
                horizon, h = {_near}): **{_rates[_near]:.0%}** of series reject at 1.96, against the nominal 5 %
                (dashed). The rate climbs with `h`. The research note measured 22 to 50 % at h >= 3
                (signal-lab-inference.md, check 1); the lab therefore prints the naive t only as a foil.
                Lower the persistence `phi` above and the damage shrinks: overlap hurts most
                when the signal is persistent.
                """
            ),
            _bars + _nominal,
        ]
    )
    return


@app.cell
def _(mo):
    lag_slider = mo.ui.slider(1, 24, value=6, label="lags L", show_value=True)
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-6"></a>
        ## 6. Newey-West

        **Plain words.** If neighbouring dates move together, the variance of their mean is larger
        than $s^2/n$. The **Newey-West (HAC) standard error** (HAC: heteroskedasticity and
        autocorrelation consistent) adds the autocovariances back, down-weighting the distant ones.

        **Formula.** With $e_t = x_t - \bar x$ and $\hat\gamma_k = \tfrac1n\sum_{t>k} e_t e_{t-k}$:

        $$\hat S = \hat\gamma_0 + 2\sum_{k=1}^{L}\Big(1-\frac{k}{L+1}\Big)\hat\gamma_k$$

        $$t_{NW} = \frac{\bar x}{\sqrt{\hat S / n}}$$

        The weights $1 - k/(L+1)$ are the **Bartlett** kernel: lag 1 counts almost fully, lag $L$ barely.
        With $L = 0$ it is the naive t. $L$ is the **lag** (the number of autocovariances), and
        $S = L + 1$ is called the **bandwidth**.
        """
            ),
            lag_slider,
        ]
    )
    return (lag_slider,)


@app.cell
def _(alt, lag_slider, mo, newey_west_t, np, pd, study5):
    _L = lag_slider.value
    _w = pd.DataFrame({"lag k": range(_L + 1)})
    _w["weight"] = [1.0] + [1 - k / (_L + 1) for k in range(1, _L + 1)]
    _chart = (
        alt.Chart(_w)
        .mark_bar()
        .encode(
            x=alt.X("lag k:O", title="lag k"),
            y=alt.Y("weight:Q", title="Bartlett weight", scale=alt.Scale(domain=[0, 1])),
        )
    )
    # A by-hand variance from these weights must equal the kernel's, or this figure is stale.
    _x = study5[6][0]
    _e = _x - _x.mean()
    _n = len(_x)
    _s = sum(
        (1.0 if k == 0 else 2 * w) * float(_e[k:] @ _e[: _n - k]) / _n
        for k, w in zip(_w["lag k"], _w["weight"], strict=True)
    )
    _by_hand = float(_x.mean() / np.sqrt(_s / _n))
    _kernel = newey_west_t(_x, _L, small_sample=False)
    mo.vstack(
        [
            mo.md(
                f"""
                **Weights for L = {_L}.** Check against the code: on one simulated IC series, the t built by hand
                from these weights is {_by_hand:.4f}; the lab's `newey_west_t` gives {_kernel:.4f}
                ({"they agree" if np.isclose(_by_hand, _kernel) else "THEY DISAGREE: this figure is out of date"}).
                """
            ),
            _chart,
        ]
    )
    return


@app.cell
def _(llsw_nw_lag, mo, pd):
    _ns = [36, 72, 144, 288, 480]
    _table = pd.DataFrame(
        {f"h = {h}": [llsw_nw_lag(n, h) for n in _ns] for h in (1, 3, 6, 12)},
        index=pd.Index(_ns, name="n dates"),
    )
    mo.vstack(
        [
            mo.md(
                r"""
                **How many lags?** The lab uses the Lazarus-Lewis-Stock-Watson (2018, "LLSW") rule
                $S = \max(\lceil 1.3\sqrt n\,\rceil,\ h)$ and lags $L = S - 1$ (kept between 1 and
                n - 1). The `h` floor is the lab's own **overlap safeguard**: with `h`-month returns the
                autocorrelation reaches `h - 1` lags, so at least that many are always included
                (research/signal-lab-inference.md, section 3). Lags used by `llsw_nw_lag(n, h)`:
                """
            ),
            _table,
        ]
    )
    return


@app.cell
def _(FIXED_B_REPS, mo):
    n_fixed_b = mo.ui.slider(24, 288, step=24, value=120, label="dates n", show_value=True)
    h_fixed_b = mo.ui.slider(1, 12, value=6, label="horizon h", show_value=True)
    mo.vstack(
        [
            mo.md(
                f"""
        **Why 1.96 is still too lenient.** Even with the right lags, the NW t estimates its own
        denominator from a short series, and that makes it fluctuate more than a normal variable. Reading it
        against 1.96 over-rejects (section 8 measures by how much). The fix is **fixed-b** inference: take
        the reference distribution from simulation of the *same* estimator with the same $n$ and $L$.
        The lab simulates `{FIXED_B_REPS:,}` independent normal series through `newey_west_t`
        and uses the 95th percentile of the simulated $|t|$ as the critical value
        (`nw_fixed_b_null`, `nw_fixed_b_crit`); its p-value counts how many simulated $|t|$ exceed the
        observed one (`nw_fixed_b_p`).
        """
            ),
            mo.hstack([n_fixed_b, h_fixed_b]),
        ]
    )
    return h_fixed_b, n_fixed_b


@app.cell
def _(
    density_chart,
    h_fixed_b,
    llsw_nw_lag,
    mo,
    n_fixed_b,
    nw_fixed_b_crit,
    nw_fixed_b_null,
    rule,
    stats,
):
    _n, _h = n_fixed_b.value, h_fixed_b.value
    _lag = llsw_nw_lag(_n, _h)
    _null = nw_fixed_b_null(_n, _lag)
    _crit = nw_fixed_b_crit(_n, _lag)
    _chart = (
        density_chart(
            _null,
            {"|N(0, 1)|": lambda x: 2 * stats.norm.pdf(x)},
            "|Newey-West t| under no effect",
            0,
            5,
        )
        + rule(1.96, "1.96", align="right")
        + rule(_crit, f"fixed-b {_crit:.2f}", color="seagreen", align="left")
    )
    mo.vstack(
        [
            mo.md(
                f"""
                **Simulated null for n = {_n}, h = {_h}** (lags L = {_lag}). The histogram is
                $|t_{{NW}}|$ over {len(_null):,} simulated series: heavier-tailed than the half-normal curve. Its 5 %
                critical value is **{_crit:.2f}** (green), not 1.96 (red).
                """
            ),
            _chart,
        ]
    )
    return


@app.cell
def _(SIZES, alt, llsw_nw_lag, mo, nw_fixed_b_crit, pd):
    _rows = [
        {"n": n, "critical value": nw_fixed_b_crit(n, llsw_nw_lag(n, 6))} for n in SIZES.crit_grid
    ]
    _line = (
        alt.Chart(pd.DataFrame(_rows))
        .mark_line(point=True)
        .encode(
            x=alt.X("n:Q", title="dates n"),
            y=alt.Y(
                "critical value:Q",
                title="5 % critical value of |t_NW|",
                scale=alt.Scale(zero=False),
            ),
        )
    )
    _ref = (
        alt.Chart(pd.DataFrame({"y": [1.96]}))
        .mark_rule(strokeDash=[4, 3], color="firebrick")
        .encode(y="y:Q")
    )
    mo.vstack(
        [
            mo.md(
                """
                **The critical value against n** (h = 6). It falls toward 1.96 as n grows (a long series estimates
                its variance well) but is clearly above it for the 100 to 300 dates a lab run has.
                """
            ),
            _line + _ref,
        ]
    )
    return


@app.cell
def _(mo):
    n_basis = mo.ui.slider(24, 288, step=24, value=120, label="dates n", show_value=True)
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-7"></a>
        ## 7. EWC

        **Plain words.** The lab's **headline** test is the **equal-weighted cosine (EWC)** test of LLSW (2018).
        Instead of adding autocovariances, it projects the demeaned series on a few slow cosine waves
        and averages their squared sizes. Slow waves are where autocorrelated noise lives, so
        the squared projections estimate the **long-run variance** (the variance of the mean that
        accounts for autocorrelation) directly.

        **Formula.** With $e_t = x_t - \bar x$, the number of waves $\nu = \lfloor 0.4\, n^{2/3}\rfloor$:

        $$\Lambda_j = \sqrt{\tfrac{2}{n}}\sum_{t=1}^{n}\cos\!\Big(\frac{\pi j (t-\tfrac12)}{n}\Big) e_t,\qquad j=1,\dots,\nu$$

        $$\hat\omega = \frac1\nu\sum_{j=1}^{\nu}\Lambda_j^2,\qquad t_{EWC} = \frac{\bar x}{\sqrt{\hat\omega/n}}$$

        **Why Student $t_\nu$.** $\nu$ is the number of squared projections that were averaged. With so few
        pieces the denominator is itself noisy, and the exact reference distribution (for normal data) is Student's
        $t$ with $\nu$ degrees of freedom: heavier tails than the normal, with no simulation needed.
        """
            ),
            n_basis,
        ]
    )
    return (n_basis,)


@app.cell
def _(alt, ewc_dof, math, mo, n_basis, np, pd, stats):
    _n = n_basis.value
    _nu = ewc_dof(_n)
    _t = np.arange(1, _n + 1)
    _basis = pd.concat(
        [
            pd.DataFrame(
                {"t": _t, "value": np.cos(math.pi * j * (_t - 0.5) / _n), "wave j": f"{j:02d}"}
            )
            for j in range(1, _nu + 1)
        ]
    )
    _waves = (
        alt.Chart(_basis)
        .mark_line()
        .encode(
            x=alt.X("t:Q", title="date number t"),
            y=alt.Y("value:Q", title="cos(pi j (t - 1/2) / n)"),
            color=alt.Color("wave j:N", legend=alt.Legend(columns=2)),
        )
    )
    _grid = np.linspace(-5, 5, 300)
    _pdfs = pd.concat(
        [
            pd.DataFrame({"x": _grid, "density": stats.norm.pdf(_grid), "curve": "N(0, 1)"}),
            pd.DataFrame(
                {"x": _grid, "density": stats.t.pdf(_grid, _nu), "curve": f"Student t, {_nu} dof"}
            ),
        ]
    )
    _tails = (
        alt.Chart(_pdfs)
        .mark_line()
        .encode(x=alt.X("x:Q", title="t"), y="density:Q", color=alt.Color("curve:N", title=None))
    )
    mo.vstack(
        [
            mo.md(
                f"""
                **The basis for n = {_n}.** `ewc_dof({_n})` gives nu = **{_nu}** waves, the figure draws all of them
                (j = 1 is half a cosine period over the sample, higher j oscillate faster). Only the slow
                waves are used: they capture persistent swings, the thing that makes neighbouring dates alike.

                **Reference distribution.** The 5 % critical value is
                **{stats.t.isf(0.025, _nu):.2f}** for Student t with {_nu} dof, against 1.96 for the normal.
                """
            ),
            _waves,
            _tails,
        ]
    )
    return


@app.cell
def _(alt, ewc_dof, ewc_p, ewc_t, ic_series, math, mo, naive_t, np, pd, stats):
    _x = ic_series.to_numpy()
    _n, _nu = len(_x), ewc_dof(len(ic_series))
    _e = _x - _x.mean()
    _t = np.arange(1, _n + 1)
    _lam = np.array(
        [
            math.sqrt(2 / _n) * float(np.cos(math.pi * j * (_t - 0.5) / _n) @ _e)
            for j in range(1, _nu + 1)
        ]
    )
    _omega = float(np.mean(_lam**2))
    _by_hand = float(_x.mean() / math.sqrt(_omega / _n))
    _kernel = ewc_t(_x, _nu)
    _df = pd.DataFrame({"j": np.arange(1, _nu + 1), "squared projection": _lam**2})
    _bars = (
        alt.Chart(_df)
        .mark_bar()
        .encode(
            x=alt.X("j:O", title="wave j", axis=alt.Axis(labelAngle=0)),
            y=alt.Y("squared projection:Q", title="Lambda_j squared"),
        )
    )
    _mean_rule = (
        alt.Chart(pd.DataFrame({"y": [_omega]})).mark_rule(color="firebrick").encode(y="y:Q")
    )
    mo.vstack(
        [
            mo.md(
                f"""
                **Worked example** (the IC series of section 3, n = {_n}, nu = {_nu}). The bars are the squared
                projections $\\Lambda_j^2$; their mean, the red line, is $\\hat\\omega$ =
                {_omega:.5f}. Then t = {_x.mean():+.4f} / sqrt({_omega:.5f} / {_n}) =
                **{_by_hand:+.2f}** (the lab's `ewc_t` gives {_kernel:+.2f}:
                {"they agree" if np.isclose(_by_hand, _kernel) else "THEY DISAGREE: this example is out of date"}).
                The p-value from Student t with {_nu} dof is **{ewc_p(_kernel, _nu):.3g}**.
                For comparison, the naive t of the same series is {naive_t(_x):+.2f}: with overlapping returns it is larger, because it counts every date as independent.
                """
            ),
            _bars + _mean_rule,
        ]
    )
    return


@app.cell
def _(mo):
    full_toggle = mo.ui.switch(
        label="full size (the research note's: 500 reps, 150 names, n = 144 and 288)"
    )
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-8"></a>
        ## 8. Do the tests hold their size?

        A good 5 % test, fed data with no effect, rejects about 5 % of the time. This is check 2
        of research/signal-lab-inference.md in small. The null design is that of section 5 (an AR(1) signal
        with persistence 0.9, returns independent of it, true IC = 0). On each simulated IC series the four
        tests are:

        - **naive t** against 1.96 (`naive_t`);
        - **Newey-West t** against 1.96 (`newey_west_t` with the lab's lags `llsw_nw_lag`, no small-sample factor);
        - **Newey-West t, fixed-b** p < 0.05 (`nw_fixed_b_p`);
        - **EWC t**, p < 0.05 from Student $t_\nu$ (`ewc_t`, `ewc_p`): the lab's headline.

        The default sizes run in seconds and are noisy (the rates have a standard error of a few
        percentage points); switch to the full size to reproduce the note's numbers (about half a minute).
        """
            ),
            full_toggle,
        ]
    )
    return (full_toggle,)


@app.cell
def _(
    SIZES,
    alt,
    ewc_dof,
    ewc_p,
    ewc_t,
    full_toggle,
    llsw_nw_lag,
    mo,
    naive_t,
    newey_west_t,
    np,
    null_study,
    nw_fixed_b_p,
    pd,
):
    _full = full_toggle.value
    _reps, _names = (500, 150) if _full else (SIZES.null_reps, SIZES.null_names)
    _sizes = (144, 288) if _full else (SIZES.null_dates,)
    _hs = (1, 3, 6, 12)
    _rows = []
    for _n in _sizes:
        _study = null_study(_n, _hs, _reps, _names, 0.9, seed=8)
        _nu = ewc_dof(_n)
        for _h in _hs:
            _lag = llsw_nw_lag(_n, _h)
            _naive = [naive_t(x) for x in _study[_h]]
            _nw = [newey_west_t(x, _lag, small_sample=False) for x in _study[_h]]
            _ewc = [ewc_t(x, _nu) for x in _study[_h]]
            for _name, _flags in {
                "naive t, 1.96": [abs(t) > 1.96 for t in _naive],
                "Newey-West, 1.96": [abs(t) > 1.96 for t in _nw],
                "Newey-West, fixed-b": [nw_fixed_b_p(t, _n, _lag) < 0.05 for t in _nw],
                "EWC, Student t": [ewc_p(t, _nu) < 0.05 for t in _ewc],
            }.items():
                _rows.append(
                    {"n": _n, "h": _h, "test": _name, "false-positive rate": float(np.mean(_flags))}
                )
    size_table = pd.DataFrame(_rows)
    _lines = (
        alt.Chart(size_table)
        .mark_line(point=True)
        .encode(
            x=alt.X("h:O", title="horizon h (months)", axis=alt.Axis(labelAngle=0)),
            y=alt.Y(
                "false-positive rate:Q", axis=alt.Axis(format="%"), title="rejects a true null"
            ),
            color=alt.Color("test:N", title=None),
        )
    )
    _nominal = (
        alt.Chart(pd.DataFrame({"n": _sizes, "y": 0.05}))
        .mark_rule(strokeDash=[4, 3])
        .encode(y="y:Q")
    )
    _chart = alt.layer(_lines, _nominal, data=size_table).facet(
        column=alt.Column("n:O", title="dates n")
    )
    _wide = size_table.pivot_table(index=["n", "h"], columns="test", values="false-positive rate")
    mo.vstack(
        [
            mo.md(
                f"""
                **Rejection rates** ({_reps} replications, {_names} names; nominal 5 %, dashed). Reading across
                `h`: the naive t is far off from h = 3; Newey-West against 1.96 improves but still over-rejects
                at long horizons; the fixed-b critical value and the EWC test sit closer to 5 % (the default run is noisy; the full size settles it).
                """
            ),
            _chart,
            _wide.round(3),
        ]
    )
    return (size_table,)


@app.cell
def _(mo):
    effect_ic = mo.ui.slider(
        0.02, 0.3, step=0.02, value=0.1, label="planted IC at month 3", show_value=True
    )
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-9"></a>
        ## 9. Comparing horizons

        **The trap.** A 12-month IC and a 1-month IC are *not on the same scale*. The 12-month return mixes
        twelve months of other news, which dilutes the correlation with a signal that predicts one of those
        months. A raw "IC at 12m is smaller than at 3m, so the signal decays" is partly a scale artefact.

        **The lab's remedy: the one-month-return profile.** For `k = 1..12`, correlate the signal at `t`
        with the **single-month** return of month `t + k` (`forward_returns(levels, 1, skip=k - 1)`). Each `k` is
        on the same per-month scale, no `k` overlaps another, and the running sum is the
        **cumulative IC** (design/finance/evaluation.md, Horizon profile). The data below are
        planted: the signal predicts the return of month 3 and nothing else.
        """
            ),
            effect_ic,
        ]
    )
    return (effect_ic,)


@app.cell
def _(
    LabSpec,
    SIZES,
    alt,
    date,
    effect_ic,
    evaluate_profile,
    evaluate_signal,
    mo,
    np,
    pd,
):
    _rng = np.random.default_rng(9)
    _t, _n, _vol, _k0 = SIZES.planted_dates, SIZES.planted_names, 0.06, 3
    _z = _rng.standard_normal((_t, _n))  # the signal: iid across dates, no persistence
    _eps = _rng.standard_normal((_t, _n))
    _rho = effect_ic.value
    _logret = _vol * _eps
    _logret[_k0:] += _vol * _rho / np.sqrt(1 - _rho**2) * _z[:-_k0]
    _dates = pd.date_range("2000-01-31", periods=_t, freq="ME")
    _cols = [f"S{i:03d}" for i in range(_n)]
    _signal = pd.DataFrame(_z, index=_dates, columns=_cols)
    _levels = pd.DataFrame(np.exp(np.cumsum(_logret, axis=0)), index=_dates, columns=_cols)
    _spec = LabSpec.model_validate(
        {
            "markets": [
                {
                    "name": "PLANTED",
                    "calendar_mic": "XNYS",
                    "symbols": ["x"],
                    "cost": {"buy_bps": 0, "sell_bps": 0},
                }
            ],
            "signals": ["mom_12_1"],  # a label only: the signal here is planted, not momentum
            "horizons": [1, 3, 6, 12],
            "rankings": ["market"],
            "history_start": date(2000, 1, 1),
            "formation_start": date(2000, 1, 1),
            "profile_months": 12,
        }
    )
    _kwargs = {"spec": _spec, "market": _spec.markets[0], "name": "mom_12_1"}
    _sectors = dict.fromkeys(_cols)
    _rows = evaluate_signal(_signal, _levels, _sectors, **_kwargs)
    _profile = evaluate_profile(_signal, _levels, _sectors, **_kwargs)[0].points

    _per_month = pd.DataFrame(
        {
            "month k": [p.k for p in _profile],
            "mean IC": [p.ic.mean for p in _profile],
            "EWC t": [p.ic.t_ewc for p in _profile],
        }
    )
    _bars = (
        alt.Chart(_per_month)
        .mark_bar()
        .encode(
            x=alt.X(
                "month k:O",
                title="month k after the formation date",
                axis=alt.Axis(labelAngle=0),
            ),
            y=alt.Y("mean IC:Q", title="mean rank IC with the month-k return"),
            tooltip=["month k", "mean IC", "EWC t"],
        )
    )
    _cum = pd.DataFrame(
        [
            {"horizon": p.k, "IC": p.cum_ic, "what": "cumulative IC (sum of monthly ICs)"}
            for p in _profile
        ]
        + [
            {"horizon": r.horizon, "IC": r.ic.mean, "what": "IC against the h-month return"}
            for r in _rows
        ]
    )
    _compare = (
        alt.Chart(_cum)
        .mark_line(point=True)
        .encode(
            x=alt.X("horizon:Q", title="horizon h or month k"),
            y=alt.Y("IC:Q", title="IC"),
            color=alt.Color("what:N", title=None),
        )
    )
    _by_h = {r.horizon: r.ic.mean for r in _rows}
    mo.vstack(
        [
            mo.md(
                f"""
                **Profile.** The planted month-3 correlation is {_rho:.2f}; the profile finds
                {_profile[2].ic.mean:+.3f} at k = 3 (EWC t {_profile[2].ic.t_ewc:+.1f}) and values near zero
                (|IC| below {max(abs(p.ic.mean) for k, p in enumerate(_profile) if k != 2):.3f}) elsewhere. The sum is
                the cumulative IC: it steps up at month 3 and then stays roughly flat (it wanders a little with noise).

                **Raw h-month ICs** on the same data: {", ".join(f"h = {h}: {v:+.3f}" for h, v in _by_h.items())}.
                The month-3 information is the same for every h >= 3, but the h-month IC shrinks as `h` grows
                (about the planted IC divided by $\\sqrt h$): twelve months of unrelated returns dilute it. Comparing
                raw ICs across horizons would read this as the signal "decaying"; the profile shows it does not.
                """
            ),
            _bars,
            _compare,
        ]
    )
    return


@app.cell
def _(mo):
    n_many = mo.ui.slider(1, 500, value=100, label="family size N (tests run)", show_value=True)
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-10"></a>
        ## 10. Many tests

        **The problem.** A full lab run prints hundreds of t-statistics (every signal, horizon, ranking,
        period, and the IC, spread and top excess of each). Test enough things with no effect and some
        will pass t = 2 by luck: each has a 5 % chance. The **family** is the set of tests a run made; its
        size is N. The chance that *at least one* null test exceeds a threshold is the
        **family-wise error rate**.

        **Bonferroni and Holm.** To keep the family-wise error rate at 5 %, Bonferroni requires each test
        to have p below $0.05/N$. **Holm** (the lab's rule) sorts the p-values and requires the $b$-th
        smallest to be below $0.05/(N+1-b)$, stopping at the first failure: same guarantee under any
        dependence, never less powerful. Both are conservative when the tests are correlated (they are),
        and N overcounts the *distinct* hypotheses (the same signal at several horizons, in `all` and in
        its pre and post halves), so the bar is an upper bound on what is needed. A second bar,
        **p < 0.0027**, is the p-value of t = 3 that Harvey, Liu and Zhu (2016) argue a *new* factor should
        clear (research/signal-lab-inference.md, section 9.2). With a finite $\nu$ the same p needs a
        larger EWC t (about 3.4 to 4.0 at $\nu$ 10 to 20), so `*` is **not** "EWC t above 3".

        **BHY.** The report also counts discoveries at a false discovery rate of 5 % with the
        Benjamini-Hochberg-Yekutieli step-up (valid under any dependence), over the distinct hypotheses:
        it tolerates a stated share of false leads, which suits a shortlist.

        The simulation draws null EWC t-statistics (`ewc_t` on independent normal series) and takes the
        maximum $|t|$ over N of them, again and again.
        """
            ),
            n_many,
        ]
    )
    return (n_many,)


@app.cell
def _(SIZES, alt, ewc_dof, ewc_t, mo, n_many, np, pd, stats):
    _n_series = 120 if SIZES.pool >= 1000 else 60
    _nu = ewc_dof(_n_series)
    _rng = np.random.default_rng(10)
    _pool = np.abs([ewc_t(_rng.standard_normal(_n_series), _nu) for _ in range(SIZES.pool)])
    _grid = [1, 2, 5, 10, 20, 50, 100, 200, 500]
    _draws = {k: _rng.choice(_pool, size=(1000, k)).max(axis=1) for k in _grid}
    _df = pd.DataFrame(
        [
            {
                "N": k,
                "median": np.median(v),
                "5 %": np.quantile(v, 0.05),
                "95 %": np.quantile(v, 0.95),
                "Bonferroni bar": stats.t.isf(0.05 / k / 2, _nu),
            }
            for k, v in _draws.items()
        ]
    )
    _x = alt.X(
        "N:Q",
        scale=alt.Scale(type="log"),
        title="number of tests N (log scale)",
        axis=alt.Axis(values=_grid),
    )
    _band = (
        alt.Chart(_df)
        .mark_area(opacity=0.25)
        .encode(x=_x, y=alt.Y("5 %:Q", title="largest |t| among N null tests"), y2="95 %:Q")
    )
    _med = alt.Chart(_df).mark_line(point=True).encode(x=_x, y="median:Q")
    _bonf = (
        alt.Chart(_df)
        .mark_line(color="seagreen", strokeDash=[5, 3])
        .encode(x=_x, y="Bonferroni bar:Q")
    )
    _three = (
        alt.Chart(pd.DataFrame({"y": [3.0]}))
        .mark_rule(color="firebrick", strokeDash=[4, 3])
        .encode(y="y:Q")
    )
    _k = n_many.value
    _max_k = _rng.choice(_pool, size=(2000, _k)).max(axis=1)
    mo.vstack(
        [
            mo.md(
                f"""
                **Largest |t| among N tests that all have no effect** (EWC t of n = {_n_series} dates, {_nu} dof;
                band = 5th to 95th percentile of the maximum, line = median). Green dashed: the Bonferroni bar for
                N; red dashed: t = 3. With N = {_k} true nulls, **{np.mean(_max_k > 2):.0%}** of runs show at least one
                |t| above 2 and {np.mean(_max_k > 3):.0%} above 3. So "t > 2" means little once a run has made
                {_k} looks.
                """
            ),
            _band + _med + _bonf + _three,
        ]
    )
    return


@app.cell
def _(FWER, MARKERS, P_T3, Family, ewc_dof, ewc_p, mo, n_many, pd, stats, tier):
    _nu, _n = ewc_dof(120), n_many.value
    _rows = []
    for _t in (2.0, 2.5, 3.0, 3.5, 4.0, 5.0):
        _p = ewc_p(_t, _nu)
        _tier = tier(_p, Family(pvalues=(_p, *[0.5] * (_n - 1))))  # the best of N tests
        _rows.append(
            {"EWC t": _t, "p": f"{_p:.2g}", "tier": _tier, "marker": MARKERS[_tier] or "(none)"}
        )
    mo.vstack(
        [
            mo.md(
                f"""
                **The lab's tiers** (`tier(p, family)`; here the row is the best of N = {_n} tests and the
                other N - 1 are unremarkable, nu = {_nu}). `**` (**strong**) needs Holm-adjusted p < {FWER}
                (for the best test, p < {FWER}/N = {FWER / _n:.2g}) *and* p < {P_T3:.4f}. `*` (**t3**) needs only
                p < {P_T3:.4f}, which at nu = {_nu} is an EWC t of {stats.t.isf(P_T3 / 2, _nu):.2f}, not 3.
                Everything else is **exploratory** and unmarked. Every report states N, the distinct-hypothesis
                count, the Holm and BHY discovery counts and the markers' meaning in its header. Slide N above
                to watch the bar rise.
                """
            ),
            pd.DataFrame(_rows),
        ]
    )
    return


@app.cell
def _(mo):
    report_path = mo.ui.text(value="", label="path of a LabReport JSON (optional)", full_width=True)
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-11"></a>
        ## 11. Reading a lab report

        `alpha-nodes lab` prints a text report (`render_text`). Below is one for a small synthetic run
        (12-1 momentum on a synthetic market with planted winners and losers), followed by a guide to its
        columns. To read a real report instead, paste the path of its JSON (the path printed last by
        `alpha-nodes lab`) below; leave it empty to skip.
        """
            ),
            report_path,
        ]
    )
    return (report_path,)


@app.cell
def _(
    LabReport,
    LabSpec,
    SIZES,
    SURVIVORSHIP_NOTE,
    StageTimer,
    UTC,
    date,
    datetime,
    evaluate_panel,
    synthetic_panel,
):
    _panel = synthetic_panel(
        SIZES.report_names, SIZES.report_years, seed=11, sectors=4, drift_dispersion=0.1
    )
    _first = _panel.formation[0].date()
    _spec = LabSpec.model_validate(
        {
            "markets": [
                {
                    "name": "SYN",
                    "calendar_mic": "XNYS",
                    "symbols": ["x"],
                    "cost": {"buy_bps": 50, "sell_bps": 10},
                }
            ],
            "signals": ["mom_12_1"],
            "horizons": [1, 3, 12],
            "rankings": ["market"],
            "history_start": _first,
            "formation_start": _first,
            "profile_months": 6,
            "periods": [
                {
                    "name": "late",
                    "start": _panel.formation[len(_panel.formation) // 2].date(),
                    "end": date(2024, 12, 31),
                }
            ],
        }
    )
    _timer = StageTimer()
    _rows, _profiles = evaluate_panel(_spec, _spec.markets[0], _panel, _timer)
    example_report = LabReport(
        spec=_spec,
        created_at=datetime(2024, 12, 31, tzinfo=UTC),
        coverage=[_panel.coverage],
        rows=_rows,
        profiles=_profiles,
        timings=_timer.timings,
        notes=[SURVIVORSHIP_NOTE],
    )
    return (example_report,)


@app.cell
def _(example_report, mo, render_text):
    _r = next(r for r in example_report.rows if r.horizon == 3 and r.period == "all")
    _i = _r.ic
    mo.vstack(
        [
            mo.md("```text\n" + render_text(example_report) + "\n```"),
            mo.md(
                f"""
                **Reading the table.** One block per signal; a row is one ranking, horizon and period.
                Taking the h = 3, all-dates row of this run:

                | column | meaning | this row |
                |---|---|---|
                | `names` | median number of names per date with a signal and a forward return | {_r.names_median:.0f} |
                | `IC (EWC t)` | mean rank IC over dates, with its EWC t in brackets; `**` or `*` marks the multiple-testing tier (section 10) | {_i.mean:+.3f} ({_i.t_ewc:+.2f}) |
                | `IC p` | two-sided p-value of the EWC t from Student t | {_i.p_ewc:.3g} |
                | `nu` | the EWC degrees of freedom (section 7) | {_i.ewc_dof} |
                | `IC NW t`, `IC NW p` | the secondary Newey-West t and its fixed-b p-value (section 6) | {_i.t_nw:+.2f}, {_i.p_nw:.3g} |
                | `lag` | Newey-West lags used | {_i.nw_lag} |
                | `t naive` | the naive t, a foil: do not use it for overlapping returns (section 5) | {_i.t_naive:+.2f} |
                | `spread % (EWC t)` | top minus bottom quartile mean forward return, percent per horizon (section 2) | {100 * (_r.spread.mean or 0):+.2f} ({_r.spread.t_ewc or 0:+.2f}) |
                | `top excess % (EWC t)` | top quartile minus the cross-section mean: the long-only view | {100 * (_r.top_excess.mean or 0):+.2f} ({_r.top_excess.t_ewc or 0:+.2f}) |
                | `net %` | top excess less turnover times the round-trip cost (assumed in the run config) | {100 * (_r.top_excess_net or 0):+.2f} |
                | `turnover` | share of the top quartile that is new since `h` months ago | {_r.top_turnover or 0:.2f} |

                The **summary** block puts IC, spread and top excess side by side for every period, and its
                `flag` column says `disagree` when exactly one of the IC and the spread is significant (p < 0.05)
                in some period, or both are with opposite signs. The **one-month profile** is section 9. The
                notes at the end always state the survivorship bias of the universe.
                """
            ),
        ]
    )
    return


@app.cell
def _(LabReport, Path, mo, render_text, report_path):
    _path = report_path.value.strip()
    if not _path:
        _out = mo.md("*No report path given: skipped.*")
    else:
        try:
            _loaded = LabReport.model_validate_json(Path(_path).expanduser().read_text())
            _out = mo.md("```text\n" + render_text(_loaded) + "\n```")
        except (OSError, ValueError) as _exc:
            _out = mo.callout(
                mo.md(f"Could not read `{_path}` as a lab report: {_exc}"), kind="danger"
            )
    _out
    return


@app.cell
def _(mo):
    mo.md(
        r"""
        <a id="sec-arms"></a>
        ### Arms and paired differences

        An **arm** is a signal the lab builds from two others, a value signal and a profitability signal,
        so a run can ask "value among profitable names" in the lab's own terms. It is listed under `arms:`
        in the config and appears in the tables beside the plain signals. It is built **within the same
        peers the ranking uses**: each sector under sector ranking, the whole market under market ranking.

        - **restricted**: the value, only for names that have a profitability figure.
        - **conditional**: the value, only for names in the more profitable half of their peers (profitability
          percentile at least 0.5). A sector-ranked arm keeps the top half of every sector; a market-ranked one
          keeps the top half of the market, so a high-margin sector can fill it.
        - **rank_sum**: the average of the two peer percentiles, so a name must do well on both.

        A **paired difference** (`differences:`, `a` minus `b`) answers "does `a` beat `b`?". Reading two ts side
        by side cannot: both series share the same dates and market moves, so the gap between two significant ts
        says nothing. The lab instead subtracts the two per-date series (IC, spread, top excess) on the dates
        where both exist and tests that new series with the same EWC t as everything else. A difference of a
        series with itself is exactly zero, with no t. The difference table prints no `*` markers and its
        p-values are not in the multiple-testing count: read it as the follow-up to a shortlist, not another search.
        """
    )
    return


@app.cell
def _(mo):
    mo.md(
        r"""
        <a id="sec-12"></a>
        ## 12. Glossary

        One line per term; the link goes to the section that explains it.

        - **IC (information coefficient)**: the correlation between a signal and the forward return across stocks on one date. [Section 3](#sec-3)
        - **Rank IC**: the IC of the peer percentiles (Spearman); insensitive to outliers. [Section 3](#sec-3)
        - **ICIR**: the mean IC divided by the standard deviation of the IC series (a naive t is the ICIR times $\sqrt n$); not printed by the lab, which reports the robust t instead. [Section 4](#sec-4)
        - **Fundamental signal**: a statement item over market cap (earnings, cash flow, book, EBIT over EV), from the filings known on the formation date; the profitability signals (`gross_profitability`, `roic_pretax_mean`) are statement ratios with no market-cap denominator. [Section 1](#sec-1)
        - **Spread**: mean forward return of the top bucket minus the bottom bucket. [Section 2](#sec-2)
        - **Top excess**: top bucket minus the cross-section mean, the long-only view. [Section 2](#sec-2)
        - **Turnover**: the share of a bucket's names that are new since `h` months ago; it drives trading costs. [Section 11](#sec-11)
        - **t-statistic**: a mean divided by its standard error. [Section 4](#sec-4)
        - **p-value**: the probability, if there were no effect, of a t at least as large in size. [Section 4](#sec-4)
        - **Naive t**: the t assuming independent dates; wrong for overlapping returns. [Section 4](#sec-4), [5](#sec-5)
        - **HAC**: heteroskedasticity and autocorrelation consistent: a standard error that allows both. [Section 6](#sec-6)
        - **Newey-West**: the HAC estimator with Bartlett weights over `L` lags. [Section 6](#sec-6)
        - **Bandwidth**: $S = L + 1$, how far the Bartlett weights reach. [Section 6](#sec-6)
        - **Fixed-b**: taking the reference distribution of the NW t from simulation at the same n and bandwidth. [Section 6](#sec-6)
        - **EWC (equal-weighted cosine)**: the lab's headline test, built from slow cosine projections and referred to Student $t_\nu$. [Section 7](#sec-7)
        - **Degrees of freedom ($\nu$)**: the number of cosine projections averaged; sets the reference t distribution. [Section 7](#sec-7)
        - **Arm**: a signal built from a value and a profitability signal (restricted, conditional or rank-sum), within the ranking's peers. [Arms](#sec-arms)
        - **Paired difference**: the t of `a` minus `b` taken per date, not two ts compared. [Arms](#sec-arms)
        - **Family-wise error**: the chance that at least one of many null tests passes. [Section 10](#sec-10)
        - **Bonferroni, Holm, BHY**: Bonferroni requires p below 0.05/N to keep the family-wise error at 5 %; Holm is its step-down, never weaker; BHY controls the false discovery rate instead. [Section 10](#sec-10)
        """
    )
    return


if __name__ == "__main__":
    app.run()
