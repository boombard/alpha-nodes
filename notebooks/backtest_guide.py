"""A short guide to the walk-forward portfolio backtest and its arms.

A marimo notebook for a human reader. Every figure is computed by the backtest code itself
(`alpha_nodes.backtest`: `run_arm`, `benchmark_series`, `walk_forward_evidence`, `performance_rows`,
`render_text`, the report's frames and `backtest.storage`) and the covariance kernels, on one seeded
synthetic panel (three markets, 60 names, 7 years of month ends); no network, no store. An explainer,
not research: the synthetic numbers say nothing about the strategy. Real-data results belong to the
backtest research note (TASK-266), not here.

Open it:   uv run --group notebooks marimo edit notebooks/backtest_guide.py
Read only: uv run --group notebooks marimo run notebooks/backtest_guide.py

The first cell that runs the arms takes about half a minute; everything after it is instant.

Design: documentation/design/finance/evaluation.md (Portfolio backtest); the portfolio rules it reuses are
in documentation/design/finance/portfolio.md. Companions: notebooks/portfolio_guide.py (why the portfolio
step is built the way it is), notebooks/signal_lab_guide.py (the IC, the EWC t and the Holm tiers).
"""
# pyright: reportInvalidTypeForm=false, reportUnusedExpression=false, reportUnknownMemberType=false
# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false
# (marimo passes imports between cells as parameters, and a cell shows its last expression.)

import marimo

__generated_with = "0.26.0"
app = marimo.App(width="medium", app_title="Backtest guide")


@app.cell
def _():
    import marimo as mo

    return (mo,)


@app.cell
def _():
    import tempfile
    from datetime import UTC, date, datetime
    from pathlib import Path

    import altair as alt
    import numpy as np
    import pandas as pd
    from alpha_nodes.backtest.evidence import ic_series, walk_forward_evidence
    from alpha_nodes.backtest.inputs import BacktestPanel
    from alpha_nodes.backtest.loop import benchmark_series, run_arm
    from alpha_nodes.backtest.metrics import coverage_summary, performance_rows
    from alpha_nodes.backtest.models import (
        ArmSpec,
        BacktestMarket,
        BacktestReport,
        BacktestSpec,
        CandidateSpec,
        EvidenceSpec,
        SymbolInfo,
    )
    from alpha_nodes.backtest.report import BIASES_TITLE, render_text
    from alpha_nodes.backtest.storage import list_backtests, load_backtest, save_backtest
    from alpha_nodes.evaluation.metrics import tstats
    from alpha_nodes.evaluation.report import P_T3, Family, tier
    from alpha_nodes.evaluation.signals import compute_signal, sample_levels
    from alpha_nodes.evaluation.synthetic import synthetic_panel
    from alpha_nodes.kernels import ledoit_wolf, ledoit_wolf_single_index, peer_percentile
    from alpha_nodes.kernels.portfolio import return_dispersion
    from alpha_nodes.portfolio.build import monthly_covariance, region_of
    from alpha_nodes.portfolio.models import BlendSpec, CostModel, PortfolioSpec, SignalSpec

    _ = alt.data_transformers.disable_max_rows()
    return (
        P_T3,
        UTC,
        ArmSpec,
        BIASES_TITLE,
        BacktestMarket,
        BacktestPanel,
        BacktestReport,
        BacktestSpec,
        BlendSpec,
        CandidateSpec,
        CostModel,
        EvidenceSpec,
        Family,
        Path,
        PortfolioSpec,
        SignalSpec,
        SymbolInfo,
        alt,
        benchmark_series,
        compute_signal,
        coverage_summary,
        date,
        datetime,
        ic_series,
        ledoit_wolf,
        ledoit_wolf_single_index,
        list_backtests,
        load_backtest,
        monthly_covariance,
        np,
        pd,
        peer_percentile,
        performance_rows,
        region_of,
        render_text,
        return_dispersion,
        run_arm,
        sample_levels,
        save_backtest,
        synthetic_panel,
        tempfile,
        tier,
        tstats,
        walk_forward_evidence,
    )


@app.cell
def _(mo):
    mo.md(
        r"""
        # The walk-forward backtest

        The portfolio step (`documentation/design/finance/portfolio.md`) turns this month's signals into target
        weights. The backtest asks: *what would it have returned, net of costs, if we had run it every month on the
        data of that month?* It re-runs the live pipeline at each month end of the past, trades with the cost model,
        earns the next month's return, and repeats. This guide explains the loop, each **arm** (a variant of it), the
        report and the biases every result carries.

        > **Everything below runs on seeded synthetic prices.** Three made-up markets, 60 names, random-walk returns
        > with a planted spread of winners and losers. The numbers illustrate how the machinery behaves; they say
        > **nothing** about the strategy. Real results are in TASK-266's note, not here.

        1. The pipeline at one formation date
        2. Walk-forward evidence: why there is no look-ahead
        3. Costs and turnover
        4. Arms: what each one changes
        5. The risk model: three covariance estimators and the own-volatility mu
        6. Benchmarks
        7. Reading the report: metrics, EWC t, Holm tiers
        8. The biases block
        9. Running a real backtest
        """
    )
    return


