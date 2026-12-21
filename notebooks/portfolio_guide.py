"""A guide to the M13 portfolio-construction recommendations, for the person who rules on them.

A marimo notebook for a human reader. It walks the pipeline from signal scores to a trade list and
explains each recommendation of three research notes with a toy example, a figure and, where it
helps, a slider:

- documentation/research/expected-returns.md (the main one: mu from scores, blending, R1 to R7),
- documentation/research/library-evaluation-portfolio.md (own code plus cvxpy, the spike),
- documentation/research/portfolio-optimisation-methods.md (why not skfolio, Black-Litterman,
  CVaR, worst-case risk or cross-validation).

Toy examples are **illustrative**: seeded synthetic data and small solvers written for the guide
(scipy SLSQP; cvxpy is not installed in the workspace and M13's real optimiser is not built yet).
Real-data figures appear only as tables quoted from the notes, with the note named. It uses no
network and no store. Where the repo already has a kernel (`peer_percentile`, `realised_volatility`)
the guide imports it instead of re-implementing it.

Open it:  uv run --group notebooks marimo edit notebooks/portfolio_guide.py
Read only: uv run --group notebooks marimo run notebooks/portfolio_guide.py
Smoke test (every simulation shrunk): PORTFOLIO_GUIDE_FAST=1

Companion: notebooks/signal_lab_guide.py (the lab that measures the ICs this guide uses).
Design: documentation/design/finance/evaluation.md, Evaluation and Signal lab.
"""
# pyright: reportInvalidTypeForm=false, reportUnusedExpression=false, reportUnknownMemberType=false
# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false
# (marimo passes imports between cells as parameters, and a cell shows its last expression.)

import marimo

__generated_with = "0.26.0"
app = marimo.App(width="medium", app_title="Portfolio construction guide")


@app.cell
def _():
    import marimo as mo

    return (mo,)


@app.cell
def _():
    import os

    import altair as alt
    import numpy as np
    import pandas as pd
    from alpha_nodes.kernels.cross_section import peer_percentile
    from alpha_nodes.kernels.risk import realised_volatility
    from pydantic import BaseModel
    from scipy import stats
    from scipy.optimize import minimize

    _ = alt.data_transformers.disable_max_rows()
    return (
        BaseModel,
        alt,
        minimize,
        np,
        os,
        pd,
        peer_percentile,
        realised_volatility,
        stats,
    )


@app.cell
def _(BaseModel, os):
    FAST = os.environ.get("PORTFOLIO_GUIDE_FAST") == "1"

    class Sizes(BaseModel):
        """How big the guide's simulations are; the default is for reading, FAST for the smoke test."""

        draws: int  # Monte Carlo draws in a blend or tail-risk study
        covariance_reps: int  # repeated samples in the covariance study (section 7)
        names: int  # names in the multi-period toy (section 8)
        months: int  # months in the multi-period toy (section 8)
        oos_months: int  # simulated out-of-sample months used to measure a portfolio's volatility

    SIZES = (
        Sizes(draws=300, covariance_reps=3, names=14, months=4, oos_months=400)
        if FAST
        else Sizes(draws=4000, covariance_reps=16, names=30, months=18, oos_months=3000)
    )
    return (SIZES,)


@app.cell
def _():
    # Numbers quoted from the research notes (never invented). The note is named where each is used.
    IC_WHOLE = 0.0396  # GB mom_12_1, whole sample, 1-month horizon (expected-returns.md 4.2)
    IC_PRE = 0.0581  # pre-2009
    IC_POST = 0.0249  # post-2009
    MCLEAN_PONTIFF = 0.42  # one minus the 58 % post-publication decay (expected-returns.md 4.2)
    IC_SD_MONTHLY = 0.17  # sd of the monthly IC series, about 0.171 (expected-returns.md 4.2)
    D_GB = 0.0939  # the spike's cross-sectional dispersion of 1-month returns (expected-returns.md 4.2)
    Z_95 = 1.56  # unit score of a 95th-percentile name (expected-returns.md 4.2)
    BUY_COST = 0.0060  # GB buy: 60 bps, stamp duty included (library-evaluation-portfolio.md 2)
    SELL_COST = 0.0010  # GB sell: 10 bps
    FLAT_FEE = 0.0001  # assumed GBP 5 per trade on an assumed GBP 50,000 account = 1 bp of NAV
    return (
        BUY_COST,
        D_GB,
        FLAT_FEE,
        IC_POST,
        IC_PRE,
        IC_SD_MONTHLY,
        IC_WHOLE,
        MCLEAN_PONTIFF,
        SELL_COST,
        Z_95,
    )


@app.cell
def _(minimize, np, peer_percentile):
    # ---- Illustrative toy maths used by several sections (not project code) -------------------
    SQRT12 = float(np.sqrt(12.0))

    def unit_score(raw):
        """Peer percentile (the repo's `peer_percentile` kernel) to a unit-variance score.

        `z = (pct - 0.5) * sqrt(12)`; a missing value gets 0 (neutral). Returns `(z, pct)`.
        """
        pct = peer_percentile(np.asarray(raw, dtype=float)[None, :])[0]
        return np.nan_to_num((pct - 0.5) * SQRT12, nan=0.0), pct

    def toy_cov(vols, groups, across=0.25, within=0.5):
        """Covariance from own volatilities and a simple correlation: `across` between groups, `within` inside one."""
        g = np.asarray(groups)
        corr = np.where(g[:, None] == g[None, :], within, across)
        np.fill_diagonal(corr, 1.0)
        return np.outer(vols, vols) * corr

    def toy_universe(n, seed, vol_link=-0.15):
        """A toy market: own monthly volatility, a raw momentum-like signal and its unit score.

        The signal is weakly negatively linked to volatility (`vol_link`), as the GB panel's
        rank correlation of about -0.12 (expected-returns.md 3.2).
        """
        rng = np.random.default_rng(seed)
        log_vol = rng.normal(np.log(0.08), 0.35, n)
        vol = np.exp(log_vol)
        raw = rng.normal(0, 1, n) + vol_link * (log_vol - log_vol.mean()) / log_vol.std()
        z, pct = unit_score(raw)
        groups = rng.integers(0, 4, n)
        return {
            "vol": vol,
            "raw": raw,
            "z": z,
            "pct": pct,
            "groups": groups,
            "cov": toy_cov(vol, groups),
        }

    def solve_mv(mu, cov, lam, cap=0.10, w_prev=None, buy=0.0, sell=0.0, limit=None):
        """Long-only mean-variance: maximise `mu'w - lam w'cov w - costs` with budget 1 and a cap.

        Illustrative stand-in for M13's cvxpy model, solved with SLSQP. Trading is split as
        `w = w_prev + b - s` (b, s >= 0) so asymmetric proportional costs (`buy`, `sell`, per unit of
        NAV traded) and a total-turnover `limit` (sum of b + s) stay smooth. With `w_prev=None` the
        portfolio is built from cash.
        """
        mu = np.asarray(mu, dtype=float)
        n = len(mu)
        cap = max(cap, 1.0 / n + 1e-9)
        base = np.zeros(n) if w_prev is None else np.asarray(w_prev, dtype=float)
        scale = 1e4  # SLSQP converges better on an objective near 1

        def _w(x):
            return base + x[:n] - x[n:]

        def obj(x):
            w = _w(x)
            return scale * (-mu @ w + lam * w @ cov @ w + buy * x[:n].sum() + sell * x[n:].sum())

        def jac(x):
            g = -mu + 2 * lam * cov @ _w(x)
            return scale * np.concatenate([g + buy, -g + sell])

        eye = np.eye(n)
        cons = [
            {
                "type": "eq",
                "fun": lambda x: base.sum() + x[:n].sum() - x[n:].sum() - 1.0,
                "jac": lambda x: np.concatenate([np.ones(n), -np.ones(n)]),
            },
            {"type": "ineq", "fun": _w, "jac": lambda x: np.hstack([eye, -eye])},
            {"type": "ineq", "fun": lambda x: cap - _w(x), "jac": lambda x: np.hstack([-eye, eye])},
        ]
        if limit is not None:
            cons.append(
                {"type": "ineq", "fun": lambda x: limit - x.sum(), "jac": lambda x: -np.ones(2 * n)}
            )
        start = np.full(n, 1.0 / n) if w_prev is None else base
        x0 = np.concatenate([np.maximum(start - base, 0), np.maximum(base - start, 0)])
        bounds = [(0, None)] * n + ([(0, 0)] if w_prev is None else [(0, None)]) * n
        res = minimize(
            obj,
            x0,
            jac=jac,
            bounds=bounds,
            constraints=cons,
            method="SLSQP",
            options={"maxiter": 400, "ftol": 1e-13},
        )
        w = _w(res.x)
        return np.where(w < 1e-6, 0.0, w)

    def two_pass(mu, cov, lam, cap, max_names):
        """The spike's cardinality heuristic: solve on every name, keep the largest, re-solve on those.

        Returns `(pass-1 weights, pass-2 weights)`. Not optimal (a true cardinality limit needs a
        mixed-integer solver), but it is what the library evaluation measured.
        """
        w1 = solve_mv(mu, cov, lam, cap)
        keep = np.argsort(-w1)[:max_names]
        keep = keep[w1[keep] > 1e-4]
        w2 = np.zeros_like(w1)
        w2[keep] = solve_mv(np.asarray(mu)[keep], cov[np.ix_(keep, keep)], lam, cap)
        return w1, w2

    def ledoit_wolf(x):
        """Ledoit-Wolf (2004) shrinkage of the sample covariance towards `mean variance x identity`.

        `x` is `(T, N)`. Illustrative re-derivation for the toy; M13's kernel is a separate task
        (library-evaluation-portfolio.md 8, M13.4). Returns `(covariance, shrinkage intensity)`.
        """
        t, n = x.shape
        xc = x - x.mean(axis=0)
        s = xc.T @ xc / t
        m = np.trace(s) / n
        d2 = np.sum((s - m * np.eye(n)) ** 2) / n
        b2 = sum(np.sum((np.outer(r, r) - s) ** 2) for r in xc) / (t * t) / n
        b2 = min(b2, d2)
        k = 0.0 if d2 == 0 else b2 / d2
        return k * m * np.eye(n) + (1 - k) * s, float(k)

    def trade_stats(w_new, w_prev, buy, sell, fee, tol=1e-4):
        """One rebalance: one-way turnover, number of trades and the cost as a share of NAV."""
        d = w_new - w_prev
        buys, sells = d.clip(0).sum(), (-d).clip(0).sum()
        trades = int((np.abs(d) > tol).sum())
        return {
            "turnover": float((buys + sells) / 2),
            "trades": trades,
            "cost": float(buy * buys + sell * sells + fee * trades),
        }

    def skip_small(target, w_prev, min_trade):
        """Do not trade a name whose weight change is below `min_trade`; give the freed budget to traded names."""
        w = np.where(np.abs(target - w_prev) < min_trade, w_prev, target)
        traded = np.abs(target - w_prev) >= min_trade
        gap = 1.0 - w.sum()
        if traded.any() and w[traded].sum() > 0:
            w = w.copy()
            w[traded] += gap * w[traded] / w[traded].sum()
        return np.maximum(w, 0.0)

    def cap_weights(w, cap):
        """Clip weights at `cap` and spread the excess over the uncapped names until none exceeds it."""
        w = np.asarray(w, dtype=float) / np.sum(w)
        for _ in range(100):
            over = w > cap + 1e-12
            if not over.any():
                break
            excess = (w[over] - cap).sum()
            w[over] = cap
            free = (~over) & (w > 0)
            w[free] += excess * w[free] / w[free].sum()
        return w

    return (
        cap_weights,
        ledoit_wolf,
        skip_small,
        solve_mv,
        toy_cov,
        toy_universe,
        trade_stats,
        two_pass,
        unit_score,
    )


@app.cell
def _(alt, mo):
    def figure(chart, title, notice, width=560, height=260):
        """A titled chart with a one-line caption saying what to notice.

        Pass `width=None` for a faceted chart (its panel size is set before faceting).
        """
        sized = (
            chart.properties(title=title)
            if width is None
            else chart.properties(title=title, width=width, height=height)
        )
        return mo.vstack([sized, mo.md(f"*Notice: {notice}*")])

    def quoted_table(df, source):
        """A table of numbers quoted from a research note, with the note named under it."""
        return mo.vstack(
            [mo.ui.table(df, selection=None, page_size=20), mo.md(f"*Source: {source}.*")]
        )

    X_NAMES = alt.Axis(labelAngle=0)
    return figure, quoted_table


@app.cell
def _(mo):
    mo.md(r"""
    # Portfolio construction guide (M13)

    This guide is for the person who will **rule** on the M13 recommendations. It explains what
    the three research notes propose, one step at a time, with a small example you can move.

    - **Toy examples are illustrative.** They run on seeded synthetic data and small solvers
      written for this guide (scipy SLSQP). `cvxpy` is *not* installed in the workspace; M13's
      real optimiser is not built yet. The toys show the *mechanism*, not the size of any
      effect on real data.
    - **Real-data figures are quoted tables**, each with the note named. Nothing here reads the
      store or the network.
    - Where the repo has a kernel (`peer_percentile`, `realised_volatility`) the guide imports it.

    Notes: `documentation/research/expected-returns.md` (the main one),
    `library-evaluation-portfolio.md`, `portfolio-optimisation-methods.md`.

    **Contents.** 1 Pipeline, 2 Scores, 3 Grinold and R1, 4 Scale invariance, 5 IC uncertainty
    and R2, 6 Blending, R3/R4 and low-risk signals (R8), 7 The optimiser, 8 Costs and turnover and R7, 9 Market state
    and R6, 10 What we leave out, 11 Alternatives ranked, 12 The rulings checklist.
    """)


@app.cell
def _(mo):
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-1"></a>
        ## 1. The pipeline at a glance

        Seven steps turn raw signals into a list of trades. Each later section zooms into one.

        Two rules hold all the way through. **AI lens stances never become numbers in mu.** Only
        deterministic calc fields and their peer ranks do. **Volatility is an ordinary input**, judged on
        evidence like any other: it is in the risk model, it can set the scale of mu (section 3), and
        low-risk signals may be tested as signals (section 6). The one restriction is narrow: volatility
        is not part of the `price_behaviour` lens's stance, which is momentum only.
        """
            ),
            mo.mermaid(
                """
                flowchart LR
                  S["1 Signals<br/>deterministic calc fields"] --> Z["2 Scores<br/>peer percentile to unit z"]
                  Z --> B["3 Blended score<br/>sum of b_k z_k"]
                  B --> M["4 mu<br/>IC x dispersion x score"]
                  M --> O{"5 Optimiser"}
                  R["Risk model<br/>Ledoit-Wolf"] --> O
                  C["Constraints<br/>cap, names, long-only"] --> O
                  K["Costs<br/>buy 60 / sell 10 bps<br/>flat fee, min trade"] --> O
                  O --> W["6 Target weights"] --> T["7 Trade list<br/>sides, sizes"]
                """
            ),
            mo.md(
                r"""
        | Step | What happens | Where in this guide |
        |---|---|---|
        | Scores | Peer percentile becomes a unit-variance score; missing = 0 | 2 |
        | Blend | Several signals are combined with weights `b_k` | 6 |
        | mu | `mu = D x sum(b_k z_k)`, `D` one cross-sectional dispersion (R1) | 3, 4, 5 |
        | Optimiser | Long-only mean-variance with shrunk covariance, caps, costs | 7, 8 |
        | Weights, trades | Target weights, then a list a person executes by hand | 8 |

        What is ours to estimate: each signal's IC and its standard error, the score correlations
        `R`, the dispersion `D`, the blend shrinkage `delta`, and `lambda`. Everything else is a
        deterministic input. (expected-returns.md 2.1.)
        """
            ),
        ]
    )


@app.cell
def _(mo):
    outlier = mo.ui.slider(
        0.2, 5.0, step=0.1, value=0.6, label="raw value of the outlier name", show_value=True
    )
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-2"></a>
        ## 2. Scores

        **Plain words.** A signal's raw value (say 12-1 momentum of 60 %) means little by itself.
        We replace it with its **peer percentile**: where the name stands among the eligible names
        that date, 0 lowest, 1 highest. That is the repo's own `peer_percentile` kernel. Then we map
        the percentile to a **unit-variance score**:

        $$z_i = (\text{pct}_i - 0.5)\sqrt{12}$$

        The score runs from about -1.73 to +1.73, has mean 0 and standard deviation 1, and cannot
        be driven by an outlier. It is the same rank basis as our rank IC.

        **A missing score is 0.** A name with no rank gets `z = 0`, neutral, never filled by a
        model. It then contributes nothing to mu and the optimiser treats it as an average name.

        Toy: ten names, one with a huge raw value, one missing. Move the outlier.
        """
            ),
            outlier,
        ]
    )
    return (outlier,)


@app.cell
def _(alt, figure, mo, np, outlier, pd, unit_score):
    _raw = np.array([0.05, 0.12, -0.08, 0.20, 0.31, -0.15, 0.02, np.nan, outlier.value, 0.18])
    _names = list("ABCDEFGHIJ")
    _z, _pct = unit_score(_raw)
    _df = pd.DataFrame({"name": _names, "raw": _raw, "percentile": _pct, "score z": _z})
    _long = _df.melt("name", ["raw", "score z"], var_name="quantity", value_name="value")
    _chart = (
        alt.Chart(_long)
        .mark_bar()
        .encode(
            x=alt.X("name:N", title="name", axis=alt.Axis(labelAngle=0)),
            y=alt.Y("value:Q", title="value"),
            color=alt.Color("quantity:N", title=None),
            xOffset="quantity:N",
        )
    )
    mo.vstack(
        [
            figure(
                _chart,
                "Raw signal against unit score, ten toy names",
                "the outlier moves the raw bar a lot but its score stays at the top of the range; H (missing) has score 0.",
            ),
            mo.ui.table(_df.round(3), selection=None),
        ]
    )


@app.cell
def _(D_GB, IC_WHOLE, mo):
    lam3 = mo.ui.slider(
        0.1, 2.0, step=0.05, value=0.25, label="lambda (risk aversion)", show_value=True
    )
    mo.vstack(
        [
            mo.md(
                rf"""
        <a id="sec-3"></a>
        ## 3. Grinold's rule and R1: which volatility?

        **Plain words.** Grinold's rule turns a score into an expected return:
        $\mu = \text{{IC}} \times \text{{volatility}} \times z$. The question (ruling **R1**) is *which*
        volatility. Two readings:

        - **dispersion**: one number per date, the cross-sectional spread of raw 1-month returns
          (the spike used this; `D` = {D_GB} in the note). Every name is scaled the same.
        - **own volatility**: each stock's own volatility, so a volatile name gets a bigger mu for
          the same score.

        **The pairing rule** (Qian and Hua, 2004): the scale in mu must match what the IC was measured
        against. An IC on *raw* next-month returns pairs with a raw-return dispersion; an IC on
        *volatility-scaled* returns pairs with own volatility. Grinold's own rule (1994, read in full)
        multiplies by each stock's own *residual* volatility (against the benchmark) and does not say which
        basis the IC is measured on, so the dispersion default is **our variant**, not his. Our lab IC is a
        rank IC on raw returns. Mixing the two is the error.

        **Recommendation (R1): dispersion as the default, own volatility as a tested arm.** Not because
        own volatility is forbidden (it is not: volatility is an ordinary input). The real GB checks
        below cannot separate the two: at matched portfolio volatility they earned the same. The default
        pairs with the IC we actually measure, adds no per-name estimate, and leaves the book's volatility
        exposure to be chosen on purpose (`lambda`, a cap, a target). Grinold's "alpha eating" warning is the
        same effect: alphas not proportional to volatility are consumed into a calm-name tilt, which he asks
        to be an explicit choice. **Neither is volatility-neutral**:
        own-volatility mu holds more volatile names, dispersion mu holds calmer ones than average.

        Toy (illustrative, 100 names, IC {IC_WHOLE}). Both versions use the same covariance and
        the same scores, and both are scaled to the same *average* mu. Lower lambda to concentrate
        the book: the effect is strongest there.
        """
            ),
            lam3,
        ]
    )
    return (lam3,)