@app.cell
def _(
    BacktestMarket,
    BacktestPanel,
    BacktestSpec,
    BlendSpec,
    CandidateSpec,
    CostModel,
    EvidenceSpec,
    PortfolioSpec,
    SignalSpec,
    date,
    pd,
    region_of,
    synthetic_panel,
):
    from alpha_nodes.evaluation.models import PanelCoverage

    MARKETS = {
        "GB": (".L", "XLON", "GBP", 1),
        "DE": (".DE", "XETR", "EUR", 2),
        "US": ("", "XNYS", "USD", 3),
    }

    def _market_panel(name: str, suffix: str, seed: int):
        """One market's synthetic panel: 20 names, 7 years, a planted spread of drifts, symbols renamed per market."""
        base = synthetic_panel(
            20, 7, seed=seed, sectors=5, drift_dispersion=0.1, listing_spread=0.0
        )
        names = {c: f"{c}{suffix}" for c in base.tr.columns}
        return base.model_copy(
            update={
                "market": name,
                "tr": base.tr.rename(columns=names),
                "close": base.close.rename(columns=names),
                "sectors": {names[c]: s for c, s in base.sectors.items()},
                "coverage": PanelCoverage(
                    market=name,
                    members=20,
                    with_prices=20,
                    exclusions=[],
                    late_start=[],
                    suspect_bars=0,
                ),
            }
        )

    _panels = {m: _market_panel(m, sfx, seed) for m, (sfx, _mic, _cur, seed) in MARKETS.items()}
    _tr = pd.concat([p.tr for p in _panels.values()], axis=1)
    _day = pd.DatetimeIndex(_tr.index)
    _country = {s: m for m, p in _panels.items() for s in p.tr.columns}
    PANEL = BacktestPanel(
        panels=_panels,
        listing_country=_country,
        region={s: region_of(c) for s, c in _country.items()},
        sector={s: x for p in _panels.values() for s, x in p.sectors.items()},
        currency={s: MARKETS[c][2] for s, c in _country.items()},
        base_tr=_tr,  # already "in base currency": the synthetic panel has no FX
        formation=pd.DatetimeIndex(_tr.groupby([_day.year, _day.month]).tail(1).index),
        coverage={m: p.coverage for m, p in _panels.items()},
    )
    COST = CostModel(
        buy_bps={"GB": 60, "DE": 15, "US": 10},
        sell_bps={"GB": 10, "DE": 15, "US": 10},
        flat_fee={"GB": 8.0, "DE": 0.0, "US": 10.0},
        fx_bps=70,
        source="toy numbers in the shape of the ig-uk costs",
    )
    SPEC_BASE = {
        "markets": [
            BacktestMarket(name=m, calendar_mic=mic, symbols=list(_panels[m].tr.columns))
            for m, (_sfx, mic, _cur, _seed) in MARKETS.items()
        ],
        "history_start": date(2018, 1, 1),
        "start": date(2021, 1, 29),
        "signals": [
            SignalSpec(signal_id="mom_12_1", source="peer_distribution", field="mom_12_1"),
            SignalSpec(signal_id="season_1y", source="peer_distribution", field="season_1y"),
        ],
        "min_peers": 5,
        "evidence": EvidenceSpec(window="expanding", min_months=18),
        "blend": BlendSpec(weighting="ic", shrink_to_equal=0.25, max_prior_weight=0.4),
        "candidates": CandidateSpec(mode="quota", per_region={"Europe": 14, "Americas": 8}),
        "portfolio": PortfolioSpec(
            base_currency="GBP", account_value=40_000, max_names=12, max_weight=0.10,
            sector_cap=0.25, region_level="un_region", cov_window=52, cost=COST,
        ),
    }  # fmt: skip
    return PANEL, SPEC_BASE


@app.cell
def _(ArmSpec, BacktestSpec, BlendSpec, CandidateSpec, EvidenceSpec, SPEC_BASE):
    ARM_NOTES = {
        "base": "The base settings: IC-weighted blend, region-quota candidates, mean-variance with Ledoit-Wolf covariance, 12 names at most, 10 % cap.",
        "top_n_equal": "`policy: top_n_equal`: no optimiser; the best `max_names` candidates, equal weight.",
        "max_weight": "`max_weight: 0.09`: a tighter single-name cap.",
        "region_caps": "`region_caps`: at most 70 % Europe and 50 % Americas.",
        "screen": "`candidates.mode: screen`: the optimiser sees every scored name, not the regional top names.",
        "pool_markets": "`blend.pool_markets: 0.5`: half of each signal's per-market IC replaced by the cross-market mean.",
        "equal_blend": "`blend.weighting: equal`: every signal gets the same weight, whatever its IC.",
        "ridge_blend": "`blend.weighting: ridge`: ridge Fama-MacBeth weights `(R + lambda I)^-1 IC` that account for correlated signals.",
        "cov_single_index": "`cov_estimator: single_index`: Ledoit-Wolf towards the one-factor (market-model) target.",
        "cov_pca": "`cov_estimator: pca`: 3 statistical factors plus specific variance.",
        "rolling_24": "`evidence: rolling`: each month's IC evidence from the last 24 months only, not all past months.",
        "mu_own_vol": "`mu_scale: own_vol`: each name's `mu` is its own volatility times its score (Grinold), not one shared dispersion.",
    }
    # The real history has 25 years, so a 60-month window is shorter than expanding. This panel has 84 months
    # (about 47 formation dates run), so a 60-month window would equal the expanding one; 24 months (with the
    # 18-month minimum) is the longest window that still differs from it.
    ROLLING_EVIDENCE = EvidenceSpec(window="rolling", window_months=24, min_months=18)
    ARMS = [
        ArmSpec(name="base"),
        ArmSpec(name="top_n_equal", portfolio_overrides={"policy": "top_n_equal"}),
        ArmSpec(name="max_weight", portfolio_overrides={"max_weight": 0.09}),
        ArmSpec(name="region_caps", portfolio_overrides={"region_caps": {"Europe": 0.7, "Americas": 0.5}}),
        ArmSpec(name="screen", candidates=CandidateSpec(mode="screen")),
        ArmSpec(name="pool_markets", blend=BlendSpec(pool_markets=0.5)),
        ArmSpec(name="equal_blend", blend=BlendSpec(weighting="equal")),
        ArmSpec(name="ridge_blend", blend=BlendSpec(weighting="ridge")),
        ArmSpec(name="cov_single_index", portfolio_overrides={"cov_estimator": "single_index"}),
        ArmSpec(name="cov_pca", portfolio_overrides={"cov_estimator": "pca", "pca_factors": 3}),
        ArmSpec(name="rolling_24", evidence=ROLLING_EVIDENCE),
        ArmSpec(name="mu_own_vol", portfolio_overrides={"mu_scale": "own_vol"}),
    ]  # fmt: skip
    SPEC = BacktestSpec(**SPEC_BASE, arms=ARMS, benchmarks=["screen_equal", "candidates_equal"])
    return ARMS, ARM_NOTES, ROLLING_EVIDENCE, SPEC


@app.cell
def _(
    ArmSpec,
    BacktestReport,
    EvidenceSpec,
    PANEL,
    SPEC,
    SymbolInfo,
    UTC,
    benchmark_series,
    coverage_summary,
    datetime,
    performance_rows,
    run_arm,
):
    # The only slow cell: every arm and benchmark is the real loop. `run_arm` is pure.
    SERIES = [run_arm(PANEL, SPEC, arm) for arm in SPEC.arms]
    BENCH = [benchmark_series(PANEL, SPEC, name) for name in SPEC.benchmarks]
    _market_of = {s: m for m, p in PANEL.panels.items() for s in p.tr.columns}
    REPORT = BacktestReport(
        config_name="backtest_guide",
        spec=SPEC,
        created_at=datetime(2026, 12, 16, 12, tzinfo=UTC),
        arms=SERIES,
        benchmarks=BENCH,
        rows=performance_rows(SERIES, BENCH, SPEC),
        symbols={
            s: SymbolInfo(
                listing_country=PANEL.listing_country[s], region=PANEL.region[s],
                sector=PANEL.sector[s], currency=PANEL.currency[s], market=_market_of[s],
            )
            for s in PANEL.base_tr.columns
        },
        coverage=[coverage_summary(c) for c in PANEL.coverage.values()],
        notes=["synthetic data: illustrative only"],
    )  # fmt: skip
    return BENCH, REPORT, SERIES