@app.cell
def _(
    IC_WHOLE,
    alt,
    figure,
    lam3,
    mo,
    pd,
    quoted_table,
    solve_mv,
    stats,
    toy_universe,
):
    UNI = toy_universe(100, seed=11)
    _mu_disp = IC_WHOLE * UNI["vol"].mean() * UNI["z"]
    _mu_own = IC_WHOLE * UNI["vol"] * UNI["z"]
    _w_disp = solve_mv(_mu_disp, UNI["cov"], lam3.value)
    _w_own = solve_mv(_mu_own, UNI["cov"], lam3.value)
    _rho = stats.spearmanr(UNI["z"], UNI["vol"]).statistic

    _rows = []
    for _label, _w in (("dispersion D (recommended)", _w_disp), ("own volatility", _w_own)):
        _rows.append(
            {
                "mu scaling": _label,
                "names held": int((_w > 1e-3).sum()),
                "mean own vol of held names": float(_w @ UNI["vol"]),
            }
        )
    _summary = pd.DataFrame(_rows)
    _scatter_df = pd.concat(
        [
            pd.DataFrame({"vol": UNI["vol"], "weight": _w, "mu scaling": _label})
            for _label, _w in (("dispersion D", _w_disp), ("own volatility", _w_own))
        ]
    )
    _scatter = (
        alt.Chart(_scatter_df)
        .mark_circle(size=60, opacity=0.7)
        .encode(
            x=alt.X("vol:Q", title="own monthly volatility"),
            y=alt.Y("weight:Q", title="portfolio weight"),
            color=alt.Color("mu scaling:N", title=None),
        )
        .properties(width=250, height=230)
        .facet(column=alt.Column("mu scaling:N", title=None))
    )
    _bars_df = pd.concat(
        [
            pd.DataFrame({"portfolio": ["universe average"], "vol": [UNI["vol"].mean()]}),
            _summary.rename(
                columns={"mu scaling": "portfolio", "mean own vol of held names": "vol"}
            )[["portfolio", "vol"]],
        ]
    )
    _bars = (
        alt.Chart(_bars_df)
        .mark_bar()
        .encode(
            x=alt.X("portfolio:N", title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("vol:Q", title="average own volatility held (weighted)"),
            color=alt.Color("portfolio:N", legend=None),
        )
    )
    _gb = pd.DataFrame(
        {
            "Variant": [
                "dispersion D (spike)",
                "own total vol",
                "own residual vol",
                "own vol, same average scale",
            ],
            "names held (lambda 4)": [35.7, 35.2, 34.9, 35.7],
            "mean own vol, monthly (lambda 4)": [0.0793, 0.1056, 0.1048, 0.1039],
        }
    )
    _gb_ret = pd.DataFrame(
        {
            "Variant": [
                "dispersion, lambda 1",
                "own volatility, lambda 1",
                "dispersion, lambda 4",
                "own volatility, lambda 4",
            ],
            "net return": ["18.33 %", "23.48 %", "14.92 %", "18.21 %"],
            "volatility": ["13.68 %", "19.64 %", "11.11 %", "13.08 %"],
            "Sharpe": [1.30, 1.17, 1.30, 1.34],
            "max drawdown": ["-37.7 %", "-44.5 %", "-35.1 %", "-41.1 %"],
            "names": [24.1, 20.1, 24.9, 24.9],
            "held-name monthly vol": [0.0972, 0.1546, 0.0796, 0.1081],
        }
    )
    _gb_ic = pd.DataFrame(
        {
            "Quantity": [
                "rank IC against raw returns",
                "rank IC against return / own volatility",
                "Pearson fit of return to z",
                "Pearson fit of return to volatility x z",
            ],
            "mean": [0.0293, 0.0292, 0.0310, 0.0268],
            "sd across months": [0.173, 0.156, 0.172, 0.177],
            "naive t": [2.64, 2.92, 2.82, 2.36],
        }
    )
    mo.vstack(
        [
            mo.md(
                f"Toy score and volatility are weakly linked (Spearman {_rho:+.2f}; GB panel -0.12). "
                f"Held-name volatility: **{_summary.iloc[0, 2]:.3f}** with dispersion against "
                f"**{_summary.iloc[1, 2]:.3f}** with own volatility (universe {UNI['vol'].mean():.3f})."
            ),
            figure(
                _scatter,
                "Weight against own volatility (toy, 100 names)",
                "with own-volatility mu the heavy weights sit at the right, in the volatile names.",
                width=None,
            ),
            figure(
                _bars,
                "Average volatility of the portfolio's names",
                f"own-volatility scaling holds the more volatile names ({_summary.iloc[1, 2]:.3f} against {_summary.iloc[0, 2]:.3f}; universe {UNI['vol'].mean():.3f}); compare each bar with the universe bar, neither scaling is neutral.",
                width=420,
                height=230,
            ),
            mo.md(
                "**Real GB check, construction only (quoted).** 41 dates of the GB lab panel, "
                "no returns used, median 267 names, IC 0.0396, cap 10 %. It is a *property* of the "
                "scaling, not a flaw:"
            ),
            quoted_table(
                _gb,
                "expected-returns.md 3.2, check `spikes/m13-portfolio/vol_scale_check.py`; at matched name counts own-volatility mu holds names about 31 to 33 % more volatile",
            ),
            mo.md(
                "**Real GB checks with returns (quoted, new).** 243 months 2006 to 2026, survivorship-biased, in sample, "
                "net of the spike's costs. Mean-variance book, cap 10 %, at most 25 names. "
                "Matched portfolio volatility (own at lambda 4, dispersion at lambda 1) gives the same return:"
            ),
            quoted_table(_gb_ret, "expected-returns.md 3.2b, `spikes/m13-portfolio/vol_returns_check.py`"),
            mo.md(
                "**The IC pairing check (quoted).** Rank IC of 12-1 momentum against raw next-month returns "
                "and against returns divided by own trailing volatility: the same mean, a smaller spread on the "
                "scaled basis. The level fit prefers the plain score slightly. None of it is a tested difference:"
            ),
            quoted_table(_gb_ic, "expected-returns.md 3.2b, same script; naive t, no autocorrelation correction"),
        ]
    )
    return (UNI,)


@app.cell
def _(IC_WHOLE, UNI, mo, np, pd):
    _returns = np.array([0.04, -0.02, 0.10, 0.01, -0.07, 0.15, 0.03, -0.12])
    _scores = np.array([-1.2, -0.5, 0.3, 0.6, -0.9, 1.5, 0.1, 0.8])
    _names = list("ABCDEFGH")
    _d = float(_returns.std(ddof=1))
    _df = pd.DataFrame(
        {
            "name": _names,
            "1-month return": _returns,
            "deviation from mean": _returns - _returns.mean(),
            "score z": _scores,
            "mu = IC x D x z": IC_WHOLE * _d * _scores,
        }
    )
    mo.vstack(
        [
            mo.md(
                r"""
        ### Worked example: how the dispersion D is calculated

        **D is the cross-sectional standard deviation of raw 1-month returns on one date.** It is one
        number per date, and every name is scaled by it. Take eight names on one date: subtract the
        mean return, square the deviations, average them (dividing by `n - 1`), and take the square root.

        With the real GB panel you do this on every date and average the results; that average is the
        note's `D` = 0.0939 (`D_GB`, quoted from expected-returns.md 4.2, not computed in this guide).
        """
            ),
            mo.ui.table(_df.round(4), selection=None),
            mo.md(
                f"Mean return **{_returns.mean():.1%}**, so **D = {_d:.3f}** ({_d:.1%} a month). With IC "
                f"{IC_WHOLE}, a name with score +1.5 gets mu = {IC_WHOLE * _d * 1.5:.2%} a month and a name with "
                f"score -1.2 gets {IC_WHOLE * _d * -1.2:.2%}. **Every name uses the same D**: two names with "
                f"the same score get the same mu, however volatile each is. Own-volatility scaling would replace "
                f"D by each name's own volatility.\n\n"
                f"*In the interactive toy above, D is stood in for by `UNI['vol'].mean()` "
                f"({UNI['vol'].mean():.3f}) instead of being computed from simulated returns.*"
            ),
        ]
    )

    return


@app.cell
def _(mo):
    mo.md(r"""
    ### Why Grinold's rule: the justification

    **The statistical part: it is a regression slope.** Let `z` be a score with mean 0 and variance 1,
    and `r` the next return with standard deviation $\sigma$. The IC is $\text{IC} = \text{corr}(z, r)$.
    The best linear forecast of `r` given `z` is

    $$E[r \mid z] = \frac{\text{cov}(z, r)}{\text{var}(z)}\, z = \text{corr}(z, r)\,\frac{\sigma_r}{\sigma_z}\, z = \text{IC} \cdot \sigma \cdot z$$

    Because `z` has unit variance, the slope is $\text{IC} \times \sigma$. If `z` and `r` are jointly
    normal this is the exact conditional expectation; otherwise it is the best linear fit. This is why
    section 2 maps percentiles to `z = (pct - 0.5) * sqrt(12)`: it gives the unit variance the formula
    assumes. The Fama-MacBeth toy in section 6 shows the same identity numerically: with one signal the
    OLS slope is exactly IC x D.

    **The economic part: which sigma.** The algebra says $\sigma$ must be the standard deviation of
    whatever the IC was measured against. That is the pairing rule above (Qian and Hua, 2004): an IC on
    raw returns pairs with the dispersion of raw returns (`D`, our default); an IC on volatility-scaled
    returns pairs with each stock's own volatility. Grinold's own argument for per-stock volatility is
    that skill is roughly the same for every stock, so a stock with twice the volatility has twice the
    alpha for the same score, i.e. every name gets the same information ratio. His "alpha eating"
    warning is the practical side: if alphas are not proportional to volatility, the optimiser quietly
    tilts to calm names (same alpha, less risk), and he asks that tilt to be a deliberate choice.

    **Where it is weak.**

    - It assumes the IC is the same for every name; that is an assumption, not something the data showed.
    - It is linear, so it ignores any non-linear link between score and return.
    - A rank IC applied to fat-tailed returns overstates the Pearson slope (see the toy in section 6).
    - The IC is very noisy (monthly sd about 0.17), so `IC x sigma` is only as good as the IC estimate
      (section 5).
    - On the real GB data the two readings could not be told apart at matched portfolio volatility, so
      the choice rests on the pairing logic, not on a performance difference.

    The absolute scale matters less than it looks: without costs, scaling mu is the same as changing
    lambda (section 4). What matters most is the *relative* scale across names and signals.
    """)

    return


@app.cell
def _(mo):
    scale4 = mo.ui.slider(
        -2, 2, step=0.5, value=1.0, label="scale of mu: 2 to the power", show_value=True
    )
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-4"></a>
        ## 4. Scale invariance, and where costs break it

        **Without costs, scaling mu is the same as changing lambda.** Maximising
        $c\,\mu'w - \lambda\, w'\Sigma w$ over a fixed feasible set is $c$ times maximising
        $\mu'w - (\lambda/c)\, w'\Sigma w$. The weights depend only on $\lambda/c$. So a shrunk or
        haircut IC is the same as a different lambda. This is why the note says do not spend effort on
        the *absolute* accuracy of `IC x D`, and why lambda (R5) is pinned by a names or risk target.

        **With costs it breaks.** A cost term lives in return units. Make mu bigger and trading is
        worth more relative to the fee; make it smaller and the optimiser stays put. So the
        mu scale then sets how much turnover is worth, and the equivalence is lost.

        Toy: pick a scale `c = 2^k` for mu. We compare the weights from `(mu, lambda)` with those from
        `(c mu, c lambda)`. Costs here: 60 bps on buys, 10 bps on sells, from last month's holdings.
        """
            ),
            scale4,
        ]
    )
    return (scale4,)


@app.cell
def _(
    BUY_COST,
    IC_WHOLE,
    SELL_COST,
    UNI,
    alt,
    figure,
    mo,
    np,
    pd,
    scale4,
    solve_mv,
):
    _c = 2.0**scale4.value
    _lam = 0.5
    _mu = IC_WHOLE * UNI["vol"].mean() * UNI["z"]
    _rng = np.random.default_rng(5)
    _z_prev = 0.8 * UNI["z"] + 0.6 * _rng.normal(0, 1, len(_mu))
    _w_prev = solve_mv(IC_WHOLE * UNI["vol"].mean() * _z_prev, UNI["cov"], _lam)

    _free_a = solve_mv(_mu, UNI["cov"], _lam)
    _free_b = solve_mv(_c * _mu, UNI["cov"], _c * _lam)
    _cost_a = solve_mv(_mu, UNI["cov"], _lam, w_prev=_w_prev, buy=BUY_COST, sell=SELL_COST)
    _cost_b = solve_mv(
        _c * _mu, UNI["cov"], _c * _lam, w_prev=_w_prev, buy=BUY_COST, sell=SELL_COST
    )
    _df = pd.concat(
        [
            pd.DataFrame({"base": _free_a, "scaled": _free_b, "case": "no costs"}),
            pd.DataFrame({"base": _cost_a, "scaled": _cost_b, "case": "with costs"}),
        ]
    )
    _pts = (
        alt.Chart()
        .mark_circle(size=50, opacity=0.7)
        .encode(
            x=alt.X("base:Q", title="weight from (mu, lambda)"),
            y=alt.Y("scaled:Q", title="weight from (c mu, c lambda)"),
        )
    )
    _diag = alt.Chart().mark_line(strokeDash=[4, 3], color="grey").encode(x="base:Q", y="base:Q")
    _chart = (
        alt.layer(_pts, _diag, data=_df)
        .properties(width=250, height=250)
        .facet(column=alt.Column("case:N", title=None))
    )
    mo.vstack(
        [
            mo.md(
                f"c = {_c:g}. Largest weight difference with no costs: **{np.abs(_free_a - _free_b).max():.1e}**; "
                f"with costs: **{np.abs(_cost_a - _cost_b).max():.3f}**. "
                f"One-way turnover from last month, base vs scaled: "
                f"{np.abs(_cost_a - _w_prev).sum() / 2:.1%} vs {np.abs(_cost_b - _w_prev).sum() / 2:.1%}."
            ),
            figure(
                _chart,
                "Do (mu, lambda) and (c mu, c lambda) give the same weights?",
                "without costs every point sits on the diagonal for any c; with costs they leave it unless c = 1.",
                width=None,
            ),
            mo.md(
                "**What matters instead** (expected-returns.md 3.4): the *relative* scale across signals in a "
                "blend, the cost trade-off, and how lambda is pinned. A sensitivity result from the spike "
                "(library-evaluation-portfolio.md 5.2): with no cost term Sharpe was 1.27 / 1.29 / 1.30 at "
                "lambda 0.25 / 1 / 4; with a 35 bps penalty 1.20 / 1.21 / 1.42."
            ),
        ]
    )


@app.cell
def _(IC_WHOLE, mo):
    t5 = mo.ui.slider(12, 240, step=6, value=60, label="months of history T", show_value=True)
    ic5 = mo.ui.slider(0.01, 0.06, step=0.005, value=0.025, label="true IC", show_value=True)
    mo.vstack(
        [
            mo.md(
                rf"""
        <a id="sec-5"></a>
        ## 5. IC uncertainty and R2

        **Plain words.** mu is a fixed map of a score times one scale, the IC. So the estimation
        problem is the **IC**, not 270 individual means. And a monthly IC is noisy: its standard
        deviation is about **0.17** (note 4.2), larger than a typical IC of {IC_WHOLE}. The
        standard error of an average IC over `T` months is $0.17/\sqrt{{T}}$, which is **0.028 at 36
        months**: as big as the IC.

        Months needed for $t = 2$: $(2 \times 0.17 / \text{{IC}})^2$. A new signal needs
        years of history before it can be measured.

        Pick a true IC and a history length and see what an estimate looks like.
        """
            ),
            mo.hstack([t5, ic5]),
        ]
    )
    return ic5, t5


@app.cell
def _(
    D_GB,
    IC_POST,
    IC_PRE,
    IC_SD_MONTHLY,
    IC_WHOLE,
    MCLEAN_PONTIFF,
    Z_95,
    alt,
    figure,
    ic5,
    mo,
    np,
    pd,
    quoted_table,
    stats,
    t5,
):
    _rng = np.random.default_rng(3)
    _se = IC_SD_MONTHLY / np.sqrt(t5.value)
    _draws = pd.DataFrame({"estimated IC": _rng.normal(ic5.value, _se, 4000)})
    _hist = (
        alt.Chart(_draws)
        .mark_bar(opacity=0.8)
        .encode(
            x=alt.X("estimated IC:Q", bin=alt.Bin(maxbins=40), title="estimated IC from T months"),
            y=alt.Y("count():Q", title="number of draws (of 4000)"),
        )
    )
    _marks = pd.DataFrame({"x": [0.0, ic5.value], "what": ["zero", "true IC"]})
    _rules = (
        alt.Chart(_marks)
        .mark_rule(strokeDash=[4, 3], size=2)
        .encode(x="x:Q", color=alt.Color("what:N", title=None))
    )
    _p_neg = float(stats.norm.cdf(-ic5.value / _se))
    _months_t2 = (2 * IC_SD_MONTHLY / ic5.value) ** 2

    _grid = pd.DataFrame({"months T": np.arange(6, 241, 6)})
    _grid["se"] = IC_SD_MONTHLY / np.sqrt(_grid["months T"])
    _line = (
        alt.Chart(_grid)
        .mark_line()
        .encode(
            x=alt.X("months T:Q", title="months of history T"),
            y=alt.Y("se:Q", title="standard error of the estimated IC"),
        )
    )
    _refs = pd.DataFrame(
        {
            "IC": [IC_WHOLE, IC_POST, IC_WHOLE * MCLEAN_PONTIFF],
            "label": ["whole 0.0396", "post-2009 0.0249", "haircut 0.0166"],
        }
    )
    _ref = (
        alt.Chart(_refs)
        .mark_rule(strokeDash=[4, 3])
        .encode(y="IC:Q", color=alt.Color("label:N", title="IC level"))
    )

    _ics = {
        "pre-2009": IC_PRE,
        "whole sample": IC_WHOLE,
        "post-2009": IC_POST,
        "McLean-Pontiff haircut": IC_WHOLE * MCLEAN_PONTIFF,
    }
    _mu_df = pd.DataFrame(
        {
            "IC used": list(_ics),
            "IC": list(_ics.values()),
            "mu, 95th-percentile name, % per month": [100 * v * D_GB * Z_95 for v in _ics.values()],
        }
    )
    _mu_chart = (
        alt.Chart(_mu_df)
        .mark_bar()
        .encode(
            x=alt.X("IC used:N", sort=None, title="which IC feeds mu", axis=alt.Axis(labelAngle=0)),
            y=alt.Y("mu, 95th-percentile name, % per month:Q", title="mu, % per month"),
        )
    )
    _tau = pd.DataFrame(
        {
            "prior sd tau": [0.01, 0.02, 0.03],
            "se 0.0084 (whole sample)": [t**2 / (t**2 + 0.0084**2) for t in (0.01, 0.02, 0.03)],
            "se 0.0155 (post-2009)": [t**2 / (t**2 + 0.0155**2) for t in (0.01, 0.02, 0.03)],
        }
    ).round(2)
    _quoted = pd.DataFrame(
        {
            "Period": ["whole", "pre-2009", "post-2009"],
            "IC": [0.0396, 0.0581, 0.0249],
            "EWC standard error": [0.0084, 0.0143, 0.0154],
            "n months": [381, 168, 213],
        }
    )
    mo.vstack(
        [
            mo.md(
                f"With T = {t5.value} and a true IC of {ic5.value}: standard error **{_se:.3f}**, "
                f"chance the estimate has the **wrong sign** {_p_neg:.0%}, months needed for t = 2: "
                f"**{_months_t2:.0f}**."
            ),
            figure(
                _hist + _rules,
                "Estimated IC over many hypothetical histories (toy, normal draws)",
                "the spread is wide next to the true IC, so a short history can mislead about even the sign.",
            ),
            figure(
                _line + _ref,
                "Standard error of an IC estimate falls only as 1/sqrt(T)",
                "the curve is still above the dashed IC levels after years: noise is as large as signal for a long time.",
            ),
            mo.md(
                "**Real GB `mom_12_1` ICs (quoted).** The whole-sample IC is in sample; post-2009 is 63 % of it."
            ),
            quoted_table(
                _quoted,
                "expected-returns.md 4.2, lab report m9_lab-20261209T084832Z.json (GB, market ranking, 1-month horizon)",
            ),
            mo.md(
                "**What each IC does to mu.** The formula `mu = IC x D x z` (with the note's `D` = 0.0939, "
                "`z` = 1.56 for a 95th-percentile name) gives, in per cent a month, the bars below. "
                "These are computed here from the note's inputs."
            ),
            figure(
                _mu_chart,
                "mu of a 95th-percentile name under four IC choices",
                "the choice moves mu by a factor of 3.5; by scale invariance (section 4) that is mostly a change of lambda.",
                width=480,
            ),
            mo.md(
                "**Shrinking an estimate towards zero.** With a normal prior (mean 0, standard deviation tau) "
                "and a normal estimate (standard error se) the shrink factor is tau^2 / (tau^2 + se^2). "
                "tau is a belief, so it is a ruling, not an estimate. Computed from the note's formula:"
            ),
            mo.ui.table(_tau, selection=None),
            mo.md(
                "**R2 recommendation:** use the **recent, walk-forward IC** (post-2009: 0.0249) as the base, "
                "with the McLean-Pontiff haircut (0.0166) as a stress case. Carry the standard error "
                "with every IC so a later Bayesian shrink is a parameter change. Do not tune lambda "
                "against the in-sample IC."
            ),
        ]
    )


@app.cell
def _(mo):
    rho6 = mo.ui.slider(
        -0.8,
        0.8,
        step=0.1,
        value=-0.3,
        label="score correlation (value vs momentum)",
        show_value=True,
    )
    hist6 = mo.ui.slider(12, 380, step=4, value=60, label="months of history", show_value=True)
    ic_a6 = mo.ui.slider(
        0.0, 0.06, step=0.005, value=0.03, label="true IC of signal 1 (momentum)", show_value=True
    )
    ic_b6 = mo.ui.slider(
        0.0, 0.06, step=0.005, value=0.02, label="true IC of signal 2 (value)", show_value=True
    )
    third6 = mo.ui.checkbox(label="add a third signal with no real IC (corr -0.1 with both)")
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-6"></a>
        ## 6. Blending signals: R3 and R4

        **Plain words.** With `K` signals the blended score is $s_i = \sum_k b_k z_{k,i}$ and
        mu is `D` times it. Three ways to choose the weights `b`:

        - **equal**: `b_k` the same for every admitted signal;
        - **IC-proportional**: `b_k` follows each signal's estimated IC;
        - **correlation-aware**: solve $R\,b = \text{IC}$, with `R` the correlation of the scores. It
          pays for diversification: two negatively correlated signals each deserve *more* weight.

        Estimated weights carry the noise of section 5. So the note recommends **equal weight as the
        shrinkage target**, moving towards IC-proportional as history grows:
        $b = \delta\, b_{\text{equal}} + (1-\delta)\, b_{\text{IC}}$, with `delta` 1 below 60 months,
        0.5 near 120, 0 only above 240 (a starting point, set later by the walk-forward backtest).
        This is the value-and-momentum situation: factor returns correlate at about -0.60 (Asness,
        Moskowitz and Pedersen, via expected-returns.md 5.2), so a 50/50 mix is a good prior.

        Toy: each month's IC estimate has noise 0.17, so `T` months give a standard error
        $0.17/\sqrt{T}$, correlated across signals as the scores are (an assumption). The figure is the
        **true IC of the blend** that each rule would give, averaged over many histories.
        **Oracle** = the best non-negative blend if the true ICs were known.
        """
            ),
            mo.hstack([rho6, hist6]),
            mo.hstack([ic_a6, ic_b6, third6]),
        ]
    )
    return hist6, ic_a6, ic_b6, rho6, third6