@app.cell
def _(mo, REPORT):
    _dates = sorted({m.formation_date for m in REPORT.arms[0].months})
    date_pick = mo.ui.dropdown(
        options={d.isoformat(): d for d in _dates}, value=_dates[len(_dates) // 2].isoformat(),
        label="formation date",
    )  # fmt: skip
    return (date_pick,)


@app.cell
def _(date_pick, mo):
    mo.md(
        rf"""
        ## 1. The pipeline at one formation date

        On each month's last trading day (the **formation date**) the loop runs the live steps, using only what was
        known that day:

        1. **Signals.** Price-only: `mom_12_1` (the last year's return skipping the latest month) and `season_1y`
           (the return of this calendar month a year ago). Each name gets a percentile among its market's peers.
        2. **Evidence.** Each signal's rank IC in each market from *past* months only (section 2). A signal with fewer
           than `min_months` of history is unmeasured and gets zero weight.
        3. **Composite score.** The signals blended by their evidence (`blend`): IC-proportional, shrunk to equal.
        4. **Candidates.** The top names per region by composite (`CandidateSpec`, `quota` mode); `screen` mode skips
           the quota and offers the optimiser every scored name.
        5. **`mu`.** Expected monthly return = a scale times the composite (one cross-sectional dispersion, or each
           name's own volatility, section 5).
        6. **Optimiser.** Mean-variance with caps (single name, sector, region, number of names), covariance from the
           trailing returns.
        7. **Trades and costs.** From the *drifted* weights (last month's holdings after a month of price moves) to the
           target; trades under the minimum are skipped; each trade costs bps by listing country plus a flat fee.
        8. **Next month's return.** The weights earn the return to the next formation date; they then drift.

        Pick a date to see the base arm's book there, from `report.weights_frame()`:

        {date_pick}
        """
    )
    return


@app.cell
def _(REPORT, date_pick, pd):
    _w = REPORT.weights_frame()
    _w = _w[(_w["arm"] == "base") & (_w["date"] == date_pick.value)]
    _m = next(m for m in REPORT.arms[0].months if m.formation_date == date_pick.value)
    BOOK = (
        _w[(_w["weight"] > 0) | (_w["previous_weight"] > 0)]
        .sort_values("weight", ascending=False)
        .reset_index(drop=True)
    )
    pd.options.display.float_format = "{:.4f}".format
    BOOK[["symbol", "region", "sector", "composite", "previous_weight", "weight", "trade"]]
    return (BOOK,)


@app.cell
def _(BOOK, REPORT, date_pick, mo):
    _m = next(m for m in REPORT.arms[0].months if m.formation_date == date_pick.value)
    mo.md(
        f"""
        On **{date_pick.value}**: {_m.n_candidates} candidates, {len(BOOK[BOOK["weight"] > 0])} held, cash
        {_m.cash:.1%}, buys {_m.buy_turnover:.1%} and sells {_m.sell_turnover:.1%} of NAV, cost
        {_m.cost * 1e4:.1f} bps of NAV, constraints binding at the optimum: {", ".join(_m.binding) or "none"}.
        `previous_weight` is the drifted holding before trading, `weight` the holding after, `trade` the difference;
        `composite` is empty for a name that was not a candidate (a held name that dropped out is sold, subject to the
        minimum trade).
        """
    )
    return


@app.cell
def _(mo):
    mo.md(
        r"""
        ## 2. Walk-forward evidence: why there is no look-ahead

        The IC of a signal is the cross-sectional rank correlation of its percentile at month *s* with the return over
        the month *after* *s*, so it is only **known at the end of that month**. At formation date *t* the loop uses IC
        rows `s <= t - 2` only: the month that ends at *t* itself is excluded, and `window_end` of every evidence entry
        is before *t* (the live guard `EvidenceAfterFormation` fails the run otherwise).

        The window is **expanding** (all past months) or **rolling** (the last `window_months`, never fewer than
        `min_months`). Expanding is steadier; rolling adapts when a signal's strength drifts, at the price of noise.
        """
    )
    return


@app.cell
def _(PANEL, compute_signal, ic_series, pd, peer_percentile, sample_levels):
    _gb = PANEL.panels["GB"]
    _sig = compute_signal("mom_12_1", _gb, 7).to_numpy(dtype=float)
    _lv = sample_levels(_gb, 7).to_numpy(dtype=float)
    IC_GB = {"mom_12_1": ic_series(peer_percentile(_sig), _lv)}
    GB_FORMATION = pd.DatetimeIndex(_gb.formation)
    return GB_FORMATION, IC_GB


@app.cell
def _(GB_FORMATION, mo):
    t_slider = mo.ui.slider(
        start=20,
        stop=len(GB_FORMATION) - 2,
        value=60,
        step=1,
        label="formation index t",
        show_value=True,
    )
    t_slider
    return (t_slider,)


@app.cell
def _(
    EvidenceSpec,
    GB_FORMATION,
    IC_GB,
    ROLLING_EVIDENCE,
    alt,
    mo,
    pd,
    t_slider,
    walk_forward_evidence,
):
    _t = t_slider.value
    _rows = []
    for _label, _spec in (
        ("expanding", EvidenceSpec(min_months=18)),
        ("rolling (24)", ROLLING_EVIDENCE),
    ):
        _e = walk_forward_evidence(IC_GB, GB_FORMATION, _t, "GB", _spec)[0]
        _rows.append({
            "window": _label, "status": _e.status, "months": _e.n_months, "mean IC": round(_e.ic_mean, 4),
            "se (EWC)": None if _e.ic_se is None else round(_e.ic_se, 4),
            "window_start": _e.window_start, "window_end": _e.window_end,
            "formation date t": GB_FORMATION[_t].date(),
        })  # fmt: skip
        assert _e.window_end < GB_FORMATION[_t].date()  # the no-look-ahead rule, shown live
    _table = pd.DataFrame(_rows)
    _path = []
    for _i in range(19, len(GB_FORMATION)):
        for _label, _spec in (
            ("expanding", EvidenceSpec(min_months=18)),
            ("rolling (24)", ROLLING_EVIDENCE),
        ):
            _e = walk_forward_evidence(IC_GB, GB_FORMATION, _i, "GB", _spec)[0]
            if _e.status == "measured":
                _path.append({"date": GB_FORMATION[_i], "window": _label, "mean IC": _e.ic_mean})
    _chart = (
        alt.Chart(pd.DataFrame(_path))
        .mark_line()
        .encode(x="date:T", y="mean IC:Q", color="window:N")
        + alt.Chart(pd.DataFrame({"date": [GB_FORMATION[_t]]}))
        .mark_rule(strokeDash=[4, 4])
        .encode(x="date:T")
    ).properties(
        title="mom_12_1 mean IC in GB as seen at each formation date (dashed: t)", height=220
    )
    mo.vstack([_table, _chart])
    return


@app.cell
def _(mo):
    mo.md(
        r"""
        ## 3. Costs and turnover

        Each month the book is traded from its drifted weights to the target. A trade costs `|delta| x bps` for its
        listing country (buy and sell differ) plus a flat fee in base currency, and trades below the minimum are not
        made. **Gross** return is what the holdings earned; **net** subtracts the trading cost, and the NAV compounds
        the net return. Turnover is one-way: the mean of the buy and sell shares of NAV.
        """
    )
    return


@app.cell
def _(REPORT, alt, mo, pd):
    _r = REPORT.returns_frame()
    _base = _r[_r["series"] == "base"].copy()
    _base["gross NAV"] = (1 + _base["gross"]).cumprod()
    _nav = _base.melt(
        id_vars="date", value_vars=["gross NAV", "nav"], var_name="series", value_name="NAV"
    )
    _nav["series"] = _nav["series"].replace({"nav": "net NAV"})
    _nav["date"] = pd.to_datetime(_nav["date"])
    _by_year = (
        _r[_r["series"] == "base"]
        .assign(year=lambda d: pd.to_datetime(d["date"]).dt.year, turnover=lambda d: (d["buy_turnover"] + d["sell_turnover"]) / 2)
        .groupby("year")[["turnover", "cost"]]
        .sum()
        .rename(columns={"turnover": "one-way turnover (x NAV)", "cost": "cost (share of NAV)"})
    )  # fmt: skip
    mo.hstack(
        [
            alt.Chart(_nav).mark_line().encode(x="date:T", y=alt.Y("NAV:Q", scale=alt.Scale(zero=False)), color="series:N").properties(title="base arm: gross against net NAV", height=240),
            _by_year.round(4).reset_index(),
        ],
        widths="equal",
    )  # fmt: skip
    return


@app.cell
def _(mo):
    mo.md(
        r"""
        The gap between the two lines is the cost. The table (per calendar year, from the same frame) is what
        `ann_turnover` and `ann_cost` in the performance table annualise. A high-turnover arm has to earn its costs.
        """
    )
    return


@app.cell
def _(mo):
    mo.md(
        r"""
        ## 4. Arms: what each one changes

        An **arm** (`ArmSpec`) is the base spec with a few settings replaced: the blend, the candidate rule or fields
        of the portfolio spec. Every arm runs on the same panel, formation dates and benchmarks, so differences between
        arms are differences in settings. The evidence window is one of these settings too (`ArmSpec.evidence`), so the
        `rolling_24` arm is a normal arm: it is in the report, its performance table and its Holm family. This panel
        has only 84 months, so its window is 24 months: a 60-month window would be the same as expanding here.
        """
    )
    return


@app.cell
def _(ARM_NOTES, pd):
    pd.DataFrame({"arm": list(ARM_NOTES), "what it changes from base": list(ARM_NOTES.values())})
    return


@app.cell
def _(ARMS, mo):
    arm_pick = mo.ui.multiselect(
        options=[a.name for a in ARMS],
        value=["base", "top_n_equal", "ridge_blend", "mu_own_vol"],
        label="arms to plot",
    )
    arm_pick
    return (arm_pick,)


@app.cell
def _(SERIES, alt, arm_pick, mo, pd):
    _frames = []
    for _s in SERIES:
        if _s.arm in arm_pick.value:
            _nav = 1.0
            for _m in _s.months:
                _nav *= 1 + _m.net_return
                _frames.append(
                    {"date": pd.Timestamp(_m.formation_date), "arm": _s.arm, "NAV": _nav}
                )
    _df = pd.DataFrame(_frames)
    if _df.empty:
        _out = mo.md("_Pick at least one arm._")
    else:
        _df["drawdown"] = _df["NAV"] / _df.groupby("arm")["NAV"].cummax() - 1
        _out = mo.hstack(
            [
                alt.Chart(_df).mark_line().encode(x="date:T", y=alt.Y("NAV:Q", scale=alt.Scale(zero=False)), color="arm:N").properties(title="net NAV", height=240),
                alt.Chart(_df).mark_line().encode(x="date:T", y="drawdown:Q", color="arm:N").properties(title="drawdown", height=240),
            ],
            widths="equal",
        )  # fmt: skip
    _out
    return


@app.cell
def _(mo):
    mo.md(
        r"""
        ## 5. The risk model: three covariance estimators and the own-volatility mu

        The optimiser trades expected return against risk, and risk is a covariance matrix of the candidates' returns
        over the trailing `cov_window` weeks. With about as many names as weeks the **sample** covariance is noisy: its
        small eigenvalues are too small and its large ones too large, and an optimiser loves exactly those errors.
        All three estimators below shrink or structure the matrix; `cov_estimator` picks one (arms `cov_single_index`
        and `cov_pca` run them through the whole backtest):

        - **Ledoit-Wolf constant-variance** (`ledoit_wolf`, the default): shrink the sample towards `mean variance x I`.
        - **Single-index target** (`ledoit_wolf_single_index`): shrink towards the one-factor model where names share
          only a market exposure; the market is the equal-weighted mean return of the names in the window.
        - **PCA factors** (`pca_covariance`): keep the top *k* principal components and a diagonal specific variance.

        These are **backtest arms, not live defaults**, until TASK-266's ruling.
        """
    )
    return


@app.cell
def _(mo):
    pca_k = mo.ui.slider(start=1, stop=10, value=3, step=1, label="pca_factors k", show_value=True)
    pca_k
    return (pca_k,)


@app.cell
def _(
    PANEL,
    REPORT,
    date_pick,
    ledoit_wolf,
    ledoit_wolf_single_index,
    monthly_covariance,
    np,
    pca_k,
    pd,
    SPEC,
):
    # The returns window of the live rule (weekly, W-FRI) over the base arm's candidates at the picked date.
    _day = pd.Timestamp(date_pick.value)
    _cands = list(
        next(m for m in REPORT.arms[0].months if m.formation_date == date_pick.value).candidates
    )
    _weekly = PANEL.base_tr.loc[:_day, _cands].resample("W-FRI").last().pct_change(fill_method=None)
    WINDOW = _weekly.tail(SPEC.portfolio.cov_window).dropna(axis=1)
    _r = WINDOW.to_numpy(dtype=float)
    _, LW_SHRINK = ledoit_wolf(_r)
    _, SI_SHRINK = ledoit_wolf_single_index(_r, _r.mean(axis=1))
    _spec = {
        "ledoit_wolf": SPEC.portfolio,
        "single_index": SPEC.portfolio.model_copy(update={"cov_estimator": "single_index"}),
        "pca": SPEC.portfolio.model_copy(
            update={"cov_estimator": "pca", "pca_factors": pca_k.value}
        ),
    }
    # `monthly_covariance` is the call the backtest loop makes: estimator choice plus the monthly scaling.
    COVS = {k: monthly_covariance(_r, s)[0] for k, s in _spec.items()}
    COVS["sample"] = np.cov(_r.T, ddof=0) * (
        monthly_covariance(_r, SPEC.portfolio)[0][0, 0] / ledoit_wolf(_r)[0][0, 0]
    )
    return COVS, LW_SHRINK, SI_SHRINK, WINDOW


@app.cell
def _(COVS, LW_SHRINK, SI_SHRINK, WINDOW, alt, mo, np, pca_k, pd):
    def _corr(c):
        d = np.sqrt(np.diag(c))
        return c / np.outer(d, d)

    _n = len(WINDOW.columns)
    _heat = []
    for _name, _c in COVS.items():
        _k = _corr(_c)
        for _i in range(_n):
            for _j in range(_n):
                _heat.append({"estimator": _name, "i": _i, "j": _j, "corr": _k[_i, _j]})
    _heatmaps = (
        alt.Chart(pd.DataFrame(_heat))
        .mark_rect()
        .encode(x=alt.X("i:O", axis=None), y=alt.Y("j:O", axis=None),
                color=alt.Color("corr:Q", scale=alt.Scale(scheme="redblue", domain=[-1, 1])))
        .properties(width=150, height=150)
        .facet(column=alt.Column("estimator:N", sort=["sample", "ledoit_wolf", "single_index", "pca"]))
    )  # fmt: skip
    _eig = pd.DataFrame(
        [
            {"estimator": k, "rank": r + 1, "eigenvalue": float(v)}
            for k, c in COVS.items()
            for r, v in enumerate(np.sort(np.linalg.eigvalsh(_corr(c)))[::-1][:20])
        ]
    )
    _spectra = (
        alt.Chart(_eig).mark_line(point=True)
        .encode(x="rank:O", y=alt.Y("eigenvalue:Q", scale=alt.Scale(type="log")), color="estimator:N")
        .properties(title="eigenvalues of the correlation matrix (top 20, log scale)", height=240)
    )  # fmt: skip
    _vals = np.sort(np.linalg.eigvalsh(np.corrcoef(WINDOW.to_numpy(dtype=float).T)))[::-1]
    _explained = pd.DataFrame(
        {
            "factor": range(1, 11),
            "explained": (_vals / _vals.sum())[:10],
            "kept": [i < pca_k.value for i in range(10)],
        }
    )
    _bars = (
        alt.Chart(_explained).mark_bar()
        .encode(x="factor:O", y=alt.Y("explained:Q", axis=alt.Axis(format="%")), color="kept:N")
        .properties(title=f"share of variance per principal component (k = {pca_k.value} kept)", height=200)
    )  # fmt: skip
    mo.vstack(
        [
            mo.md(
                f"{_n} candidates, {len(WINDOW)} weekly returns at the picked date. Shrinkage intensity (0 = sample, "
                f"1 = all target): Ledoit-Wolf **{LW_SHRINK:.2f}**, single-index **{SI_SHRINK:.2f}**."
            ),
            _heatmaps,
            mo.hstack([_spectra, _bars], widths="equal"),
            mo.md(
                "Ledoit-Wolf pulls every correlation towards zero (the constant-variance target has none) and lifts the "
                "tiny eigenvalues. The single-index target keeps the shared market factor, so the top eigenvalue stays "
                "large. PCA keeps *k* factors exactly and leaves only diagonal noise beyond them: the spectrum drops to "
                "a flat floor after rank *k*."
            ),
        ]
    )
    return


@app.cell
def _(REPORT, date_pick, mo, pd):
    _w = REPORT.weights_frame()
    _w = _w[
        (_w["date"] == date_pick.value)
        & _w["arm"].isin(["base", "cov_single_index", "cov_pca", "mu_own_vol"])
    ]
    _t = _w.pivot_table(index="symbol", columns="arm", values="weight", aggfunc="sum").fillna(0.0)
    _t = _t[(_t > 0).any(axis=1)].sort_values("base", ascending=False)
    mo.vstack(
        [
            mo.md(
                "**What the estimator does to the weights**, on the same date: the arms' optimised books "
                "(`weights_frame`, `weight` after trading; `cov_pca` runs with k = 3, `mu_own_vol` with Ledoit-Wolf)."
            ),
            _t.round(4).reset_index(),
        ]
    )
    return


@app.cell
def _(
    PANEL, REPORT, SPEC, WINDOW, alt, date_pick, mo, monthly_covariance, np, pd, return_dispersion
):
    _day = pd.Timestamp(date_pick.value)
    _p = SPEC.portfolio
    _levels = PANEL.base_tr.loc[:_day].tail(
        _p.dispersion_windows * _p.dispersion_window_sessions + 1
    )
    _d = return_dispersion(
        _levels.to_numpy(dtype=float), _p.dispersion_window_sessions, _p.dispersion_windows
    )
    _vol = monthly_covariance(WINDOW.to_numpy(dtype=float), _p)[1]
    _comp = next(m for m in REPORT.arms[0].months if m.formation_date == date_pick.value).candidates
    _mu = pd.DataFrame({"symbol": list(WINDOW.columns), "own vol": _vol})
    _mu["composite"] = _mu["symbol"].map(_comp)
    _mu["mu (dispersion)"] = _d * _mu["composite"]
    _mu["mu (own vol)"] = _mu["own vol"] * _mu["composite"]
    _long = _mu.melt(
        id_vars=["symbol", "own vol", "composite"],
        value_vars=["mu (dispersion)", "mu (own vol)"],
        var_name="scale",
        value_name="mu",
    )
    mo.vstack(
        [
            mo.md(
                f"""
                **The `mu_scale` switch.** Expected return is `mu = scale x composite`. With `mu_scale: dispersion`
                (default) the scale is one number for every name, the cross-sectional dispersion of one-month returns
                ({_d:.3f} at this date, from `kernels.portfolio.return_dispersion`). With `own_vol` it is each name's
                own monthly volatility (Grinold's form: expected return proportional to risk times score). A volatile
                name with the same score now gets a larger `mu`, which the covariance then charges it for.
                """
            ),
            alt.Chart(_long).mark_circle(size=60).encode(x="own vol:Q", y="mu:Q", color="scale:N", tooltip=["symbol", "composite"]).properties(height=240),
            mo.md("Compare the `base` and `mu_own_vol` columns of the weights table above: the same composite, different books."),
        ]
    )  # fmt: skip
    return


@app.cell
def _(mo):
    mo.md(
        r"""
        ## 6. Benchmarks

        A benchmark is a plain comparison series on the same formation dates:

        - `screen_equal`: equal weight over **every** name in the screen that has a bar at the date.
        - `candidates_equal`: equal weight over the month's **candidates** (the base blend and quota).

        Comparing an arm with `screen_equal` asks "does the whole recipe beat holding everything?"; with
        `candidates_equal` it asks "does the optimiser beat equal weighting of the same shortlist?". Both are
        **gross of costs** and rebalance monthly for free, which flatters them: an arm that beats them has done so
        after paying its own costs.
        """
    )
    return


@app.cell
def _(REPORT, alt, mo, pd):
    _r = REPORT.returns_frame()
    _r = _r[_r["series"].isin(["base", "screen_equal", "candidates_equal"])].copy()
    _r["date"] = pd.to_datetime(_r["date"])
    mo.vstack(
        [
            alt.Chart(_r).mark_line().encode(x="date:T", y=alt.Y("nav:Q", scale=alt.Scale(zero=False)), color="series:N", strokeDash="kind:N").properties(title="base (net) against the two benchmarks (gross)", height=240),
            mo.md("In the frame the benchmarks have `gross == net`, `cost == 0` and NaN turnover."),
        ]
    )  # fmt: skip
    return


@app.cell
def _(P_T3, mo):
    mo.md(
        rf"""
                ## 7. Reading the report: metrics, EWC t, Holm tiers

                `report.performance_frame()` has one row per arm alone, per arm against each benchmark, and per
                benchmark alone. Per series: annualised **return** (geometric, CAGR), **volatility** (monthly sample sd
                x sqrt 12), **Sharpe** (mean excess over cash over volatility, annualised), **max drawdown** of the NAV,
                and annual one-way **turnover** and **cost**.

                A row *against* a benchmark adds the **active return**: the mean monthly difference, with the
                **EWC t** (equal-weighted cosine, a heteroskedasticity- and autocorrelation-robust t with a Student
                reference; see the signal lab guide), its p and degrees of freedom. Many arms means many tests, so the p's
                of all arm x benchmark rows form one **Holm family**: `holm_p` is the adjusted p and `tier` the verdict:
                `**` strong (Holm p < 0.05 **and** p < {P_T3:.4f}), `*` (p < {P_T3:.4f}, the t > 3 bar for a new factor)
                or nothing (exploratory).

                Each arm other than `base` is also tested **against `base`** (`family == "arm"`, `versus == "base"`): the
                mean monthly difference of net returns on the shared months, its EWC t and p. Those rows are a Holm family of
                their own, since "is this change better than `base`" is a different question from "does it beat the
                benchmark". Arms can also set a **turnover control** (`TurnoverControl`: a rebalance `band` that skips
                small trades and a `fraction` that moves only part of the way to the target); both are off by default and
                backtest-only.
                """
    )
    return


@app.cell
def _(mo):
    n_arms = mo.ui.slider(
        start=1,
        stop=40,
        value=11,
        step=1,
        label="arms tested against one benchmark",
        show_value=True,
    )
    n_arms
    return (n_arms,)


@app.cell
def _(REPORT, mo, render_text):
    _text = render_text(REPORT).split("\n\n")[0:3]
    mo.vstack(
        [
            mo.md("**The text report** (`render_text`), header and table, on the synthetic panel:"),
            mo.md("```\n" + "\n\n".join(_text) + "\n```"),
            REPORT.performance_frame().round(4),
        ]
    )
    return


@app.cell
def _(Family, mo, n_arms, np, pd, tier, tstats):
    # Toy: n arms whose active return is pure noise (no skill at all) over 48 months, each tested at 5 %.
    _rng = np.random.default_rng(7)
    _p = [tstats(pd.Series(_rng.normal(0.0, 0.02, 48)), 1).p_ewc for _ in range(n_arms.value)]
    _p = [x for x in _p if x is not None]
    _fam = Family(pvalues=tuple(_p))
    _raw = sum(x < 0.05 for x in _p)
    _tiers = [tier(x, _fam) for x in _p]
    mo.md(
        f"""
        **Why the correction.** {len(_p)} arms with *no* skill (monthly active returns are pure noise): at 5 % each, about
        {len(_p) * 0.05:.1f} are expected to look significant by chance. Here **{_raw}** have raw p < 0.05;
        after Holm only **{sum(t == "strong" for t in _tiers)}** reach `strong` and **{sum(t == "t3" for t in _tiers)}**
        reach `*`; smallest raw p {min(_p):.3f}, its Holm-adjusted p {_fam.holm_p(min(_p)):.3f}. Drag the slider: the
        more arms, the more spurious winners, and the harder the Holm bar. Add arms only for reasons you can state first.
        """
    )
    return


@app.cell
def _(BIASES_TITLE, REPORT, mo, render_text):
    _block = render_text(REPORT).split(BIASES_TITLE, 1)[1].strip().splitlines()
    DIRECTION = {
        "Survivorship": "inflates returns: only names that survived to today are in the screen (the net bias of the whole pipeline is unknown).",
        "The screen uses today's market cap": "inflates returns: today's large caps are partly large because they rose.",
        "Price-only signals": "understates what the live strategy could add (fundamentals are not backtested); not a bias in the numbers shown.",
        "There is no AI gate": "unclear: the live AI gate can remove bad candidates (helps) or good ones (hurts); neither is measured.",
        "Whole shares are ignored": "mildly flatters small accounts: real weights are rounded to whole shares and tracking error appears.",
        "Costs": "the cost lines are assumptions: if real costs are higher the net numbers fall; they are the same for every arm.",
        "Benchmarks are gross": "flatters the benchmarks, so beating them is conservative.",
    }
    _rows = []
    for _line in _block:
        _hint = next((v for k, v in DIRECTION.items() if k in _line), "")
        _rows.append(f"- {_line.lstrip('- ')}\n  - *likely effect:* {_hint}")
    _bullets = "\n".join(_rows)
    mo.md(
        f"""
        ## 8. The biases block

        Every report ends with the same block (`render_text`), whatever the run; a result is only as good as these
        assumptions. The line is the report's own, the *likely effect* is this guide's reading of which way it pushes.

{_bullets}
        """
    )
    return


@app.cell
def _(REPORT, Path, list_backtests, load_backtest, mo, save_backtest, tempfile):
    with tempfile.TemporaryDirectory() as _root:
        _path = save_backtest(REPORT, Path(_root))
        _listing = list_backtests(Path(_root))
        LOADED = load_backtest(Path(_root), REPORT.id)
    mo.md(
        f"""
        ## 9. Running a real backtest

        The real run uses the same loop on real prices. From the repo root:

        ```
        uv run alpha-nodes backtest runs/bt_mvp.yaml --store <main checkout>/.lensgraph          # downloads prices on first run
        uv run alpha-nodes backtest runs/bt_mvp.yaml --store <main checkout>/.lensgraph --offline  # only what the store holds
        ```

        The config (`runs/bt_mvp.yaml`) is a `sources:` block plus a `backtest:` block that is exactly the `BacktestSpec`
        this guide builds in Python: markets (one per country, with their screen), `signals`, `evidence`, `blend`,
        `candidates`, `portfolio` (account, caps, costs) and `arms`. The command prints the text report, then
        writes one immutable JSON file, `<store>/backtest/<config stem>-<UTC time>.json` (or the `--out` path), and prints
        its id (`bt-` and 12 hex characters) and path.

        Explore it in a notebook with the same frames used above:

        ```python
        from pathlib import Path
        from alpha_nodes.backtest.storage import list_backtests, load_backtest

        root = Path("<store root>")
        newest = list_backtests(root)[0]        # newest first
        report = load_backtest(root, newest.id)
        report.returns_frame(); report.weights_frame(); report.performance_frame()
        ```

        Round trip, run just now on this guide's report in a temporary folder: saved as `{_path.name}`; listing found
        {len(_listing)} report (`{_listing[0].id}`, arms {len(_listing[0].arms)}); loaded back equal to the original:
        **{LOADED == REPORT}**.
        """
    )
    return (LOADED,)


if __name__ == "__main__":
    app.run()