@app.cell
def _(
    IC_SD_MONTHLY,
    SIZES,
    alt,
    figure,
    hist6,
    ic_a6,
    ic_b6,
    mo,
    np,
    pd,
    quoted_table,
    rho6,
    third6,
):
    def blend_study(rmat, ics, months_grid, draws, seed=21):
        """Mean true IC of a blend under five weighting rules, for each history length.

        True IC of a blend `b` is `b'IC / sqrt(b'Rb)`. Estimated ICs are the truth plus noise with
        covariance `0.17^2 R / T` (illustrative assumption). Signs are forced non-negative.
        """
        k = len(ics)
        chol = np.linalg.cholesky(rmat)
        rinv = np.linalg.inv(rmat)
        rng = np.random.default_rng(seed)

        def true_ic(b):
            b = np.atleast_2d(b)
            return (b @ ics) / np.sqrt(np.einsum("ij,jk,ik->i", b, rmat, b))

        # Oracle: best non-negative blend over subsets of the signals (k is 2 or 3).
        best = 0.0
        for mask in range(1, 2**k):
            idx = [i for i in range(k) if mask >> i & 1]
            sub = np.linalg.solve(rmat[np.ix_(idx, idx)], ics[idx])
            if (sub >= -1e-12).all():
                b = np.zeros(k)
                b[idx] = sub
                best = max(best, float(true_ic(b)[0]))
        rows = []
        for t in months_grid:
            noise = rng.standard_normal((draws, k)) @ chol.T * IC_SD_MONTHLY / np.sqrt(t)
            ic_hat = ics + noise
            pos = np.maximum(ic_hat, 0)
            norm_pos = np.where(pos.sum(1, keepdims=True) > 0, pos, 1.0)
            b_ic = norm_pos / norm_pos.sum(1, keepdims=True)
            b_reg = np.maximum(ic_hat @ rinv, 0)
            b_reg = np.where(b_reg.sum(1, keepdims=True) > 0, b_reg, 1.0)
            b_reg = b_reg / b_reg.sum(1, keepdims=True)
            delta = float(np.interp(t, [60, 120, 240], [1.0, 0.5, 0.0]))
            b_eq = np.full((draws, k), 1.0 / k)
            b_shrunk = delta * b_eq + (1 - delta) * b_ic
            for name, b in (
                ("equal", b_eq),
                ("IC-proportional", b_ic),
                ("correlation-aware (R b = IC)", b_reg),
                ("equal shrunk to IC by history (R4)", b_shrunk),
            ):
                rows.append(
                    {"months": t, "rule": name, "mean true IC of blend": float(true_ic(b).mean())}
                )
            rows.append(
                {"months": t, "rule": "oracle (true ICs known)", "mean true IC of blend": best}
            )
        return pd.DataFrame(rows)

    _ics = [ic_a6.value, ic_b6.value] + ([0.0] if third6.value else [])
    _k = len(_ics)
    _r = np.eye(_k)
    _r[0, 1] = _r[1, 0] = rho6.value
    if _k == 3:
        _r[0, 2] = _r[2, 0] = _r[1, 2] = _r[2, 1] = -0.1
    _grid = sorted({12, 24, 36, 60, 120, 240, 380, hist6.value})
    _study = blend_study(_r, np.array(_ics), _grid, SIZES.draws)

    _lines = (
        alt.Chart(_study)
        .mark_line(point=True)
        .encode(
            x=alt.X(
                "months:Q",
                scale=alt.Scale(type="log", domain=[10, 450]),
                title="months of history (log scale)",
            ),
            y=alt.Y(
                "mean true IC of blend:Q",
                scale=alt.Scale(zero=False),
                title="mean true IC of the blend",
            ),
            color=alt.Color("rule:N", title="weighting rule"),
            strokeDash=alt.condition(
                alt.datum.rule == "oracle (true ICs known)", alt.value([5, 4]), alt.value([1, 0])
            ),
        )
    )
    _at = _study[_study["months"] == hist6.value].copy()
    _oracle = float(_at.loc[_at["rule"].str.startswith("oracle"), "mean true IC of blend"].iloc[0])
    _at["share of oracle"] = (_at["mean true IC of blend"] / _oracle).round(3)
    _bars = (
        alt.Chart(_at)
        .mark_bar()
        .encode(
            x=alt.X("rule:N", sort=None, title=None, axis=alt.Axis(labelAngle=-20, labelLimit=200)),
            y=alt.Y(
                "mean true IC of blend:Q",
                scale=alt.Scale(zero=False),
                title="mean true IC of the blend",
            ),
            color=alt.Color("rule:N", legend=None),
        )
    )
    _note_case = pd.DataFrame(
        {
            "Case": [
                "A: ICs 0.03, 0.02; corr -0.3",
                "B: ICs 0.03, 0.02, 0.0; corr -0.1",
                "C: ICs 0.03, 0.01; corr +0.6",
            ],
            "oracle": [0.0427, 0.0383, 0.0316],
            "equal weight": [0.0423, 0.0323, 0.0224],
            "IC-weighted, T=60": [0.0353, 0.0309, 0.0249],
            "R^-1 IC, T=60": [0.0382, 0.0316, 0.0250],
            "50/50 shrink, T=60": [0.0398, 0.0336, 0.0240],
        }
    )
    mo.vstack(
        [
            mo.md(
                f"At {hist6.value} months the rules reach these shares of the oracle: "
                + "; ".join(
                    f"{r} {s:.0%}" for r, s in zip(_at["rule"], _at["share of oracle"], strict=True)
                )
                + "."
            ),
            figure(
                _lines,
                "True IC of the blend against history length (toy)",
                "with negatively correlated signals equal weight sits near the oracle at every length; estimated rules need long histories.",
                width=620,
                height=300,
            ),
            figure(
                _bars,
                f"The same rules at {hist6.value} months of history",
                "bars close to the dashed-oracle height are good; move the correlation and see which rule wins.",
                width=560,
                height=260,
            ),
            mo.md(
                "**The note's own table** (assumed ICs and correlations, 4000 draws, not measurements) tells the "
                "same story, and it is why the default is equal weight shrunk towards IC-proportional only as "
                "history grows:"
            ),
            quoted_table(
                _note_case,
                "expected-returns.md 5.2, `spikes/m13-portfolio/blend_sim.py` (selected columns, T = 60)",
            ),
            mo.md(
                r"""
        ### R3: what may enter mu at all

        | Signal | Evidence | Status in mu |
        |---|---|---|
        | Momentum (12-1 and lab signals) | measured IC with standard error | `measured`: weight from its IC |
        | Value, quality (fundamental sector ranks) | free, short, not point-in-time data: **no honest IC yet** | **only with a ruled prior IC**, labelled `prior`, total weight capped, or after validation (TASK-180-style) |
        | Low risk (low volatility, low beta, residual volatility) | lab `vol_252` GB IC about zero; literature mixed (below) | **test in the lab first** (R8), then `measured` or out |
        | AI lens stance, verdict, flag, coverage weight | not a number we may use | **never** |

        **R3 recommendation:** a signal without a measurable IC does not enter mu on its own estimate.
        Admit it with a stated, capped prior or after validation. **mu reads only deterministic calc
        fields and peer ranks**, the same nodes the lenses read, never a lens output (lenses do not read
        each other either). A name with no rank gets `z = 0` for that signal.

        **R4 recommendation:** equal weight over the admitted signals as the shrinkage target, IC-proportional as
        the data end, and `delta` set by months of history. Do not orthogonalise scores (the result depends
        on the order); handle size, sector and (if you do not want a risk tilt) volatility exposures with
        constraints or risk terms, which are explicit.
        """
            ),
        ]
    )


@app.cell
def _(alt, figure, mo, pd, quoted_table):
    # Figures quoted from expected-returns.md 5.4 (Baker, Bradley, Wurgler 2011, Table 1, US 1968-2008, all stocks).
    _q = pd.DataFrame(
        {
            "volatility quintile": ["1 (lowest)", "2", "3", "4", "5 (highest)"],
            "average excess return, % a year": [5.15, 4.75, 5.04, 4.18, -1.73],
            "standard deviation, %": [13.10, 16.72, 21.38, 26.98, 32.00],
            "Sharpe": [0.39, 0.28, 0.24, 0.16, -0.05],
        }
    )
    _chart = (
        alt.Chart(_q)
        .mark_bar()
        .encode(
            x=alt.X("volatility quintile:N", sort=None, title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("average excess return, % a year:Q"),
            color=alt.Color("volatility quintile:N", legend=None),
        )
    )
    _gb = pd.DataFrame(
        {
            "Check (GB lab panel, in sample, survivorship-biased)": [
                "lab `vol_252` rank IC, 1 month, whole sample",
                "lab `vol_252` rank IC, 3 months, pre-2009 / post-2009",
                "low-volatility IC, spike window 2006-2026 (243 months)",
                "top 20 by low volatility: net return, volatility, Sharpe",
                "top 20 by momentum: net return, volatility, Sharpe",
                "equal-weight universe: net return, volatility, Sharpe",
                "top 20 by the average of momentum and low-volatility ranks",
            ],
            "Result": [
                "-0.0072 (EWC t -0.78)",
                "-0.038 (t -1.57) / +0.025 (t 1.20)",
                "+0.0063 (naive t 0.57) against momentum 0.0293",
                "6.62 %, 8.68 %, 0.78",
                "20.76 %, 18.65 %, 1.10",
                "11.85 %, 15.23 %, 0.81",
                "7.71 %, 12.00 %, 0.68",
            ],
        }
    )
    mo.vstack(
        [
            mo.md(
                r"""
        ### Volatility and low risk as candidate signals (R8)

        Low volatility, low beta and idiosyncratic volatility are legitimate candidates for the blend:
        volatility is an ordinary input and is judged on evidence. For a **long-only, monthly, GB** book
        the evidence is weaker than the headline. In the US 1968-2008 (Baker, Bradley and Wurgler) the
        calmest quintile earned about the *market* return at less than half the risk, the loss is in the
        most volatile quintile, and against the market its information ratio was 0.16 (momentum 0.64,
        value 0.51 in the same paper's comparison). Hou, Xue and Zhang find that 15 of 16 volatility measures
        have no significant spread once microcaps are kept in check; the large published spreads
        (Blitz and van Vliet, Frazzini and Pedersen) are mostly the short or the levered side, and the
        UK betting-against-beta result in Frazzini and Pedersen's own sample is insignificant.
        """
            ),
            figure(
                _chart,
                "Average excess return by volatility quintile (quoted, US 1968-2008)",
                "the first four quintiles earn about the same; the loss sits in the top quintile, so the benefit of calm stocks is lower risk, not a higher return.",
                width=420,
            ),
            quoted_table(_q, "expected-returns.md 5.4, quoting Baker, Bradley and Wurgler (2011), Table 1"),
            quoted_table(_gb, "expected-returns.md 5.4, `spikes/m13-portfolio/vol_returns_check.py` and the lab report"),
            mo.md(
                r"""
        **What its correlation with momentum implies.** In GB the per-date rank correlation of the momentum
        and own-volatility scores averages **-0.115**: winners are slightly *calmer*, so low volatility and
        momentum are weakly positively correlated. It does not diversify momentum the way value does
        (factor returns -0.60). The equal-rank blend above did worse than momentum alone, a warning that adding a
        signal with no measured IC at equal weight costs return (it is case B of the section's toy: a third
        signal with no real IC).

        **Do not count a risk preference twice.** The optimiser already holds calmer names for a given
        `lambda`. A low-volatility score in mu pays for the same names again on the return side. A risk
        *preference* is a `lambda`, a cap or a risk target; a *signal* claims that calm stocks earn more than
        the market model says, which is the claim that is weak here.

        **R8 recommendation:** test the low-risk signals in the **lab** first (sign fixed in advance, 1-month
        horizon, GB then DE and US, net of costs, as a rank signal and as an avoid-the-top-quintile filter).
        They enter the blend only as `measured`.
        """
            ),
        ]
    )


@app.cell
def _(SIZES, mo, np, pd, stats):
    # Toy for factor-regression.md 1: the Fama-MacBeth slope on standardised scores is the correlation-aware blend.
    _rng = np.random.default_rng(31)
    _n, _dates = 270, max(40, SIZES.draws // 4)
    _corr = np.array([[1.0, -0.3, 0.1], [-0.3, 1.0, 0.0], [0.1, 0.0, 1.0]])
    _beta = np.array([0.003, 0.002, 0.001])  # assumed monthly return per unit score
    _fm, _ic, _icrank, _dispersion, _rmat = [], [], [], [], []
    for _ in range(_dates):
        _raw = _rng.normal(size=(_n, 3)) @ np.linalg.cholesky(_corr).T
        _z = (_raw - _raw.mean(0)) / _raw.std(0)
        _r = _z @ _beta + 0.08 * _rng.standard_t(4, size=_n) / np.sqrt(2.0)
        _fm.append(np.linalg.lstsq(_z, _r - _r.mean(), rcond=None)[0])
        _ic.append([np.corrcoef(_z[:, j], _r)[0, 1] for j in range(3)])
        _icrank.append([stats.spearmanr(_z[:, j], _r)[0] for j in range(3)])
        _dispersion.append(_r.std())
        _rmat.append(_z.T @ _z / _n)
    _d, _rbar = np.mean(_dispersion), np.mean(_rmat, axis=0)
    # per date: univariate slope = IC x dispersion; multivariate slope = dispersion x R^-1 IC (exact)
    _gap_multi = max(
        float(np.abs(_fm[t] - _dispersion[t] * np.linalg.solve(_rmat[t], _ic[t])).max())
        for t in range(_dates)
    )
    _blend = _d * np.linalg.solve(_rbar, np.mean(_ic, axis=0))
    _blend_rank = _d * np.linalg.solve(_rbar, np.mean(_icrank, axis=0))
    _table = pd.DataFrame(
        {
            "signal": ["signal 1", "signal 2", "signal 3"],
            "true slope (assumed)": _beta,
            "time-mean FM slope": np.mean(_fm, axis=0),
            "D x R^-1 IC (Pearson, averaged)": _blend,
            "same with rank IC": _blend_rank,
        }
    ).round(5)
    mo.vstack(
        [
            mo.md(
                rf"""
        ### Fama-MacBeth slopes are the correlation-aware blend (factor-regression.md, 1)

        On each date, regress next returns on the standardised scores $Z$ (mean 0, variance 1).
        The OLS slope is $\hat\gamma = (Z'Z)^{{-1}}Z'r = R^{{-1}} c$, with $R = Z'Z/N$ the score
        correlation matrix and $c_k = \mathrm{{cov}}(z_k, r) = \mathrm{{IC}}_k \cdot D$ ($D$ = the
        cross-sectional standard deviation of returns, IC = the **Pearson** correlation). So with one signal
        the slope is exactly **IC x D**, and with several it is exactly **D x R^-1 IC**: the
        blend of expected-returns.md 2.1, with `b = R^-1 IC`. Largest per-date gap in this toy
        ({_dates} dates, {_n} names, heavy-tailed returns): **{_gap_multi:.1e}** (rounding error).

        What differs in practice is not the algebra but the inputs: the lab's IC is a **rank** (Spearman)
        IC, the FM mean uses per-date $R$ and $D$ where the blend uses averages, and returns have fat tails.
        The last column shows the rank-IC version: with fat-tailed returns the Pearson IC is smaller than
        the rank IC, so IC x D from a rank IC runs larger than the FM slope. A common factor does not
        change the weights (scale is irrelevant up to `lambda`, expected-returns.md 3.4); a
        different factor per signal would.
        """
            ),
            mo.ui.table(_table, selection=None),
            mo.md(
                "*Illustrative toy: seeded synthetic data, assumed slopes, not evidence about returns. "
                "Check script: `spikes/m13-portfolio/fm_vs_ic_blend.py`.*"
            ),
        ]
    )


@app.cell
def _(mo):
    n_names7 = mo.ui.slider(10, 30, step=1, value=15, label="max names held", show_value=True)
    cap7 = mo.ui.slider(
        0.03, 0.25, step=0.01, value=0.05, label="position cap (max weight)", show_value=True
    )
    obs7 = mo.ui.slider(
        30,
        240,
        step=10,
        value=60,
        label="months of return history for the covariance",
        show_value=True,
    )
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-7"></a>
        ## 7. The optimiser

        **Plain words.** The optimiser picks weights `w` to maximise
        $\mu'w - \lambda\, w'\Sigma w$ minus costs, with `w` long-only (no negatives), summing to 1, each
        at most a **position cap**, and at most a **name cap** names held. The inputs that need care
        are the covariance and the constraints.

        **Covariance: Ledoit-Wolf shrinkage.** With 30 names and 60 months a sample covariance is
        badly estimated: its biggest eigenvalues too big, its smallest too small. The optimiser
        loves those small ones (they look like free diversification) and builds the portfolio on error.
        Ledoit-Wolf pulls the sample covariance towards a simple target by a data-driven amount.
        (The guide's `ledoit_wolf` is a short illustrative version; M13's kernel is task M13.4.)

        **Constraints are shrinkage too** (Jagannathan and Ma, 2003; portfolio-optimisation-methods.md
        3.0): a no-short-sale constraint acts like shrinking the large covariance elements, and a
        position cap pushes further towards 1/N. This is why the note keeps caps and a name limit as the tuning
        surface and declines exotic robust methods.

        **The name cap uses a two-pass heuristic** (library-evaluation-portfolio.md 5.1): solve on every
        name, keep the largest weights, re-solve on those. It is not optimal; a true cardinality
        limit needs a mixed-integer solver.

        Toy, illustrative: 30 true assets with a known covariance, a sample of `T` months of returns.
        """
            ),
            mo.hstack([obs7, n_names7, cap7]),
        ]
    )
    return cap7, n_names7, obs7


@app.cell
def _(
    SIZES,
    alt,
    figure,
    ledoit_wolf,
    mo,
    np,
    obs7,
    pd,
    realised_volatility,
    solve_mv,
    toy_universe,
):
    _u = toy_universe(30, seed=2)
    _true = _u["cov"]
    _n = len(_true)
    _chol = np.linalg.cholesky(_true)
    _rng = np.random.default_rng(8)
    _oos = (
        _rng.standard_normal((SIZES.oos_months, _n)) @ _chol.T
    )  # out-of-sample months from the truth

    def _minvar_free(c):
        x = np.linalg.solve(c, np.ones(_n))
        return x / x.sum()

    def _stats(label, w, c_used):
        return {
            "portfolio": label,
            "est. vol (annual)": float(np.sqrt(w @ c_used @ w * 12)),
            "true vol (annual)": float(np.sqrt(w @ _true @ w * 12)),
            "out-of-sample realised vol": realised_volatility(_oos @ w, periods_per_year=12),
            "smallest weight": float(w.min()),
        }

    _x = _rng.standard_normal((obs7.value, _n)) @ _chol.T
    _sample = np.cov(_x, rowvar=False, bias=True)
    _lw, _k = ledoit_wolf(_x)
    _rows = [
        _stats("sample cov, unconstrained", _minvar_free(_sample), _sample),
        _stats("Ledoit-Wolf, unconstrained", _minvar_free(_lw), _lw),
        _stats("sample cov, long-only", solve_mv(np.zeros(_n), _sample, 1.0, cap=1.0), _sample),
        _stats("Ledoit-Wolf, long-only", solve_mv(np.zeros(_n), _lw, 1.0, cap=1.0), _lw),
        _stats(
            "true cov, long-only (best possible)",
            solve_mv(np.zeros(_n), _true, 1.0, cap=1.0),
            _true,
        ),
        _stats("equal weight 1/N", np.full(_n, 1 / _n), _true),
    ]
    _tab = pd.DataFrame(_rows)
    _eig = pd.concat(
        [
            pd.DataFrame(
                {
                    "rank": np.arange(_n),
                    "eigenvalue": np.sort(np.linalg.eigvalsh(c))[::-1],
                    "covariance": name,
                }
            )
            for name, c in (("true", _true), ("sample", _sample), ("Ledoit-Wolf", _lw))
        ]
    )
    _eig_chart = (
        alt.Chart(_eig)
        .mark_line(point=True)
        .encode(
            x=alt.X("rank:Q", title="eigenvalue rank (largest first)"),
            y=alt.Y("eigenvalue:Q", scale=alt.Scale(type="log"), title="eigenvalue (log scale)"),
            color=alt.Color("covariance:N", title=None),
        )
    )
    _tab_long = _tab.melt(
        "portfolio",
        ["est. vol (annual)", "true vol (annual)"],
        var_name="measure",
        value_name="volatility",
    )
    _bar = (
        alt.Chart(_tab_long)
        .mark_bar()
        .encode(
            x=alt.X(
                "portfolio:N", sort=None, title=None, axis=alt.Axis(labelAngle=-25, labelLimit=220)
            ),
            y=alt.Y("volatility:Q", title="annual volatility"),
            color=alt.Color("measure:N", title=None),
            xOffset="measure:N",
        )
    )
    mo.vstack(
        [
            mo.md(
                f"Ledoit-Wolf shrinkage intensity for this sample: **{_k:.2f}** (0 = keep the sample, 1 = fully the target)."
            ),
            figure(
                _eig_chart,
                "Eigenvalues of the true, sample and shrunk covariance",
                "the sample spectrum is too spread out (tiny smallest values); shrinkage pulls it back towards the truth.",
            ),
            figure(
                _bar,
                "Minimum-variance portfolios: what the optimiser thinks against the truth",
                "the sample-cov portfolios look safer than they are (estimated below true); long-only and shrinkage narrow the gap.",
                width=640,
                height=280,
            ),
            mo.ui.table(_tab.round(4), selection=None),
        ]
    )


@app.cell
def _(
    IC_WHOLE,
    alt,
    cap7,
    figure,
    mo,
    n_names7,
    np,
    pd,
    toy_cov,
    toy_universe,
    two_pass,
):
    LAM7 = 0.25
    _u = toy_universe(60, seed=11)
    _cov = toy_cov(
        _u["vol"], _u["groups"], across=0.05, within=0.15
    )  # lower correlation: a broader book
    _mu = IC_WHOLE * _u["vol"].mean() * _u["z"]
    _w1, _w2 = two_pass(_mu, _cov, LAM7, cap7.value, n_names7.value)
    _order = np.argsort(-_w1)
    _df = pd.DataFrame(
        {
            "name rank by pass-1 weight": np.arange(60),
            "pass 1: every name": _w1[_order],
            "pass 2: at most the name cap": _w2[_order],
        }
    ).melt("name rank by pass-1 weight", var_name="pass", value_name="weight")
    _chart = (
        alt.Chart(_df)
        .mark_bar()
        .encode(
            x=alt.X(
                "name rank by pass-1 weight:O",
                title="name (ordered by pass-1 weight)",
                axis=alt.Axis(labelOverlap=True, values=list(range(0, 60, 5))),
            ),
            y=alt.Y("weight:Q", title="portfolio weight"),
            color=alt.Color("pass:N", title=None),
            xOffset="pass:N",
        )
    )
    mo.vstack(
        [
            mo.md(
                f"Pass 1 holds **{int((_w1 > 1e-4).sum())}** names, pass 2 holds **{int((_w2 > 1e-4).sum())}**; "
                f"largest weight {_w2.max():.1%} (cap {cap7.value:.0%})."
            ),
            figure(
                _chart,
                "Two-pass name limit with a position cap (toy, 60 names)",
                "pass 2 drops the smallest names and the freed weight goes to the rest, never above the cap.",
                width=640,
                height=260,
            ),
        ]
    )


@app.cell
def _(mo):
    pen8 = mo.ui.slider(
        0, 80, step=5, value=10, label="symmetric turnover penalty (bps)", show_value=True
    )
    asym8 = mo.ui.slider(
        0.0,
        1.0,
        step=0.05,
        value=0.25,
        label="asymmetric penalty: share of the real 60 / 10 bps",
        show_value=True,
    )
    lim8 = mo.ui.slider(
        0.05,
        0.60,
        step=0.05,
        value=0.25,
        label="hard limit on total turnover (buys + sells)",
        show_value=True,
    )
    band8 = mo.ui.slider(
        0.0,
        0.04,
        step=0.005,
        value=0.02,
        label="holding band (ignore weight changes below)",
        show_value=True,
    )
    min8 = mo.ui.slider(
        0.0, 0.02, step=0.0025, value=0.005, label="minimum trade (share of NAV)", show_value=True
    )
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-8"></a>
        ## 8. Costs, turnover and R7

        **Plain words.** The signal's edge per month is small, and trading costs are the same size.
        GB costs: **60 bps on buys** (stamp duty 50 bps included), **10 bps on sells**, plus a **flat fee
        per trade**. The spike *assumed* GBP 5 per trade on a GBP 50,000 account, which is **1 bp
        of NAV per trade**; neither number is the user's real tariff. A small trade pays the same
        flat fee as a big one, so it needs a **minimum trade size**.

        Four ways to keep turnover down (all four are arms for the M13 backtest):

        - **penalty**: a cost term in the objective. Symmetric (one number) or asymmetric (60 / 10).
        - **hard limit**: total turnover at most some number.
        - **holding band**: leave a name alone unless its target moved by more than a band.
        - **minimum trade**: skip trades below a size (here applied to every arm).

        Toy (illustrative): 30 names, scores that persist (month-to-month correlation 0.85), IC 0.0396,
        the same universe every month. We compare the *expected* cost drag (bps costs and the flat fee,
        always charged at the real 60 / 10 bps) with the expected gross the toy's own mu promises.
        The toy's edge is small, so a penalty set as high as the real costs **freezes the book**:
        the same over-penalising the note saw with 35 bps in the spike. Lower the penalty sliders to see
        trading return.
        """
            ),
            mo.hstack([pen8, asym8]),
            mo.hstack([lim8]),
            mo.hstack([band8, min8]),
        ]
    )
    return asym8, band8, lim8, min8, pen8


@app.cell
def _(
    BUY_COST,
    FLAT_FEE,
    IC_WHOLE,
    SELL_COST,
    SIZES,
    alt,
    asym8,
    band8,
    figure,
    lim8,
    min8,
    mo,
    np,
    pd,
    pen8,
    skip_small,
    solve_mv,
    toy_universe,
    trade_stats,
):
    _n, _months = SIZES.names, SIZES.months
    _u = toy_universe(_n, seed=4)
    _d = float(_u["vol"].mean())
    _lam = 0.25
    _rng = np.random.default_rng(9)
    _zs = [_rng.normal(0, 1, _n)]
    for _ in range(_months):
        _zs.append(0.85 * _zs[-1] + np.sqrt(1 - 0.85**2) * _rng.normal(0, 1, _n))
    _mus = [IC_WHOLE * _d * z for z in _zs]
    _cov = _u["cov"]
    _pen = pen8.value / 1e4

    def _run(arm):
        w = solve_mv(_mus[0], _cov, _lam)  # built from cash, not counted
        recs = []
        for t in range(1, _months + 1):
            mu = _mus[t]
            if arm == "no cost term":
                tgt = solve_mv(mu, _cov, _lam)
            elif arm == "symmetric penalty":
                tgt = solve_mv(mu, _cov, _lam, w_prev=w, buy=_pen, sell=_pen)
            elif arm == "asymmetric penalty (60/10 scaled)":
                tgt = solve_mv(
                    mu,
                    _cov,
                    _lam,
                    w_prev=w,
                    buy=BUY_COST * asym8.value,
                    sell=SELL_COST * asym8.value,
                )
            elif arm == "hard turnover limit":
                tgt = solve_mv(mu, _cov, _lam, w_prev=w, limit=lim8.value)
            else:  # holding band
                full = solve_mv(mu, _cov, _lam)
                tgt = np.where(np.abs(full - w) < band8.value, w, full)
                tgt = tgt / tgt.sum()
            new = skip_small(tgt, w, min8.value) if min8.value > 0 else tgt
            st = trade_stats(new, w, BUY_COST, SELL_COST, FLAT_FEE)
            recs.append({**st, "gross": float(mu @ new)})
            w = new
        r = pd.DataFrame(recs)
        return {
            "arm": arm,
            "one-way turnover / month": r["turnover"].mean(),
            "trades / month": r["trades"].mean(),
            "expected gross, % / yr": 1200 * r["gross"].mean(),
            "cost drag, % / yr": 1200 * r["cost"].mean(),
        }

    _arms = [
        "no cost term",
        "symmetric penalty",
        "asymmetric penalty (60/10 scaled)",
        "hard turnover limit",
        "holding band",
    ]
    _res = pd.DataFrame([_run(a) for a in _arms])
    _res["net, % / yr"] = _res["expected gross, % / yr"] - _res["cost drag, % / yr"]
    _melt = _res.melt(
        "arm",
        ["expected gross, % / yr", "cost drag, % / yr", "net, % / yr"],
        var_name="measure",
        value_name="% / yr",
    )
    _chart = (
        alt.Chart(_melt)
        .mark_bar()
        .encode(
            x=alt.X("arm:N", sort=_arms, title=None, axis=alt.Axis(labelAngle=-20, labelLimit=200)),
            y=alt.Y("% / yr:Q", title="per cent a year (toy's expected values)"),
            color=alt.Color("measure:N", title=None),
            xOffset="measure:N",
        )
    )
    _turn = (
        alt.Chart(_res)
        .mark_bar(color="#6b7fd7")
        .encode(
            x=alt.X("arm:N", sort=_arms, title=None, axis=alt.Axis(labelAngle=-20, labelLimit=200)),
            y=alt.Y(
                "one-way turnover / month:Q",
                axis=alt.Axis(format="%"),
                title="one-way turnover a month",
            ),
        )
    )
    _gb = pd.DataFrame(
        {
            "Portfolio": [
                "(a) equal-weight universe",
                "(b) equal-weight top 20 by 12-1",
                "(c) mean-variance, LW, cap 10 %, at most 25",
                "(d) (c) + turnover penalty 35 bps",
                "(e) (c) + total turnover limit 0.25",
            ],
            "Net return": ["11.85 %", "20.76 %", "18.35 %", "17.49 %", "19.49 %"],
            "Volatility": ["15.23 %", "18.65 %", "13.74 %", "14.07 %", "14.14 %"],
            "Sharpe": [0.81, 1.10, 1.29, 1.21, 1.33],
            "Max drawdown": ["-53.0 %", "-45.7 %", "-39.2 %", "-50.1 %", "-39.7 %"],
            "Turnover / month (one way)": ["3.3 %", "31.3 %", "32.0 %", "5.4 %", "16.0 %"],
            "Cost drag / yr": ["0.31 %", "4.51 %", "4.57 %", "0.88 %", "2.34 %"],
            "Names": [272.2, 20.0, 23.3, 24.1, 22.9],
        }
    )
    mo.vstack(
        [
            figure(
                _chart,
                "Gross return promised, cost drag and net, by turnover control (toy)",
                "the no-cost-term arm promises the most gross but pays the most; controls give up gross to save cost.",
                width=640,
                height=280,
            ),
            figure(
                _turn,
                "One-way turnover by turnover control (toy)",
                "penalty, limit and band all cut turnover; the size of the cut is set by the knob, not by theory.",
                width=640,
                height=220,
            ),
            mo.ui.table(_res.round(3), selection=None),
            mo.md(
                "**The spike's real GB figures (quoted).** GB lab panel 2006-09 to 2026-12 (20.3 years), "
                "net of costs, IC 0.0396, lambda 1, assumed flat fee GBP 5 on an assumed GBP 50,000 account, "
                "Sharpe with a risk-free rate of 0. **In sample and survivorship-biased:** the numbers test "
                "machinery and say nothing about future returns."
            ),
            mo.ui.table(_gb, selection=None, page_size=10),
            mo.md(
                "*Source: library-evaluation-portfolio.md 5.2 (the spike's main table).* "
                "Readings kept to what that note says: costs are the same size as the edge in (b) and (c) "
                "(4.5 to 4.6 points a year); the 35 bps penalty in (d) cuts turnover to 5 % but gives up about "
                "5 points of gross return and drawdown rises; the hard limit in (e) is the middle and scored the "
                "best Sharpe. These are single runs on one path."
            ),
            mo.md(
                r"""
        **The evidence on the band disagrees** (expected-returns.md 8.3): the literature (Novy-Marx and
        Velikov) finds a buy/hold spread the most effective cost cut, while our own lab found the
        0.5 holding band does *not* help in GB (post-2009 12-month banded net 1.7 to 2.3 % against 2.7 to 3.3 %
        for the plain top quartile; signal-lab-gb-costs.md). The settings differ, so the note says to
        test the arms.

        **R7 recommendation:** a penalty in the objective, **asymmetric by side** (buy 60, sell 10), plus
        a **minimum trade** for the flat fee; run a hard limit and a holding band as extra arms in the walk-forward
        backtest. Replace the assumed GBP 5 and GBP 50,000 with the user's real tariff and account size.
        """
            ),
        ]
    )


@app.cell
def _(mo):
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-9"></a>
        ## 9. Market state and R6

        **The idea.** Momentum has crashes: after a market fall, losers rebound violently and a
        long-short momentum portfolio, which is short them, loses. A tempting fix is to cut the
        momentum tilt in mu when the market looks stressed.

        **Volatility is a legitimate input here.** Volatility-managed momentum (Barroso and Santa-Clara;
        Moreira and Muir) scales a strategy's exposure by its own recent volatility, and Daniel and
        Moskowitz forecast momentum's mean from a bear-market indicator times market variance. Both use
        volatility to decide *how much* momentum to hold. What differs from a per-name volatility term is
        the object: they scale a whole strategy over time; they do not rank the names.

        **Why the note still keeps market state out of the cross-sectional mu (R6).** Not because volatility is
        barred. The crash is mostly in the **loser leg** (Daniel and Moskowitz, 2016), which a long-only book
        does not hold, so the evidence for scaling is for long-short or levered momentum (in the full text, both
        Barroso and Santa-Clara and Moreira and Muir scale the long-short factor without constraints, with weights up
        to 2.00 in the first, and neither reports a long-only result). Our own check on a
        long-only, unlevered GB book (below) shows **no Sharpe gain** from scaling, and the momentum IC is lower in
        high-volatility and post-decline states but the difference is not established.

        **What to do instead:** keep mu static in market state for now. Test, as walk-forward arms,
        (a) a **separate optional overlay** (`exposure_scale` between 0 and 1, a cash share, from
        deterministic `MarketStateResult` fields, applied *after* the optimiser and recorded in the output) and
        (b) a **conditional IC** chosen by market-state tercile from earlier months. Either enters if it adds
        net of costs; a lab report of the IC by market state is the cheap first step.
        """
            ),
        ]
    )


@app.cell
def _(alt, figure, mo, pd, quoted_table):
    # Figures quoted from expected-returns.md section 7 (Daniel and Moskowitz 2016, NBER w20439).
    _q = pd.DataFrame(
        {
            "episode": [
                "Jul-Aug 1932",
                "Jul-Aug 1932",
                "Jul-Aug 1932",
                "Mar-May 2009",
                "Mar-May 2009",
            ],
            "portfolio": ["market", "winner decile", "loser decile", "market", "loser decile"],
            "return, %": [82, 32, 232, 26, 163],
        }
    )
    _chart = (
        alt.Chart(_q)
        .mark_bar()
        .encode(
            x=alt.X("episode:N", title="rebound episode", axis=alt.Axis(labelAngle=0)),
            y=alt.Y("return, %:Q", title="return over the episode, %"),
            color=alt.Color("portfolio:N", title=None),
            xOffset="portfolio:N",
        )
    )
    mo.vstack(
        [
            figure(
                _chart,
                "Momentum crash episodes: where the rebound was (quoted)",
                "the losers rose far more than the market; the winner decile, which a long-only book holds, still rose.",
                width=520,
            ),
            quoted_table(
                _q,
                "expected-returns.md 7, quoting Daniel and Moskowitz (2016); the winner figure for 2009 is not given there",
            ),
            mo.md(
                "Arithmetic from those quoted numbers (1932): a long-short portfolio, long the winner decile "
                "and short the loser decile, got 32 - 232 = **-200 points** over the episode. "
                "A long-only book holding winners got **+32 %**: it lagged the market (+82 %) but did not "
                "lose. That is why the note does not scale a long-only tilt on market state. "
                "(Winner beta can exceed 2 after large market rises, so this is not a claim of safety.)"
            ),
        ]
    )


@app.cell
def _(mo, pd, quoted_table):
    _ic = pd.DataFrame(
        {
            "market state (tercile, 81 months each)": [
                "market volatility, lowest third",
                "market volatility, middle third",
                "market volatility, highest third",
                "24-month market return, lowest third",
                "24-month market return, middle third",
                "24-month market return, highest third",
            ],
            "momentum rank IC": [0.0467, 0.0318, 0.0095, 0.0050, 0.0413, 0.0417],
            "naive t": [3.03, 1.97, 0.38, 0.22, 2.11, 2.81],
        }
    )
    _managed = pd.DataFrame(
        {
            "Book (GB, 2006-2026, in sample)": ["top 20 momentum", "mean-variance book"],
            "Sharpe unmanaged": ["1.08 to 1.09", "1.25 to 1.27"],
            "Sharpe managed, no leverage": ["1.03 to 1.09", "1.18 to 1.27"],
            "max drawdown unmanaged": ["-45.7 %", "-39.2 %"],
            "max drawdown managed": ["-44.7 to -45.3 %", "-36.5 to -38.5 %"],
        }
    )
    mo.vstack(
        [
            mo.md(
                "**Our checks on the GB panel (quoted, new).** The momentum IC by the equal-weight market's "
                "state: weaker in high-volatility states and after market falls, as Daniel and Moskowitz found, "
                "but the low-minus-high difference of about 0.037 has a standard error near 0.03, so it is "
                "not established:"
            ),
            quoted_table(_ic, "expected-returns.md 7, `spikes/m13-portfolio/ic_by_state.py` (terciles over the whole sample, overlapping windows)"),
            mo.md(
                "Scaling each day's return by `min(1, target / trailing volatility of the book)` (windows 63 and "
                "126 sessions, daily or monthly steps, the rest in cash, no scaling costs): no reliable Sharpe "
                "gain, a small drawdown gain, and net return lower by about 2 to 2.7 points. With leverage "
                "(cap 1.5, not allowed for us) the Sharpe rose by 0.02 to 0.08."
            ),
            quoted_table(_managed, "expected-returns.md 7, `spikes/m13-portfolio/vol_managed_check.py`; ranges over the four window and step settings"),
        ]
    )


@app.cell
def _(mo):
    tail10 = mo.ui.slider(60, 480, step=20, value=240, label="months of history", show_value=True)
    level10 = mo.ui.dropdown(options=["95 %", "99 %"], value="95 %", label="CVaR level")
    dist10 = mo.ui.radio(
        options=["normal", "fat-tailed (Student t, 4 df)"],
        value="normal",
        label="return distribution",
    )
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-10"></a>
        ## 10. Why not skfolio, Black-Litterman, CVaR, worst-case risk or cross-validation?

        The library evaluation left one question open: would M13 want skfolio, which has all five?
        The methods note says **no**, because none of the methods clears the bar on evidence for a
        long-only, 15 to 30 name, monthly hand-traded book. It is mostly abstract-level reading, so the
        verdicts are firm but not deep.

        | Method | Verdict | Reason | Would reopen if |
        |---|---|---|---|
        | Black-Litterman | **Not now** | With a score on every stock it is only shrinkage of our tilt towards a prior; IC already is the confidence. A benchmark-relative mode is five lines of cvxpy (tracking-error or L1 term) | M13 runs against a benchmark with a tracking-error budget |
        | Worst-case / robust risk | **No** | Robust sets are shown to be (close to) Bayesian shrinkage, hard to calibrate, not reliably better out of sample; LW + cap + turnover limit already do the job | Weights unstable month to month after LW, or an IC so uncertain it needs a set |
        | CVaR / CDaR objective | **No** (report as a metric) | Tail estimation error is much larger than variance error and the optimiser amplifies it; 240 months hold about 12 tail points | A tail *constraint* is wanted, or real-data evidence CVaR beats variance |
        | Cross-validated selection | **Not now** | 240 overlapping, regime-dependent months make selection noisy; each tuned knob adds overfitting; a sensitivity table is more honest | More markets or years, or a many-parameter blend (then CPCV for the *backtest*) |
        | skfolio | **Not justified** | None of the above is needed; its `max_turnover` is per asset; its `cholesky(lower=True)` path is wrong on this machine | Two or more of the above become real requirements and scipy#26388 is fixed |

        (portfolio-optimisation-methods.md section 2 and 4; library-evaluation-portfolio.md F1 and F4.)
        The silent scipy defect is a good reason to own a small optimiser: `scipy.linalg.cholesky(lower=True)`
        returns a non-triangular matrix with Apple Accelerate on scipy 1.18 (issue 26388). numpy's
        `cholesky` is correct, and the plan uses it.

        **One figure: why CVaR is noisy.** A 95 % CVaR averages the worst 5 % of months: with 240 months,
        **12 observations**; a 99 % CVaR, 2 to 3. Volatility uses all 240. Below, each is estimated on
        many simulated histories (toy). A tight histogram around 1 is a trustworthy estimate.
        """
            ),
            mo.hstack([tail10, level10, dist10]),
        ]
    )
    return dist10, level10, tail10


@app.cell
def _(SIZES, alt, dist10, figure, level10, mo, np, pd, stats, tail10):
    _a = 0.95 if level10.value.startswith("95") else 0.99
    _t = tail10.value
    _rng = np.random.default_rng(13)
    _fat = dist10.value.startswith("fat")
    _df_t = 4

    def _draw(size):
        if _fat:
            return _rng.standard_t(_df_t, size) * np.sqrt((_df_t - 2) / _df_t)  # unit variance
        return _rng.standard_normal(size)

    if _fat:
        _q = stats.t.ppf(_a, _df_t)
        _cvar_true = (
            (stats.t.pdf(_q, _df_t) / (1 - _a))
            * (_df_t + _q**2)
            / (_df_t - 1)
            * np.sqrt((_df_t - 2) / _df_t)
        )
    else:
        _cvar_true = stats.norm.pdf(stats.norm.ppf(_a)) / (1 - _a)
    _x = _draw((SIZES.draws, _t))
    _vol_hat = _x.std(axis=1, ddof=1)
    _k = max(round(_t * (1 - _a)), 1)
    _cvar_hat = -np.sort(_x, axis=1)[:, :_k].mean(axis=1)
    _df = pd.DataFrame(
        {
            "estimate / truth": np.concatenate([_vol_hat, _cvar_hat / _cvar_true]),
            "estimator": ["volatility (sd)"] * SIZES.draws
            + [f"CVaR {level10.value.split()[0]} %"] * SIZES.draws,
        }
    )
    _hist = (
        alt.Chart(_df)
        .mark_bar(opacity=0.6)
        .encode(
            x=alt.X(
                "estimate / truth:Q",
                bin=alt.Bin(maxbins=50),
                title="estimate divided by the true value",
            ),
            y=alt.Y("count():Q", stack=None, title="number of histories"),
            color=alt.Color("estimator:N", title=None),
        )
    )
    _cv = float(_cvar_hat.std() / _cvar_hat.mean())
    _vv = float(_vol_hat.std() / _vol_hat.mean())
    mo.vstack(
        [
            mo.md(
                f"With {_t} months the CVaR rests on **{_k}** tail observations. Relative noise "
                f"(standard deviation over mean): volatility **{_vv:.0%}**, CVaR **{_cv:.0%}**."
            ),
            figure(
                _hist,
                "Estimation noise: volatility against CVaR (toy, simulated histories)",
                "the CVaR histogram is wider than the volatility one, and wider again with fat tails or a 99 % level.",
                width=600,
            ),
        ]
    )


@app.cell
def _(mo):
    theta11 = mo.ui.slider(
        0.0, 3.0, step=0.25, value=1.5, label="parametric tilt theta", show_value=True
    )
    topn11 = mo.ui.slider(8, 20, step=2, value=12, label="top-N", show_value=True)
    band11 = mo.ui.slider(
        1.0, 3.0, step=0.25, value=2.0, label="band: hold while rank is within N x", show_value=True
    )
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-11"></a>
        ## 11. Alternatives ranked

        Four policies, all behind one interface so the walk-forward backtest can compare them
        (expected-returns.md 2.2). Ranks 2 to 4 need **no mu** and no covariance.

        | Rank | Policy | Why this place | Evidence |
        |---|---|---|---|
        | 1 | **Mean-variance blend**: blended score, mu, Ledoit-Wolf, caps and costs | Reuses the risk model, caps and cost terms; the only option that prices diversification | Reasoning plus our in-sample spike; **no source compares it with simpler weighting out of sample** |
        | 2 | **Parametric policy**: `w = (1 + theta z) / N`, cut at zero, renormalised | No covariance or mu; one number `theta` | Brandt, Santa-Clara, Valkanov (full text): split-sample results, no mean-variance comparator |
        | 3 | **Rank-weighted tilt**: weight proportional to the positive part of the score | Simple, robust to outliers, cheap to explain | Asness et al. (long-short, no cost study) |
        | 4 | **Equal-weight top-N with a band** | The cheapest baseline; the spike's portfolio (b) | Novy-Marx and Velikov for the band; our lab says the band does not help in GB |

        The ranking of 1 above 2 to 4 rests on reasoning and the in-sample spike (Sharpe 1.29 against
        1.10 for equal-weight top 20, survivorship-biased). **M13 should run all four walk-forward before 1 is final.**

        Toy: the same 30 scores (and last month's scores, to measure turnover) go through each policy,
        all with a 10 % cap.
        """
            ),
            mo.hstack([theta11, topn11, band11]),
        ]
    )
    return band11, theta11, topn11


@app.cell
def _(
    IC_POST,
    alt,
    band11,
    cap_weights,
    figure,
    mo,
    np,
    pd,
    solve_mv,
    theta11,
    topn11,
    toy_universe,
    unit_score,
):
    _n = 30
    _u = toy_universe(_n, seed=6)
    _rng = np.random.default_rng(17)
    _z_prev, _ = unit_score(0.85 * _u["raw"] + np.sqrt(1 - 0.85**2) * _rng.normal(0, 1, _n))
    _d = float(_u["vol"].mean())
    _cap, _lam = 0.10, 1.0

    def _mv(z):
        return solve_mv(IC_POST * _d * z, _u["cov"], _lam, _cap)

    def _param(z):
        return cap_weights(np.maximum(1 + theta11.value * z, 0) / _n, _cap)

    def _rank_tilt(z):
        return cap_weights(np.maximum(z, 0) + 1e-12, _cap)

    def _top(z, held=None):
        order = np.argsort(-z)
        rank = np.empty(_n, int)
        rank[order] = np.arange(_n)
        n_top = topn11.value
        if held is None:
            keep = order[:n_top]
        else:
            stay = [i for i in np.flatnonzero(held > 0) if rank[i] < band11.value * n_top]
            stay = sorted(stay, key=lambda i: rank[i])[:n_top]
            fill = [i for i in order if i not in stay][: n_top - len(stay)]
            keep = np.array(list(stay) + fill)
        w = np.zeros(_n)
        w[keep] = 1.0 / n_top
        return w

    _prev = {
        "mean-variance blend": _mv(_z_prev),
        "parametric": _param(_z_prev),
        "rank-weighted tilt": _rank_tilt(_z_prev),
        "top-N + band": _top(_z_prev),
    }
    _now = {
        "mean-variance blend": _mv(_u["z"]),
        "parametric": _param(_u["z"]),
        "rank-weighted tilt": _rank_tilt(_u["z"]),
        "top-N + band": _top(_u["z"], _prev["top-N + band"]),
    }
    _order = np.argsort(-_u["z"])
    _long = pd.concat(
        [
            pd.DataFrame({"name": np.arange(_n), "weight": w[_order], "policy": p})
            for p, w in _now.items()
        ]
    )
    _chart = (
        alt.Chart(_long)
        .mark_bar()
        .encode(
            x=alt.X(
                "name:O",
                title="names ordered by score, best first",
                axis=alt.Axis(labelOverlap=True, values=list(range(0, _n, 5))),
            ),
            y=alt.Y("weight:Q", title="weight"),
            color=alt.Color("policy:N", legend=None),
        )
        .properties(width=520, height=110)
        .facet(row=alt.Row("policy:N", title=None, sort=list(_now)))
    )
    _tab = pd.DataFrame(
        [
            {
                "policy": p,
                "names held": int((w > 1e-4).sum()),
                "largest weight": float(w.max()),
                "mean own vol held": float(w @ _u["vol"]),
                "one-way turnover vs last month": float(np.abs(w - _prev[p]).sum() / 2),
                "mean score held": float(w @ _u["z"]),
            }
            for p, w in _now.items()
        ]
    )
    mo.vstack(
        [
            figure(
                _chart,
                "Weights from the same scores under four policies (toy, 30 names)",
                "the optimiser also reacts to risk (it avoids volatile names); the other three follow the score alone.",
                width=None,
            ),
            mo.ui.table(_tab.round(3), selection=None),
            mo.md(
                "Notice the turnover column: the band keeps last month's names while they stay in range, "
                "so it trades least; the others follow the score as it changes. (Toy scores, not a result.)"
            ),
        ]
    )


@app.cell
def _(mo):
    mo.md(r"""
    <a id="sec-12"></a>
    ## 12. The rulings, as a checklist

    Tick what you accept. Each item has the recommendation and a one-line reason. Ticking only
    counts here on this page (nothing is saved); it is a reading aid, not a decision record.
    """)


@app.cell
def _(mo):
    _items = [
        (
            "R1",
            "Which volatility in Grinold's rule",
            "**One cross-sectional dispersion as the default; own (residual) volatility as a tested arm.**",
            "The default pairs with the IC we measure (raw rank IC); Grinold's own rule is the own-volatility arm, so dispersion is our departure from him. The two earned the same at matched portfolio volatility on GB; own-vol mu holds names 31 to 33 % more volatile, a property, not a violation.",
        ),
        (
            "R2",
            "Which IC feeds mu",
            "**Recent walk-forward IC** (post-2009 0.0249); McLean-Pontiff haircut (0.0166) as a stress case.",
            "The whole-sample IC is in sample and the post-2009 IC is 63 % of it; scale matters mostly via costs and relative signal weights.",
        ),
        (
            "R3",
            "Signals without a measurable IC (value, quality)",
            "**Not on their own estimate**: only a ruled, labelled, capped prior IC, or after validation; never from an AI lens.",
            "Free fundamentals are short and not point-in-time, so no honest IC exists yet; AI output never becomes a number.",
        ),
        (
            "R4",
            "Blend rule",
            "**Equal weight as the shrinkage target**, IC-proportional as the data end, `delta` by months of history.",
            "Estimated weights are noisy: equal weights beat estimated ones with negatively correlated signals even at 380 months.",
        ),
        (
            "R5",
            "Definition of lambda",
            "**A names or risk target**, not a free tuning knob.",
            "Scaling mu is the same as changing lambda, so tuning it against an in-sample IC is overfitting.",
        ),
        (
            "R6",
            "Market state",
            "**Not in the cross-sectional mu for now**; test an optional exposure overlay and a conditional IC as arms.",
            "The evidence is for long-short momentum; our long-only unlevered check shows no Sharpe gain and the IC-by-state difference is not established. Volatility is an allowed input.",
        ),
        (
            "R7",
            "Cost handling",
            "**Asymmetric penalty** (60 / 10 bps) **plus a minimum trade**; test a hard limit and a holding band as arms.",
            "The lab and the literature disagree on the band, and a flat fee punishes small trades.",
        ),
        (
            "R8",
            "Volatility or low risk as a signal",
            "**Test it in the lab first** (low volatility, low beta, residual volatility; sign fixed in advance); it enters the blend only as `measured`.",
            "GB lab IC about zero, calm stocks earn about the market return at less risk, and a risk preference already lives in lambda.",
        ),
        (
            "L1",
            "Build or buy the optimiser",
            "**Own kernels and a thin cvxpy model**; skfolio, bt and scikit-learn stay test oracles.",
            "Not one of Black-Litterman, robust risk, CVaR or cross-validation clears the evidence bar; skfolio's `max_turnover` is per asset and its cholesky path is wrong on this machine.",
        ),
        (
            "L2",
            "cvxpy dependency group",
            "**Add `cvxpy` as the only new dependency in a `portfolio` group**, imported lazily.",
            "The lock file changes at that point (task M13.5), so it needs your approval; the app and lenses never import it.",
        ),
        (
            "L3",
            "Flat fee and account size",
            "**Replace the assumed GBP 5 and GBP 50,000** with your real tariff and account size.",
            "The cost drag in the spike (4.5 points a year) is sensitive to both; neither is IG's tariff.",
        ),
        (
            "L4",
            "Turnover control",
            "**Decide by walk-forward backtest** of penalty, limit and band; start with the asymmetric penalty and minimum trade.",
            "The spike's single runs differ widely (turnover 32 % to 5 %) and give no best setting.",
        ),
        (
            "L5",
            "Store access path for the backtest",
            "**Give `get` an offline short-circuit** that serves stored data without write access (task M13.3), instead of cloning a writable store per worktree.",
            "A screen-based population cannot load from a read-only store even offline (finding F3).",
        ),
    ]
    boxes = mo.ui.array([mo.ui.checkbox() for _ in _items])
    mo.vstack(
        [
            mo.md(
                f"**{len(_items)} items**: R1 to R8 from the expected-returns note, L1 to L5 from the library evaluation."
            ),
            *[
                mo.hstack(
                    [box, mo.md(f"**{code}. {topic}.** {rec}  \n*Why:* {why}")],
                    justify="start",
                    align="start",
                )
                for box, (code, topic, rec, why) in zip(boxes.elements, _items, strict=True)
            ],
        ]
    )
    return (boxes,)


@app.cell
def _(boxes, mo):
    mo.md(
        f"**Accepted so far: {sum(boxes.value)} of {len(boxes.value)}.** Anything unticked is left for discussion."
    )


@app.cell
def _(mo):
    mo.md(r"""
    ### What would change the verdict (expected-returns.md 10)

    - A walk-forward backtest of the four policy arms with asymmetric costs: if equal-weight top-N with a
      band or a parametric policy is within noise of the optimiser net of costs, the simpler policy wins.
    - The own-volatility arm walk-forward and in more markets: a clear net gain per unit of risk moves the R1 default to
      own volatility (with the IC measured on volatility-scaled returns).
    - A lab test of the low-risk signals and an IC split by market state (R8, R6).
    - Measured value and quality ICs with point-in-time data, and measured score correlations.
    - A reliable transfer-coefficient estimate for a 15 to 30 name capped book.

    All figures from the spike are in sample and survivorship-biased. This guide's toys show mechanisms;
    they are not evidence about returns.
    """)


if __name__ == "__main__":
    app.run()
