"""A guide to the terms the `quality_value` lens reads, for a reader who knows quant, not accounting.

A marimo notebook for a human reader. Every figure is computed with the lens's own code
(`alpha_nodes.kernels.fundamentals`, `alpha_nodes.kernels.cross_section`, the valuation and peer
conventions) on two hand-built, seeded synthetic companies; no network, no store. A formula shown
here is the one the calc nodes run, so when a convention changes and this guide does not, the guide
shows it (and `test_quality_value_guide_notebook.py` fails on the thresholds it can check).

Open it:   uv run --group notebooks marimo edit notebooks/quality_value_guide.py
Read only: uv run --group notebooks marimo run notebooks/quality_value_guide.py

Design: documentation/design/finance/lenses.md (`quality_value`, Fundamental peer ranking) and
fundamentals.md. Definitions: the glossary entries under `alpha_nodes/glossary/`.
"""
# pyright: reportInvalidTypeForm=false, reportUnusedExpression=false
# (marimo passes imports between cells as parameters, and a cell shows its last expression.)

import marimo

__generated_with = "0.26.0"
app = marimo.App(width="medium", app_title="quality_value guide")


@app.cell
def _():
    import marimo as mo

    return (mo,)


@app.cell
def _():
    import math
    import re
    from pathlib import Path

    import altair as alt
    import numpy as np
    import pandas as pd
    from alpha_nodes.conventions import MIN_INCREMENTAL_CAPITAL_SHARE
    from alpha_nodes.kernels.cross_section import percentile_among, quartile_of
    from alpha_nodes.kernels.fundamentals import (
        MIN_DENOMINATOR_SHARE,
        cagr,
        capitalised_value,
        coefficient_of_variation,
        guarded_ratio,
        guarded_sum_ratio,
        incremental_return,
        invested_capital,
        mean_std,
        median_tail,
        owner_earnings,
        safe_ratio,
    )
    from alpha_nodes.lenses.quality_value import (
        DILUTION_THRESHOLD,
        QUALITY_VALUE_EXCLUDED_INDUSTRIES,
        QUALITY_VALUE_FLAGS,
    )
    from alpha_nodes.peers import (
        FUNDAMENTAL_FIELD_SOURCES,
        FUNDAMENTAL_PEER_FIELDS,
        MAX_PEER_PERIOD_AGE_MONTHS,
        MIN_PEERS_DEFAULT,
    )
    from alpha_nodes.valuation import (
        DEFAULT_HURDLE_HIGH,
        DEFAULT_HURDLE_LOW,
        MAX_PERIOD_AGE_MONTHS,
    )
    from pydantic import BaseModel

    _ = alt.data_transformers.disable_max_rows()
    return (
        BaseModel,
        DEFAULT_HURDLE_HIGH,
        DEFAULT_HURDLE_LOW,
        DILUTION_THRESHOLD,
        FUNDAMENTAL_FIELD_SOURCES,
        FUNDAMENTAL_PEER_FIELDS,
        MAX_PEER_PERIOD_AGE_MONTHS,
        MAX_PERIOD_AGE_MONTHS,
        MIN_DENOMINATOR_SHARE,
        MIN_INCREMENTAL_CAPITAL_SHARE,
        MIN_PEERS_DEFAULT,
        Path,
        QUALITY_VALUE_EXCLUDED_INDUSTRIES,
        QUALITY_VALUE_FLAGS,
        alt,
        cagr,
        capitalised_value,
        coefficient_of_variation,
        guarded_ratio,
        guarded_sum_ratio,
        incremental_return,
        invested_capital,
        math,
        mean_std,
        median_tail,
        np,
        owner_earnings,
        pd,
        percentile_among,
        quartile_of,
        re,
        safe_ratio,
    )


@app.cell
def _(BaseModel, np):
    """Two synthetic companies and the helper that turns one into the lens's input fields."""

    class Company(BaseModel):
        """Eight annual periods of the line items the lens reads, in millions of one currency."""

        name: str
        years: list[int]
        revenue: list[float]
        operating_income: list[float]
        interest_expense: list[float]
        net_income: list[float]
        dep_amort: list[float]
        capex: list[float]
        operating_cash_flow: list[float]
        total_debt: list[float]
        cash: list[float]
        total_equity: list[float]
        shares: list[float]  # weighted-average diluted, millions
        market_cap: float

        def arr(self, field: str) -> np.ndarray:
            """One line item as a float array, oldest year first."""
            return np.asarray(getattr(self, field), dtype=float)

    def build_company(
        name: str,
        *,
        revenue: list[float],
        margin: list[float],
        interest: list[float],
        da_share: float,
        capex_share: float,
        wc_share: float,
        debt: list[float],
        cash: list[float],
        equity_start: float,
        retain: float,
        shares_growth: float,
        market_cap: float,
    ) -> Company:
        """Derive a coherent set of statements from a few drivers.

        Tax is 25 % of positive pre-tax profit (a loss gets no refund); equity grows by the retained
        share of net income; operating cash flow is net income plus D&A minus a working-capital drag.
        """
        rev = np.asarray(revenue, dtype=float)
        oi = rev * np.asarray(margin)
        pre_tax = oi - np.asarray(interest)
        ni = np.where(pre_tax > 0, pre_tax * 0.75, pre_tax)
        equity = [equity_start]
        for _n in ni[1:]:
            equity.append(equity[-1] + float(_n) * retain)
        da = rev * da_share
        return Company(
            name=name,
            years=list(range(2017, 2017 + len(rev))),
            revenue=rev.tolist(),
            operating_income=oi.tolist(),
            interest_expense=list(interest),
            net_income=ni.tolist(),
            dep_amort=da.tolist(),
            capex=(rev * capex_share).tolist(),
            operating_cash_flow=(ni + da - rev * wc_share).tolist(),
            total_debt=list(debt),
            cash=list(cash),
            total_equity=equity,
            shares=[100.0 * (1 + shares_growth) ** i for i in range(len(rev))],
            market_cap=market_cap,
        )

    STEADY = build_company(
        "Steady Co",
        revenue=[800, 850, 905, 960, 1020, 1085, 1150, 1220],
        margin=[0.215, 0.22, 0.225, 0.22, 0.23, 0.225, 0.22, 0.225],
        interest=[10, 10, 9, 9, 8, 8, 8, 8],
        da_share=0.035,
        capex_share=0.042,
        wc_share=0.01,
        debt=[200, 200, 190, 180, 170, 160, 150, 150],
        cash=[100, 110, 120, 130, 140, 150, 160, 170],
        equity_start=1000,
        retain=0.6,
        shares_growth=-0.005,
        market_cap=2500,
    )
    CYCLICAL = build_company(
        "Cyclical Co",
        revenue=[900, 1000, 850, 700, 950, 1150, 1000, 900],
        margin=[0.14, 0.16, 0.08, -0.02, 0.10, 0.17, 0.12, 0.06],
        interest=[55, 58, 60, 62, 60, 58, 58, 60],
        da_share=0.06,
        capex_share=0.075,
        wc_share=0.02,
        debt=[650, 700, 720, 740, 700, 680, 700, 720],
        cash=[60, 50, 40, 30, 50, 70, 60, 40],
        equity_start=600,
        retain=0.5,
        shares_growth=0.036,
        market_cap=650,
    )
    COMPANIES = [STEADY, CYCLICAL]
    COLOURS = {"Steady Co": "#2a7ab0", "Cyclical Co": "#d9822b"}
    return COLOURS, COMPANIES, CYCLICAL, Company, STEADY, build_company


@app.cell
def _(
    DEFAULT_HURDLE_HIGH,
    DEFAULT_HURDLE_LOW,
    cagr,
    capitalised_value,
    coefficient_of_variation,
    guarded_ratio,
    guarded_sum_ratio,
    incremental_return,
    invested_capital,
    mean_std,
    median_tail,
    np,
    owner_earnings,
    safe_ratio,
):
    """`lens_fields`: the lens's input fields for a company, from the lab's kernels."""

    def _valid_mean(x: np.ndarray) -> float:
        """Mean over the periods where the ratio is defined (the calc nodes skip the rest)."""
        ok = x[~np.isnan(x)]
        return float(ok.mean()) if ok.size else float("nan")

    def lens_fields(
        co, market_cap=None, hurdle_low=DEFAULT_HURDLE_LOW, hurdle_high=DEFAULT_HURDLE_HIGH
    ):
        """The numbers the lens reads, named as the result models name them.

        Each is the kernel the calc node runs, applied to this company's eight periods. Ratios over
        the window use only the periods where they are defined; the "latest" fields use the last period.
        """
        a = co.arr
        rev, oi, ni = a("revenue"), a("operating_income"), a("net_income")
        da, capex, ocf = a("dep_amort"), a("capex"), a("operating_cash_flow")
        debt, cash, eq, interest = (
            a("total_debt"),
            a("cash"),
            a("total_equity"),
            a("interest_expense"),
        )
        years = np.asarray(co.years)
        mcap = co.market_cap if market_cap is None else market_cap

        margin = safe_ratio(oi, rev)
        roe = guarded_ratio(ni, eq, rev)
        capital = invested_capital(debt, eq, cash)
        roic = safe_ratio(oi, capital)
        _, margin_std = mean_std(margin[~np.isnan(margin)])
        _, roe_std = mean_std(roe[~np.isnan(roe)])
        _, roic_std = mean_std(roic[~np.isnan(roic)])
        base = -6 if len(years) >= 6 else -4  # the period ~5 years back, else ~3 years back
        oe_by_year = owner_earnings(ni, da, capex)
        oe = median_tail(oe_by_year, 3)
        fcf = ocf - capex
        low = capitalised_value(oe, hurdle_high)
        high = capitalised_value(oe, hurdle_low)
        return {
            "op_margin_mean": _valid_mean(margin),
            "op_margin_std": margin_std,
            "op_margin_min": float(np.nanmin(margin)),
            "roe_mean": _valid_mean(roe),
            "roe_min": float(np.nanmin(roe)),
            "roe_std": roe_std,
            "net_income_cv": coefficient_of_variation(ni),
            "loss_years": int((ni < 0).sum()),
            "roic_pretax_mean": _valid_mean(roic),
            "roic_pretax_min": float(np.nanmin(roic)),
            "roic_pretax_std": roic_std,
            "incremental_roic_pretax": incremental_return(
                oi[base], oi[-1], capital[base], capital[-1]
            ),
            "capex_to_revenue_mean": _valid_mean(safe_ratio(capex, rev)),
            "capex_to_da_mean": _valid_mean(safe_ratio(capex, da)),
            "debt_to_equity": float(safe_ratio(debt[-1:], eq[-1:])[0]),
            "interest_cover": float(oi[-1] / interest[-1]) if interest[-1] > 0 else float("nan"),
            "net_debt": float(debt[-1] - cash[-1]),
            "owner_earnings": oe,
            "fcf": float(fcf[-1]),
            "fcf_conversion": guarded_sum_ratio(fcf, ni, rev),
            "share_count_cagr": cagr(
                float(a("shares")[0]), float(a("shares")[-1]), float(years[-1] - years[0])
            ),
            "revenue_cagr_3y": cagr(float(rev[-4]), float(rev[-1]), 3.0),
            "market_cap": float(mcap),
            "earnings_yield": float(ni[-1] / mcap),
            "pe": float(mcap / ni[-1]) if ni[-1] > 0 and ni[-1] >= 0.01 * rev[-1] else float("nan"),
            "owner_earnings_yield": float(oe / mcap),
            "value_low": low,
            "value_high": high,
            "price_to_value": float(mcap / ((low + high) / 2))
            if np.isfinite(low)
            else float("nan"),
        }

    return (lens_fields,)


@app.cell
def _(COMPANIES, lens_fields):
    FIELDS = {co.name: lens_fields(co) for co in COMPANIES}
    return (FIELDS,)


@app.cell
def _(mo):
    mo.md(
        r"""
        # The `quality_value` lens, explained

        The `quality_value` lens is one voice in the panel that assesses a listed company. It asks:
        **is this a good business, and is it available at a sensible price?** An LLM does the
        judging, but it is shown only numbers computed by deterministic code, and it may only quote
        them. This guide explains every one of those numbers.

        It assumes you know what a return, a Sharpe ratio and a cross-section are, and **not** what
        an income statement is. Each term comes in the same order: plain words, the formula, a worked
        example, a figure. Two invented companies run through the whole guide so you can compare:

        - **Steady Co**: a boring compounder. High, stable margins, little debt, shares slowly bought back.
        - **Cyclical Co**: a leveraged cyclical. Margins swing, two loss years, heavy debt and capex, shares issued.

        Every number below comes from the lens's own kernels
        (`alpha_nodes.kernels.fundamentals`, `alpha_nodes.kernels.cross_section`) on their synthetic
        statements. The sliders change the inputs; the figures recompute.

        **Contents.** 1 The big picture, 2 The three statements, 3 Profitability, 4 Returns on capital,
        5 The balance sheet, 6 Cash generation, 7 Growth, 8 Valuation, 9 Sector ranks,
        10 When a number is missing or not meaningful, 11 Flags, stance and conviction,
        12 A worked comparison, 13 Glossary.
        """
    )
    return


@app.cell
def _(
    FUNDAMENTAL_PEER_FIELDS,
    MIN_PEERS_DEFAULT,
    QUALITY_VALUE_EXCLUDED_INDUSTRIES,
    mo,
):
    _diagram = mo.mermaid(
        """
        flowchart LR
          S["Annual statements<br/>(EDGAR / yfinance)<br/>up to 10 years"] --> A[annual_fundamentals]
          A --> P[profitability]
          A --> R[capital_returns]
          A --> B[balance_sheet]
          A --> C[cash_generation]
          A --> V[valuation]
          A --> T[fundamental_trend]
          P & R & B & C & V & T --> K["Sector ranks<br/>(10 fields)"]
          Peers[("Peers: same sector,<br/>same region")] --> K
          P & R & B & C & V --> L{{"quality_value<br/>LLM lens"}}
          K -. optional .-> L
          Prof["profile: name, sector,<br/>industry, country, summary"] -. optional .-> L
          L --> O["stance -2..+2, conviction,<br/>flags, claims citing field ids"]
        """
    )
    mo.vstack(
        [
            mo.md(
                rf"""
        <a id="sec-1"></a>
        ## 1. The big picture

        Companies publish **annual statements**: accounts audited once a year. The pipeline turns up to
        ten years of them into a few dozen **derived numbers** (margins, returns on capital, leverage,
        cash conversion, a rough value). Those numbers are the *evidence*. The lens reads them in groups,
        one group per calculation node:

        | node | what it answers |
        |---|---|
        | `profitability` | how much profit per unit of sales and per unit of shareholder money, and how steady |
        | `capital_returns` | what return the whole business earns on the money put into it, and on new money |
        | `balance_sheet` | how much debt, and whether profits comfortably cover its interest |
        | `cash_generation` | whether profits turn into cash, what is left for owners, whether the share count grows |
        | `valuation` | what the market asks for the company against what it earns |
        | `fundamental_trend` | revenue growth (only its 3-year growth feeds a sector rank) |

        **The principle behind the numbers.** Business quality is judged as in value investing: earnings
        that are *consistent*, a high *return on the capital employed* without leaning on debt, a durable
        *competitive advantage* (the "moat", visible as returns that stay high), earnings that are real
        *cash for owners*, and a price that leaves a *margin of safety*. Each number in this guide is a
        measurement of one of these.

        **What the AI may and may not do.** It reads the numbers and writes a stance, a conviction and
        claims. It never computes a number: every claim cites an evidence id such as `profitability.roe_mean`
        and the citation is validated, or the call fails. Valuation is context only and does **not** move the stance.

        **Two gates before any model call.** The lens abstains (no LLM call at all) when fewer than 3
        annual periods are available, and for companies whose industry is in
        {", ".join(f"*{i}*" for i in QUALITY_VALUE_EXCLUDED_INDUSTRIES)}: their accounts have no meaningful
        operating income or capital. The ten **sector ranks** (section 9) are optional extras: the lens
        runs without them.

        The ten ranked fields are: {", ".join(f"`{f}`" for f in FUNDAMENTAL_PEER_FIELDS)}. A
        rank needs at least {MIN_PEERS_DEFAULT} peers with a value in the home group, else it falls back to a wider one.
        """
            ),
            _diagram,
        ]
    )
    return


@app.cell
def _(CYCLICAL, STEADY, alt, mo, np, pd):
    _terms = pd.DataFrame(
        [
            ("Revenue", "Sales. The top line.", "income statement", "revenue"),
            (
                "Operating income (EBIT)",
                "Revenue minus the costs of running the business. Before interest and tax.",
                "income statement",
                "operating_income",
            ),
            (
                "Interest expense",
                "What the company pays lenders in the year.",
                "income statement",
                "interest_expense",
            ),
            (
                "Net income",
                "What is left for shareholders after interest and tax. The bottom line; also called earnings or profit.",
                "income statement",
                "net_income",
            ),
            (
                "D&A",
                "Depreciation and amortisation: the accounting charge that spreads the cost of past investment over its life. It is subtracted in the P&L but no cash leaves.",
                "cash flow statement",
                "dep_amort",
            ),
            (
                "Operating cash flow",
                "Cash the business generated, as against accounting profit.",
                "cash flow statement",
                "operating_cash_flow",
            ),
            (
                "Capex",
                "Capital expenditure: cash spent on factories, machines, software; a positive number.",
                "cash flow statement",
                "capex",
            ),
            ("Total debt", "Borrowings, including finance leases.", "balance sheet", "total_debt"),
            ("Cash", "Cash and short-term investments.", "balance sheet", "cash"),
            (
                "Common equity",
                "The book value that belongs to shareholders: assets minus all liabilities. Accumulated retained profit plus paid-in capital.",
                "balance sheet",
                "total_equity",
            ),
            (
                "Diluted shares",
                "Weighted-average share count including options that could convert. The denominator of per-share figures.",
                "income statement",
                "shares",
            ),
        ],
        columns=["term", "in plain words", "which statement", "field"],
    )
    _s = STEADY
    _rev, _oi = _s.revenue[-1], _s.operating_income[-1]
    _int = _s.interest_expense[-1]
    _ni = _s.net_income[-1]
    _tax = _oi - _int - _ni
    _steps = [
        ("Revenue", 0.0, _rev, "total"),
        ("Operating costs", _oi, _rev, "cost"),
        ("Operating income", 0.0, _oi, "total"),
        ("Interest", _oi - _int, _oi, "cost"),
        ("Tax", _ni, _oi - _int, "cost"),
        ("Net income", 0.0, _ni, "total"),
    ]
    _wf = pd.DataFrame(_steps, columns=["step", "lo", "hi", "kind"])
    _wf["order"] = np.arange(len(_wf))
    _bars = (
        alt.Chart(_wf)
        .mark_bar()
        .encode(
            x=alt.X("step:N", sort=list(_wf["step"]), title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("lo:Q", title=f"{_s.name}, latest year (millions)"),
            y2="hi:Q",
            color=alt.Color(
                "kind:N",
                scale=alt.Scale(domain=["total", "cost"], range=["#2a7ab0", "#c9c9c9"]),
                legend=None,
            ),
            tooltip=["step", "lo", "hi"],
        )
        .properties(
            height=260, width=520, title="From sales to profit: the income statement as a waterfall"
        )
    )
    _labels = (
        alt.Chart(_wf)
        .mark_text(dy=-6)
        .encode(
            x=alt.X("step:N", sort=list(_wf["step"])),
            y="hi:Q",
            text=alt.Text("hi:Q", format=",.0f"),
        )
    )
    _fin = (
        pd.DataFrame(
            {
                "year": _s.years,
                "revenue": _s.revenue,
                "operating income": _s.operating_income,
                "net income": _s.net_income,
                "D&A": _s.dep_amort,
                "capex": _s.capex,
                "debt": _s.total_debt,
                "cash": _s.cash,
                "equity": _s.total_equity,
            }
        )
        .round(0)
        .astype({"year": int})
    )
    _cyc = (
        pd.DataFrame(
            {
                "year": CYCLICAL.years,
                "revenue": CYCLICAL.revenue,
                "operating income": CYCLICAL.operating_income,
                "net income": CYCLICAL.net_income,
            }
        )
        .round(0)
        .astype({"year": int})
    )
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-2"></a>
        ## 2. The three statements

        A listed company reports three linked tables once a year. Think of them as a P&L, a position
        snapshot and a cash ledger:

        - **Income statement** (a flow over the year): what it sold and what it kept. It runs from
          revenue down to net income, and every profitability number comes from it.
        - **Balance sheet** (a stock at year end): what it owns and owes. Debt, cash and shareholders'
          equity come from here. Assets $=$ liabilities $+$ equity, always.
        - **Cash flow statement** (a flow): actual cash in and out. Profit is an accounting opinion; cash is a fact. The gap between
          the two is where many problems hide.

        The lens reads one **row per fiscal year**, up to ten years ("the window"). A year is *known*
        only once it was filed (point in time, as in a backtest: no look-ahead). Everything below is
        computed over that window, or at its latest year.
        """
            ),
            mo.ui.table(_terms, selection=None, page_size=12, wrapped_columns=["in plain words"]),
            mo.md(
                r"""
        **Reading an income statement.** Below, Steady Co's latest year. The grey bars are costs. Operating costs are
        deducted first (leaving *operating income*, what the business itself earns), then interest to lenders, then tax.
        What remains is *net income*, the profit that belongs to shareholders.
        """
            ),
            _bars + _labels,
            mo.md("Steady Co, all eight years (millions). The window the lens would read:"),
            mo.ui.table(_fin, selection=None, page_size=8),
            mo.md(
                "Cyclical Co: same size, but note the losses in 2020 and 2024 and how net income swings."
            ),
            mo.ui.table(_cyc, selection=None, page_size=8),
        ]
    )
    return


@app.cell
def _(COLOURS, COMPANIES, FIELDS, alt, mo, pd, safe_ratio):
    _rows = []
    for _co in COMPANIES:
        _m = safe_ratio(_co.arr("operating_income"), _co.arr("revenue"))
        for _y, _v in zip(_co.years, _m, strict=True):
            _rows.append({"year": _y, "company": _co.name, "operating margin": float(_v)})
    _df = pd.DataFrame(_rows)
    _scale = alt.Scale(domain=list(COLOURS), range=list(COLOURS.values()))
    _lines = (
        alt.Chart(_df)
        .mark_line(point=True)
        .encode(
            x=alt.X("year:O", title=None),
            y=alt.Y("operating margin:Q", axis=alt.Axis(format="%")),
            color=alt.Color("company:N", scale=_scale, title=None),
        )
        .properties(
            width=520,
            height=260,
            title="Operating margin by year; dashed = the worst year (op_margin_min)",
        )
    )
    _floors = pd.DataFrame([{"company": c, "floor": FIELDS[c]["op_margin_min"]} for c in COLOURS])
    _floor_rules = (
        alt.Chart(_floors)
        .mark_rule(strokeDash=[4, 3])
        .encode(y="floor:Q", color=alt.Color("company:N", scale=_scale, legend=None))
    )
    _tbl = pd.DataFrame(
        {
            c: {
                "op_margin_mean": f"{FIELDS[c]['op_margin_mean']:.1%}",
                "op_margin_std": f"{FIELDS[c]['op_margin_std']:.1%}",
                "op_margin_min": f"{FIELDS[c]['op_margin_min']:.1%}",
                "roe_mean": f"{FIELDS[c]['roe_mean']:.1%}",
                "roe_min": f"{FIELDS[c]['roe_min']:.1%}",
                "roe_std": f"{FIELDS[c]['roe_std']:.1%}",
                "net_income_cv": f"{FIELDS[c]['net_income_cv']:.2f}",
                "loss_years": FIELDS[c]["loss_years"],
            }
            for c in COLOURS
        }
    )
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-3"></a>
        ## 3. Profitability

        **Operating margin** (`op_margin_mean`, `op_margin_std`, `op_margin_min`).
        In words: of each unit of sales, how much is left after the costs of running the business, before
        financing and tax. Like a gross return per unit of turnover.

        $$\text{operating margin}_t = \frac{\text{operating income}_t}{\text{revenue}_t}$$

        Three summaries over the window: the **mean**, the sample **standard deviation** (needs at least 3 years)
        and the **minimum** (`op_margin_min`, "the margin floor"). The floor is the useful one: a business with *pricing power*
        keeps its margin in a bad year, because customers keep paying. Margins differ hugely between industries
        (a software firm at 8 % is in trouble, a supermarket at 8 % is superb), so a margin is only
        comparable within a sector. That is what the ranks in section 9 are for.

        **Return on equity** (`roe_mean`, `roe_min`, `roe_std`).
        In words: profit earned per unit of the money shareholders have in the business.

        $$\text{ROE}_t = \frac{\text{net income}_t}{\text{common equity}_t}$$

        The ratio is skipped (not counted as zero) in a year where equity is not positive or is below 1 % of revenue:
        a near-zero denominator makes a meaningless 900 % ROE (section 10).
        A high ROE is only good if it is *not* produced by debt: borrowing shrinks equity and inflates the ratio. The next figure shows
        this.

        **Earnings consistency** (`net_income_cv`, `loss_years`).
        $\text{CV} = \sigma(\text{net income}) / \overline{\text{net income}}$, the coefficient of variation of
        net income over the window (null when the mean is not positive or fewer than 3 years). Low means steady earnings.
        `loss_years` is simply the number of years with net income below zero; the lens raises the
        `inconsistent_earnings` flag when it is 1 or more.
        """
            ),
            _lines + _floor_rules,
            mo.md(
                "**The profitability fields** for the two companies (the same fields the lens reads):"
            ),
            mo.ui.table(_tbl.reset_index(names="field"), selection=None),
            mo.md(
                r"""
        Steady Co's margin barely moves (small `op_margin_std`, a high floor), its ROE is stable and
        it never lost money. Cyclical Co's margin runs from negative to 17 %, its worst year loses money, and its earnings are volatile (high CV).
        """
            ),
        ]
    )
    return


@app.cell
def _(mo):
    capital_total = 500.0
    ebit_demo = 100.0
    debt_share = mo.ui.slider(
        0, 90, step=5, value=0, label="share of the capital funded by debt (%)", show_value=True
    )
    interest_rate = mo.ui.slider(
        2, 12, step=1, value=6, label="interest rate on the debt (%)", show_value=True
    )
    mo.vstack(
        [
            mo.md(
                r"""
        **ROE can be manufactured with debt.** Take one business that always earns 100 of operating income
        on 500 of capital, taxed at 25 %. Only the *funding* changes: the more is borrowed, the less equity
        shareholders put in, so the same profit spread over a smaller denominator gives a higher ROE.
        Move the slider.
        """
            ),
            mo.hstack([debt_share, interest_rate]),
        ]
    )
    return capital_total, debt_share, ebit_demo, interest_rate


@app.cell
def _(alt, capital_total, debt_share, ebit_demo, interest_rate, mo, np, pd):
    _shares = np.arange(0, 91, 5) / 100
    _debt = _shares * capital_total
    _interest = _debt * interest_rate.value / 100
    _ni = (ebit_demo - _interest) * 0.75
    _roe = _ni / (capital_total - _debt)
    _cover = np.where(_interest > 0, ebit_demo / np.where(_interest > 0, _interest, 1), np.nan)
    _df = pd.DataFrame({"debt share": _shares, "ROE": _roe, "interest cover": _cover})
    _now = debt_share.value / 100
    _d_now = _now * capital_total
    _i_now = _d_now * interest_rate.value / 100
    _roe_now = (ebit_demo - _i_now) * 0.75 / (capital_total - _d_now)
    _cov_now = ebit_demo / _i_now if _i_now > 0 else float("inf")
    _pt = pd.DataFrame({"debt share": [_now], "ROE": [_roe_now]})
    _roe_chart = (
        alt.Chart(_df)
        .mark_line()
        .encode(
            x=alt.X("debt share:Q", axis=alt.Axis(format="%")),
            y=alt.Y("ROE:Q", axis=alt.Axis(format="%")),
        )
        + alt.Chart(_pt)
        .mark_point(size=120, filled=True, color="firebrick")
        .encode(x="debt share:Q", y="ROE:Q")
    ).properties(width=300, height=220, title="ROE rises with debt")
    _cov_df = _df.dropna()
    _cov_chart = (
        alt.Chart(_cov_df)
        .mark_line(color="#d9822b")
        .encode(
            x=alt.X("debt share:Q", axis=alt.Axis(format="%")),
            y=alt.Y("interest cover:Q", scale=alt.Scale(type="log")),
        )
        + alt.Chart(pd.DataFrame({"y": [3]}))
        .mark_rule(strokeDash=[4, 3], color="firebrick")
        .encode(y="y:Q")
    ).properties(
        width=300,
        height=220,
        title="...while the cushion shrinks (interest cover, log; dashed = flag at 3)",
    )
    mo.vstack(
        [
            mo.hstack([_roe_chart, _cov_chart]),
            mo.md(
                f"At **{debt_share.value} %** debt: ROE **{_roe_now:.1%}**, interest cover "
                f"**{'no debt' if _i_now == 0 else f'{_cov_now:.1f}x'}**. The business did not get any better; only its funding changed. "
                "That is why the lens reads ROE *beside* interest cover and debt-to-equity, and why it prefers returns on the "
                "whole capital (next section), which do not care how the capital is funded."
            ),
        ]
    )
    return


@app.cell
def _(COLOURS, COMPANIES, FIELDS, alt, invested_capital, mo, pd, safe_ratio):
    _rows, _roic_rows = [], []
    for _co in COMPANIES:
        _cap = invested_capital(_co.arr("total_debt"), _co.arr("total_equity"), _co.arr("cash"))
        _roic = safe_ratio(_co.arr("operating_income"), _cap)
        for _y, _r in zip(_co.years, _roic, strict=True):
            _roic_rows.append({"year": _y, "company": _co.name, "pre-tax ROIC": float(_r)})
        _rows += [
            {"company": _co.name, "part": "debt", "amount": float(_co.arr("total_debt")[-1])},
            {"company": _co.name, "part": "equity", "amount": float(_co.arr("total_equity")[-1])},
            {"company": _co.name, "part": "less cash", "amount": -float(_co.arr("cash")[-1])},
        ]
    _stack = (
        alt.Chart(pd.DataFrame(_rows))
        .mark_bar()
        .encode(
            x=alt.X("company:N", title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("amount:Q", title="latest year (millions)"),
            color=alt.Color(
                "part:N",
                scale=alt.Scale(
                    domain=["debt", "equity", "less cash"], range=["#d9822b", "#2a7ab0", "#9a9a9a"]
                ),
                title=None,
            ),
            tooltip=["company", "part", "amount"],
        )
        .properties(width=260, height=260, title="Invested capital = debt + equity - cash")
    )
    _scale = alt.Scale(domain=list(COLOURS), range=list(COLOURS.values()))
    _roic_chart = (
        alt.Chart(pd.DataFrame(_roic_rows))
        .mark_line(point=True)
        .encode(
            x=alt.X("year:O", title=None),
            y=alt.Y("pre-tax ROIC:Q", axis=alt.Axis(format="%")),
            color=alt.Color("company:N", scale=_scale, title=None),
        )
        .properties(width=300, height=260, title="Pre-tax return on invested capital")
    )
    _tbl = pd.DataFrame(
        {
            c: {
                k: (
                    "n/a (null)"
                    if FIELDS[c][k] != FIELDS[c][k]
                    else f"{FIELDS[c][k]:.1%}"
                    if k != "capex_to_da_mean"
                    else f"{FIELDS[c][k]:.2f}x"
                )
                for k in (
                    "roic_pretax_mean",
                    "roic_pretax_min",
                    "roic_pretax_std",
                    "incremental_roic_pretax",
                    "capex_to_revenue_mean",
                    "capex_to_da_mean",
                )
            }
            for c in COLOURS
        }
    )
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-4"></a>
        ## 4. Returns on capital

        **Invested capital.** All the money tied up in running the business, however it was raised, net of
        idle cash:

        $$\text{invested capital} = \text{total debt} + \text{common equity} - \text{cash}$$

        **Pre-tax ROIC** (`roic_pretax_mean`, `roic_pretax_min`, `roic_pretax_std`). In words: what the *business itself*
        earns per unit of capital, before tax and independent of the mix of debt and equity.

        $$\text{ROIC}_{pre\text{-}tax,t} = \frac{\text{operating income}_t}{\text{invested capital}_t}$$

        Years with non-positive invested capital are skipped. This is the cleaner cousin of ROE: the debt
        trick from the previous section does not change it. A *durable* advantage shows up as ROIC that
        is high **and stays high** (small std, high min). A business earning 25 % on capital while its cost
        of capital is 8 % can reinvest at a profit; one earning 4 % destroys value when it grows.
        """
            ),
            mo.hstack([_stack, _roic_chart]),
            mo.md(
                r"""
        **Incremental ROIC** (`incremental_roic_pretax`). In words: the return on *new* capital. If the company
        put in another unit of capital over the last five years, how much extra operating income did it
        get? This is the sharpest "moat" test, because the average ROIC can be high from old, cheap assets
        while new investment earns little.

        $$\text{incremental ROIC} = \frac{\text{op income}_{latest} - \text{op income}_{base}}{\text{capital}_{latest} - \text{capital}_{base}}$$

        The base is the year closest to five years back (else three). It is null unless the capital grew by
        at least 10 % of its starting level: otherwise a near-flat denominator gives a huge, meaningless
        ratio (for instance buybacks offsetting reinvestment).

        **Capex intensity** (`capex_to_revenue_mean`, `capex_to_da_mean`). *Capex* is the cash a company
        spends on assets that last years. $\text{capex}/\text{revenue}$ says how capital-hungry the business is
        (a software firm: low; a steelmaker: high). $\text{capex}/\text{D\&A}$ compares spend with the
        accounting charge for *past* spend; above 1 means the company is growing its asset base beyond just
        replacing what wears out. A low reinvestment need is one of the signs of a moat.
        """
            ),
            mo.ui.table(_tbl.reset_index(names="field"), selection=None),
            mo.md(
                "Steady Co earns about 16 % on both old and new capital: the signature of a durable business. "
                "Cyclical Co's incremental ROIC is null: its invested capital grew only about 4 % over the window, "
                "under the 10 % needed, so the ratio would be dominated by noise."
            ),
        ]
    )
    return


@app.cell
def _(mo):
    new_capital = 100.0
    gain_a = mo.ui.slider(
        0,
        40,
        step=1,
        value=25,
        label="extra operating income from 100 of new capital",
        show_value=True,
    )
    mo.vstack(
        [
            mo.md(
                r"""
        **Incremental ROIC by hand.** A company puts 100 more into the business (new plant, new stores).
        Its operating income rises by `x`. Incremental ROIC is just $x/100$. Slide `x` to see the story it tells:
        """
            ),
            gain_a,
        ]
    )
    return gain_a, new_capital


@app.cell
def _(gain_a, mo, new_capital):
    _r = gain_a.value / new_capital
    _verdict = (
        "A **moat-like** reinvestment: each extra unit of capital earns well above any plausible cost of capital."
        if _r >= 0.20
        else "Adequate: roughly pays for its capital but no sign of an advantage."
        if _r >= 0.10
        else "**Value-destroying growth**: new capital earns less than it costs, so growth makes the owners poorer."
    )
    mo.md(f"Incremental ROIC = **{_r:.0%}**. {_verdict}")
    return


@app.cell
def _(COLOURS, COMPANIES, FIELDS, alt, mo, pd):
    _rows = []
    for _co in COMPANIES:
        for _y, _d, _c in zip(_co.years, _co.arr("dep_amort"), _co.arr("capex"), strict=True):
            _rows += [
                {"year": _y, "company": _co.name, "series": "D&A", "millions": float(_d)},
                {"year": _y, "company": _co.name, "series": "capex", "millions": float(_c)},
            ]
    _chart = (
        alt.Chart(pd.DataFrame(_rows))
        .mark_line(point=True)
        .encode(
            x=alt.X("year:O", title=None),
            y=alt.Y("millions:Q"),
            color=alt.Color(
                "series:N",
                scale=alt.Scale(domain=["D&A", "capex"], range=["#9a9a9a", "#2a7ab0"]),
                title=None,
            ),
            strokeDash=alt.StrokeDash("series:N", legend=None),
        )
        .properties(width=240, height=200)
        .facet(column=alt.Column("company:N", sort=list(COLOURS), title=None))
    )
    mo.vstack(
        [
            mo.md(
                "**Capex against D&A.** Where capex sits above D&A the company is investing beyond "
                "maintenance. Cyclical Co spends "
                f"{FIELDS['Cyclical Co']['capex_to_da_mean']:.2f}x its D&A on average, Steady Co "
                f"{FIELDS['Steady Co']['capex_to_da_mean']:.2f}x. This distinction drives *owner earnings* (section 6)."
            ),
            _chart,
        ]
    )
    return


@app.cell
def _(COLOURS, COMPANIES, FIELDS, alt, mo, pd):
    _shock = pd.DataFrame(
        [
            {
                "company": _co.name,
                "operating income falls by": _s,
                "interest cover": float(
                    _co.arr("operating_income")[-1] * (1 - _s) / _co.arr("interest_expense")[-1]
                ),
            }
            for _co in COMPANIES
            for _s in [x / 100 for x in range(0, 101, 5)]
        ]
    )
    _scale = alt.Scale(domain=list(COLOURS), range=list(COLOURS.values()))
    _chart = (
        alt.Chart(_shock)
        .mark_line()
        .encode(
            x=alt.X("operating income falls by:Q", axis=alt.Axis(format="%")),
            y=alt.Y("interest cover:Q", scale=alt.Scale(domain=[0, 30], clamp=True)),
            color=alt.Color("company:N", scale=_scale, title=None),
        )
        + alt.Chart(pd.DataFrame({"y": [3]}))
        .mark_rule(strokeDash=[4, 3], color="firebrick")
        .encode(y="y:Q")
    ).properties(
        width=520,
        height=260,
        title="How much operating income can fall before cover hits the flag at 3x",
    )
    mo.vstack(
        [
            mo.md(
                rf"""
        <a id="sec-5"></a>
        ## 5. The balance sheet

        Leverage is what turns a bad year into a bankruptcy. Three numbers, all measured at the latest year:

        **Debt-to-equity** (`debt_to_equity`): $\text{{total debt}} / \text{{common equity}}$, null when equity is not positive. Total debt includes finance leases and excludes
        operating-lease liabilities. How much of the funding is borrowed. There is no flag on it
        because normal leverage differs by industry (a utility carries much more than a software company).
        Steady Co: **{FIELDS["Steady Co"]["debt_to_equity"]:.2f}x**; Cyclical Co: **{FIELDS["Cyclical Co"]["debt_to_equity"]:.2f}x**.

        **Net debt** (`net_debt`): $\text{{total debt}} - \text{{cash}}$. Negative means a net cash position.
        Steady Co: **{FIELDS["Steady Co"]["net_debt"]:,.0f}**; Cyclical Co: **{FIELDS["Cyclical Co"]["net_debt"]:,.0f}** (millions).

        **Interest cover** (`interest_cover`): operating income (EBIT) over interest expense.

        $$\text{{interest cover}} = \frac{{\text{{operating income}}}}{{\text{{interest expense}}}}$$

        How many times over the year's profit pays the lenders. Think of it as a debt-service coverage ratio. The lens
        raises `high_leverage` below **3x**. (Credit-rating bands are usually on EBITDA, a larger number, so this EBIT-based
        cut is deliberately stricter.) Steady Co: **{FIELDS["Steady Co"]["interest_cover"]:.1f}x**;
        Cyclical Co: **{FIELDS["Cyclical Co"]["interest_cover"]:.1f}x**.

        **Why a cyclical business needs more cover than a stable one.** Operating income is what
        remains after fixed costs, so a modest fall in sales is a large fall in operating income, while interest is a fixed
        contractual payment. The figure takes each company's latest year and cuts operating income:
        """
            ),
            _chart,
        ]
    )
    return


@app.cell
def _(COLOURS, COMPANIES, FIELDS, MIN_DENOMINATOR_SHARE, alt, mo, owner_earnings, pd):
    _rows = []
    for _co in COMPANIES:
        _fcf = _co.arr("operating_cash_flow") - _co.arr("capex")
        _oe = owner_earnings(_co.arr("net_income"), _co.arr("dep_amort"), _co.arr("capex"))
        for _y, _n, _f, _o in zip(_co.years, _co.arr("net_income"), _fcf, _oe, strict=True):
            _rows += [
                {"year": _y, "company": _co.name, "series": "net income", "millions": float(_n)},
                {
                    "year": _y,
                    "company": _co.name,
                    "series": "free cash flow",
                    "millions": float(_f),
                },
                {
                    "year": _y,
                    "company": _co.name,
                    "series": "owner earnings",
                    "millions": float(_o),
                },
            ]
    _chart = (
        alt.Chart(pd.DataFrame(_rows))
        .mark_line(point=True)
        .encode(
            x=alt.X("year:O", title=None),
            y="millions:Q",
            color=alt.Color(
                "series:N",
                scale=alt.Scale(
                    domain=["net income", "free cash flow", "owner earnings"],
                    range=["#9a9a9a", "#2a7ab0", "#d9822b"],
                ),
                title=None,
            ),
        )
        .properties(width=240, height=220)
        .facet(column=alt.Column("company:N", sort=list(COLOURS), title=None))
    )
    mo.vstack(
        [
            mo.md(
                rf"""
        <a id="sec-6"></a>
        ## 6. Cash generation

        Profit is an accounting opinion; cash is a fact. This group checks that profit turns into cash that owners
        could actually take out.

        **Free cash flow** (`fcf`): $\text{{operating cash flow}} - \text{{capex}}$. The cash left after keeping the
        business running and growing. Latest year: Steady Co **{FIELDS["Steady Co"]["fcf"]:,.0f}**, Cyclical Co
        **{FIELDS["Cyclical Co"]["fcf"]:,.0f}**.

        **FCF conversion** (`fcf_conversion`): $\sum \text{{FCF}} / \sum \text{{net income}}$ over the window. A value near 1
        or above means profit shows up as cash; well below means profit is being eaten by capex or working
        capital, or is not real. It is null when summed net income is not positive or is below {MIN_DENOMINATOR_SHARE:.0%} of
        summed revenue. The `low_cash_conversion` flag fires below **0.5** with positive earnings, though heavy
        reinvestment is a normal cause and the model is told to weigh that.
        Steady Co **{FIELDS["Steady Co"]["fcf_conversion"]:.2f}**, Cyclical Co **{FIELDS["Cyclical Co"]["fcf_conversion"]:.2f}**.

        **Owner earnings** (`owner_earnings`): an estimate of what is left for owners after the spending needed
        merely to *stay in business*. Of capex, only the maintenance part is unavoidable; the rest buys growth, and
        growth is optional. Maintenance capex is not reported, so D&A is used as the proxy:

        $$\text{{owner earnings}} = \text{{net income}} + \text{{D\&A}} - \max(\text{{capex}},\ \text{{D\&A}})$$

        The $\max$ means capex below D&A never *adds* to earnings (you cannot get rich by underinvesting); capex above D&A is
        deducted in full. The number is the **median of the last three years** to damp one-off years.
        It is not a reported figure and not the same as free cash flow.
        """
            ),
            _chart,
        ]
    )
    return


@app.cell
def _(mo):
    capex_demo = mo.ui.slider(
        40,
        180,
        step=10,
        value=140,
        label="capex (D&A fixed at 100, net income at 200)",
        show_value=True,
    )
    capex_demo
    return (capex_demo,)


@app.cell
def _(alt, capex_demo, mo, np, owner_earnings, pd):
    _ni, _da = 200.0, 100.0
    _grid = np.arange(40, 181, 10, dtype=float)
    _new = owner_earnings(np.full_like(_grid, _ni), np.full_like(_grid, _da), _grid)
    _old = (
        _ni + _da - _grid
    )  # the earlier form: add back D&A minus capex, even when negative capex excess
    _df = pd.concat(
        [
            pd.DataFrame(
                {
                    "capex": _grid,
                    "owner earnings": _new,
                    "form": "current: NI + D&A - max(capex, D&A)",
                }
            ),
            pd.DataFrame(
                {"capex": _grid, "owner earnings": _old, "form": "earlier: NI + D&A - capex"}
            ),
        ]
    )
    _chart = (
        alt.Chart(_df)
        .mark_line(point=True)
        .encode(
            x="capex:Q",
            y=alt.Y("owner earnings:Q", scale=alt.Scale(domain=[100, 280])),
            color=alt.Color("form:N", title=None),
        )
        .properties(width=520, height=240)
    )
    _c = float(capex_demo.value)
    _now = float(owner_earnings(np.array([_ni]), np.array([_da]), np.array([_c]))[0])
    _text = f"Capex **{_c:.0f}** against D&A 100: owner earnings **{_now:.0f}**. " + (
        "Capex is below D&A, so the current form floors the deduction at D&A. A company that skips maintenance does not look richer. "
        "The earlier form would have shown "
        f"{_ni + _da - _c:.0f}, rewarding underinvestment."
        if _c < _da
        else "Capex is above D&A, so the excess is deducted: the company is spending to grow, and owners get less now."
    )
    mo.vstack([_chart, mo.md(_text)])
    return


@app.cell
def _(COLOURS, COMPANIES, FIELDS, alt, mo, pd):
    _rows = [
        {
            "year": _y,
            "company": _co.name,
            "shares (first year = 100)": float(_s / _co.arr("shares")[0] * 100),
        }
        for _co in COMPANIES
        for _y, _s in zip(_co.years, _co.arr("shares"), strict=True)
    ]
    _scale = alt.Scale(domain=list(COLOURS), range=list(COLOURS.values()))
    _chart = (
        alt.Chart(pd.DataFrame(_rows))
        .mark_line(point=True)
        .encode(
            x=alt.X("year:O", title=None),
            y=alt.Y("shares (first year = 100):Q", scale=alt.Scale(zero=False)),
            color=alt.Color("company:N", scale=_scale, title=None),
        )
        .properties(width=520, height=230, title="Diluted share count")
    )
    mo.vstack(
        [
            mo.md(
                rf"""
        **Share count growth** (`share_count_cagr`): the compound annual growth of weighted-average diluted shares,
        $(\text{{shares}}_{{last}}/\text{{shares}}_{{first}})^{{1/y}}-1$. Every new share issued (to pay staff, to
        raise money) means each existing share owns a smaller slice of the same company: a hidden tax on owners.
        Negative growth is buybacks, the opposite. The `dilution` flag, computed in code, fires above **3 % a year** (about 10 % over three years).
        Steady Co: **{FIELDS["Steady Co"]["share_count_cagr"]:+.1%}** a year; Cyclical Co: **{FIELDS["Cyclical Co"]["share_count_cagr"]:+.1%}**.
        """
            ),
            _chart,
        ]
    )
    return


@app.cell
def _(COLOURS, COMPANIES, FIELDS, alt, mo, pd):
    _rows = [
        {
            "year": _y,
            "company": _co.name,
            "revenue (first year = 100)": float(_r / _co.arr("revenue")[0] * 100),
        }
        for _co in COMPANIES
        for _y, _r in zip(_co.years, _co.arr("revenue"), strict=True)
    ]
    _scale = alt.Scale(domain=list(COLOURS), range=list(COLOURS.values()))
    _chart = (
        alt.Chart(pd.DataFrame(_rows))
        .mark_line(point=True)
        .encode(
            x=alt.X("year:O", title=None),
            y=alt.Y("revenue (first year = 100):Q", scale=alt.Scale(zero=False)),
            color=alt.Color("company:N", scale=_scale, title=None),
        )
        .properties(width=520, height=230, title="Revenue, indexed")
    )
    mo.vstack(
        [
            mo.md(
                rf"""
        <a id="sec-7"></a>
        ## 7. Growth

        **Revenue CAGR, 3 years** (`revenue_cagr_3y`): compound annual revenue growth over the last three years,
        $(\text{{revenue}}_{{last}}/\text{{revenue}}_{{base}})^{{1/y}}-1$, with the base the year nearest three years
        earlier. Both ends must be positive. It is the only trend field that feeds a sector rank. It does not
        raise a flag: growth is context for the price, and growth bought with poor incremental returns (section 4) is
        worth little.

        Steady Co: **{FIELDS["Steady Co"]["revenue_cagr_3y"]:+.1%}** a year. Cyclical Co: **{FIELDS["Cyclical Co"]["revenue_cagr_3y"]:+.1%}**:
        a three-year window ending near a cyclical peak or trough flatters or punishes it. Its revenue
        wanders up and down with no trend.
        """
            ),
            _chart,
        ]
    )
    return


@app.cell
def _(DEFAULT_HURDLE_HIGH, DEFAULT_HURDLE_LOW, MAX_PERIOD_AGE_MONTHS, mo):
    price_mult = mo.ui.slider(
        0.25,
        3.0,
        step=0.05,
        value=1.0,
        label="market cap, as a multiple of the starting figure",
        show_value=True,
    )
    hurdle_hi = mo.ui.slider(
        4,
        14,
        step=0.5,
        value=DEFAULT_HURDLE_HIGH * 100,
        label="high hurdle rate % (gives value_low)",
        show_value=True,
    )
    hurdle_lo = mo.ui.slider(
        2,
        10,
        step=0.5,
        value=DEFAULT_HURDLE_LOW * 100,
        label="low hurdle rate % (gives value_high)",
        show_value=True,
    )
    mo.vstack(
        [
            mo.md(
                rf"""
        <a id="sec-8"></a>
        ## 8. Valuation

        The lens needs to know whether the price is sane. Everything here is on the **latest known annual period**
        and the price on one date. It is `None` when that period ended more than {MAX_PERIOD_AGE_MONTHS} months before the price date, so a stale
        figure never masquerades as current.

        **Market cap** (`market_cap`): share price $\times$ shares outstanding, converted to the reporting currency: what the
        market values the whole equity at.

        **Earnings yield** (`earnings_yield`): $\text{{net income}} / \text{{market cap}}$. What you earn per unit paid, the
        inverse of the **P/E** (`pe`) $= \text{{market cap}} / \text{{net income}}$. The P/E is null for non-positive net income or
        net income below 1 % of revenue (a near-zero profit gives a meaningless multiple).

        **Owner earnings yield** (`owner_earnings_yield`): $\text{{owner earnings}} / \text{{market cap}}$, the same idea
        on the cleaner earnings of section 6.

        **Value range** (`value_low`, `value_high`). Treat owner earnings as a perpetuity with *no growth*:
        $V = \text{{owner earnings}} / r$. Two hurdle rates give a band: **{DEFAULT_HURDLE_HIGH:.0%}** gives the low value, **{DEFAULT_HURDLE_LOW:.0%}** gives the high
        value, so the price is "fair" at the midpoint's 7.5 % yield. It is a *no-growth floor*, a conservative anchor and not a
        forecast.

        **Price to value** (`price_to_value`): $\text{{market cap}} / \tfrac{{1}}{{2}}(\text{{value low}} + \text{{value high}})$. Below 1: the
        market asks less than the no-growth floor (a margin of safety). Above 1: you are paying for growth.

        **The lens treats all of this as context only.** The floor has not been validated, so a price above the band
        is not by itself a reason to avoid a business. Move the sliders:
        """
            ),
            mo.hstack([price_mult, hurdle_hi, hurdle_lo]),
        ]
    )
    return hurdle_hi, hurdle_lo, price_mult


@app.cell
def _(COLOURS, COMPANIES, alt, hurdle_hi, hurdle_lo, lens_fields, mo, pd, price_mult):
    _rows, _band, _text = [], [], []
    for _co in COMPANIES:
        _f = lens_fields(
            _co,
            market_cap=_co.market_cap * price_mult.value,
            hurdle_low=hurdle_lo.value / 100,
            hurdle_high=hurdle_hi.value / 100,
        )
        _band.append(
            {
                "company": _co.name,
                "low": _f["value_low"],
                "high": _f["value_high"],
                "market cap": _f["market_cap"],
            }
        )
        _text.append(
            {
                "company": _co.name,
                "market cap": f"{_f['market_cap']:,.0f}",
                "earnings yield": f"{_f['earnings_yield']:.1%}",
                "P/E": "n/a" if _f["pe"] != _f["pe"] else f"{_f['pe']:.1f}",
                "owner earnings": f"{_f['owner_earnings']:,.0f}",
                "owner earnings yield": f"{_f['owner_earnings_yield']:.1%}",
                "value_low": f"{_f['value_low']:,.0f}",
                "value_high": f"{_f['value_high']:,.0f}",
                "price_to_value": f"{_f['price_to_value']:.2f}",
            }
        )
    _b = pd.DataFrame(_band)
    _scale = alt.Scale(domain=list(COLOURS), range=list(COLOURS.values()))
    _bar = (
        alt.Chart(_b)
        .mark_bar(height=18, opacity=0.35)
        .encode(
            y=alt.Y("company:N", title=None),
            x=alt.X("low:Q", title="millions"),
            x2="high:Q",
            color=alt.Color("company:N", scale=_scale, legend=None),
        )
    )
    _tick = (
        alt.Chart(_b)
        .mark_tick(thickness=3, height=32, color="black")
        .encode(y="company:N", x="market cap:Q")
    )
    mo.vstack(
        [
            (_bar + _tick).properties(
                width=520, height=130, title="Value band (shaded) against market cap (black tick)"
            ),
            mo.ui.table(pd.DataFrame(_text), selection=None),
            mo.md(
                "Cyclical Co's band is narrow and low because its owner earnings are small: it spends more than D&A on capex "
                "and its profit is thin. Steady Co's band is wide and high, and its market cap sits well inside it at the starting price, "
                "so `price_to_value` is just above 1. Pushing a market cap above its band raises `price_to_value`; "
                "the lens describes that but does not penalise it."
            ),
        ]
    )
    return


@app.cell
def _(
    FUNDAMENTAL_FIELD_SOURCES,
    FUNDAMENTAL_PEER_FIELDS,
    MAX_PEER_PERIOD_AGE_MONTHS,
    MIN_PEERS_DEFAULT,
    mo,
    pd,
):
    _meaning = {
        "op_margin_mean": (
            "operating margin, window mean",
            "higher = more profitable per unit of sales",
        ),
        "op_margin_min": (
            "worst operating margin in the window",
            "higher = margins hold up in bad years",
        ),
        "roic_pretax_mean": (
            "pre-tax return on invested capital, mean",
            "higher = better returns on capital",
        ),
        "roe_mean": ("return on equity, mean", "higher is better only if not debt-fuelled"),
        "capex_to_revenue_mean": (
            "capex as a share of revenue",
            "NOT a grade: high = capital-hungry, low = capital-light",
        ),
        "fcf_conversion": ("free cash flow over net income", "higher = profits turn into cash"),
        "revenue_cagr_3y": (
            "3-year revenue growth",
            "higher = faster growth (not necessarily better value)",
        ),
        "earnings_yield": (
            "net income over market cap",
            "higher = cheaper on earnings; does not move the stance",
        ),
        "owner_earnings_yield": (
            "owner earnings over market cap",
            "higher = cheaper on owner earnings; does not move the stance",
        ),
        "debt_to_equity": ("total debt over equity", "NOT a grade: high = more leveraged"),
    }
    _tbl = pd.DataFrame(
        [
            {
                "field (id: `<field>_rank`)": f,
                "measure": _meaning[f][0],
                "read from": FUNDAMENTAL_FIELD_SOURCES[f],
                "high percentile means": _meaning[f][1],
            }
            for f in FUNDAMENTAL_PEER_FIELDS
        ]
    )
    sector_tbl = _tbl
    mo.vstack(
        [
            mo.md(
                rf"""
        <a id="sec-9"></a>
        ## 9. Sector ranks

        **Why rank?** A level means little without context. An operating margin of 8 % is a failure for a software
        company and an excellent result for a supermarket. A debt-to-equity of 3 is alarming in retail and routine
        in a utility. So for ten of the levels above, the pipeline also computes where the company sits among
        **its peers**: companies in the same *sector* and the same *region* (for instance `Industrials@Europe`).

        **Percentile** (`percentile`): the company's rank among its peers plus itself, scaled so the lowest is 0 and the highest 1,
        $\text{{percentile}} = (r-1)/(n-1)$. You know this from cross-sectional signals. **Quartile** (`quartile`) cuts it into four
        equal buckets, 1 = bottom, 4 = top. **Peer count** (`peer_count`) is how many peers had a value.

        **Peer set** (`peer_set`) and **fallback** (`fallback`). The home group is the sector within the region. If it has
        fewer than {MIN_PEERS_DEFAULT} peers with a value, the group widens to the sector across the whole screen
        (`Industrials@screen`) and `fallback` is true, so a thin sector is visible instead of silently ranking against
        noise. A peer is only counted if its latest annual period is at most {MAX_PEER_PERIOD_AGE_MONTHS} months old. A rank may be null, with a note, and a null
        rank is not evidence.

        **A rank is a position, not a grade.** The ten fields:
        """
            ),
            mo.ui.table(
                _tbl,
                selection=None,
                page_size=10,
                wrapped_columns=["measure", "high percentile means"],
            ),
            mo.md(
                r"""
        Ranks are **optional evidence**: they raise no flags, the lens still runs with all ten missing, and the two yield ranks
        do not move the stance. They exist so the model reads "margin 8 %" next to "bottom decile of software" or "top decile of retail".
        Try it:
        """
            ),
        ]
    )
    return (sector_tbl,)


@app.cell
def _(mo):
    sector_pick = mo.ui.dropdown(
        ["Software", "Retail", "Utilities"], value="Software", label="sector"
    )
    margin_pick = mo.ui.slider(
        0, 40, step=1, value=8, label="candidate operating margin (%)", show_value=True
    )
    mo.hstack([sector_pick, margin_pick])
    return margin_pick, sector_pick


@app.cell
def _(MIN_PEERS_DEFAULT, alt, margin_pick, mo, np, pd, percentile_among, quartile_of, sector_pick):
    _centres = {"Software": (0.25, 0.08), "Retail": (0.05, 0.02), "Utilities": (0.18, 0.04)}
    _mu, _sd = _centres[sector_pick.value]
    _rng = np.random.default_rng(11)
    _peers = _rng.normal(_mu, _sd, size=MIN_PEERS_DEFAULT + 20)
    _cand = margin_pick.value / 100
    _pct = percentile_among(_cand, _peers)
    _q = quartile_of(_pct)
    _df = pd.DataFrame({"operating margin": _peers, "y": _rng.uniform(0.2, 0.8, _peers.size)})
    _dots = (
        alt.Chart(_df)
        .mark_circle(size=60, opacity=0.5, color="#9a9a9a")
        .encode(
            x=alt.X(
                "operating margin:Q", axis=alt.Axis(format="%"), scale=alt.Scale(domain=[-0.1, 0.5])
            ),
            y=alt.Y("y:Q", axis=None),
        )
    )
    _rule = (
        alt.Chart(pd.DataFrame({"x": [_cand]}))
        .mark_rule(color="firebrick", strokeWidth=3)
        .encode(x="x:Q")
    )
    mo.vstack(
        [
            (_dots + _rule).properties(
                width=520,
                height=120,
                title=f"{sector_pick.value}: {_peers.size} peers (grey) and the candidate (red)",
            ),
            mo.md(
                f"Same **{_cand:.0%}** margin: percentile **{_pct:.2f}**, quartile **{_q}** of 4 in *{sector_pick.value}*. "
                "Switch the sector and the same level changes meaning. Computed with `percentile_among` and `quartile_of`, "
                "the single-candidate form of the kernel the lens's peer node runs."
            ),
        ]
    )
    return


@app.cell
def _(
    MAX_PERIOD_AGE_MONTHS,
    MIN_DENOMINATOR_SHARE,
    MIN_INCREMENTAL_CAPITAL_SHARE,
    QUALITY_VALUE_EXCLUDED_INDUSTRIES,
    guarded_ratio,
    mo,
    np,
    pd,
    safe_ratio,
):
    _ni = np.array([40.0, 45.0, 50.0, 52.0, 55.0])
    _eq = np.array([400.0, 420.0, 0.6, 450.0, 480.0])
    _rev = np.array([1000.0, 1050.0, 1100.0, 1150.0, 1200.0])
    _naive = safe_ratio(_ni, _eq)
    _guard = guarded_ratio(_ni, _eq, _rev)
    _years = [2020, 2021, 2022, 2023, 2024]
    _df = pd.DataFrame(
        {
            "year": _years,
            "net income": _ni,
            "equity": _eq,
            "ROE, plain ratio": [f"{x:.0%}" for x in _naive],
            "ROE, guarded": ["skipped" if np.isnan(x) else f"{x:.0%}" for x in _guard],
        }
    )
    mo.vstack(
        [
            mo.md(
                rf"""
        <a id="sec-10"></a>
        ## 10. When a number is missing or not meaningful

        The lens is told that **missing or thin data is a limit on its confidence, not a fact about the company**.
        The calc layer therefore declines to produce a number rather than produce a wrong one, and says why.

        **Guarded ratios.** A denominator close to zero gives a huge ratio that is noise. In 2022 below, the company's equity was written
        down to almost nothing (a one-off): net income over 0.6 gives a ROE of about 8,300 %. The guard skips any year
        whose denominator is not positive or is below {MIN_DENOMINATOR_SHARE:.0%} of revenue; the mean is taken over the years
        that remain.
        """
            ),
            mo.ui.table(_df, selection=None),
            mo.md(
                rf"""
        **The other guards.**

        - **Stale periods**: earnings-based valuation fields are null when the latest usable period ended more than
          {MAX_PERIOD_AGE_MONTHS} months before the price date. A latest-point field may come from up to two periods before the
          newest; `field_periods` lists any that did, so the lens can weigh them less.
        - **Depth** (`field_depth`): a field computed over fewer periods than the window's `periods` (for instance ROIC needs debt,
          equity and cash, which may exist only for some years) is listed with its depth; the lens lowers its conviction.
        - **Why it is null** (`field_notes`): a reason per field (non-positive denominator, stale period, owner earnings
          from the latest year only).
        - **Skipped periods** (`skipped_periods`): years the data provider's checks rejected, so a gap in the years is visible.
        - **Incremental ROIC** is null unless capital grew by at least {MIN_INCREMENTAL_CAPITAL_SHARE:.0%} of its starting level.
        - **Not applicable**: the lens abstains with no model call for {", ".join(f"*{i}*" for i in QUALITY_VALUE_EXCLUDED_INDUSTRIES)}.

        **How much history is enough?** Drag the slider: the lens wants 8 annual periods, needs at least 3 and
        abstains below that. Some statistics need their own minimum.
        """
            ),
        ]
    )
    return


@app.cell
def _(mo):
    n_periods = mo.ui.slider(
        1, 10, step=1, value=5, label="annual periods available", show_value=True
    )
    n_periods
    return (n_periods,)


@app.cell
def _(mo, n_periods, pd):
    _n = n_periods.value
    _status = (
        "**Abstain**: fewer than 3 periods, no model call."
        if _n < 3
        else "Runs, with lower conviction (8 periods wanted). The framework adds a `thin_history` flag unless the data provider simply cannot supply more."
        if _n < 8
        else "Full depth."
    )
    _rules = pd.DataFrame(
        [
            ("Period mean (margins, ROE, ROIC, capex ratios)", 1),
            ("Standard deviation, coefficient of variation", 3),
            ("Owner earnings as a 3-year median (else the latest year)", 3),
            ("Share count growth", 2),
            ("Incremental ROIC (a base ~3 years back)", 4),
            ("Revenue CAGR, 3 years", 4),
            ("Incremental ROIC (a base ~5 years back)", 6),
        ],
        columns=["statistic", "periods needed"],
    )
    _rules["available"] = ["yes" if _n >= k else "no" for k in _rules["periods needed"]]
    mo.vstack([mo.md(f"With **{_n}** periods: {_status}"), mo.ui.table(_rules, selection=None)])
    return


@app.cell
def _(QUALITY_VALUE_FLAGS, mo):
    flag_cover = mo.ui.slider(
        0.5, 12, step=0.5, value=5, label="interest_cover (x)", show_value=True
    )
    flag_dilution = mo.ui.slider(
        -3, 8, step=0.5, value=1, label="share_count_cagr (% a year)", show_value=True
    )
    flag_loss = mo.ui.slider(0, 4, step=1, value=0, label="loss_years", show_value=True)
    flag_conv = mo.ui.slider(
        0.0,
        1.5,
        step=0.05,
        value=0.9,
        label="fcf_conversion (with positive earnings)",
        show_value=True,
    )
    mo.vstack(
        [
            mo.md(
                rf"""
        <a id="sec-11"></a>
        ## 11. Flags, stance and conviction

        **Stance** is a whole number from $-2$ to $+2$: $-2$ "strong avoid" (weak quality), 0 neutral, $+2$ "strong buy"
        (high quality). **Quality sets the stance**: returns on capital and equity, consistency of earnings,
        cash conversion, balance-sheet resilience. Valuation, ranks and the yield fields do not move it.

        **Conviction** is how sure the model is. It drops when key fields are stale (`field_periods`), rest on fewer periods
        (`field_depth`) or the history is thin; those limits go in `data_notes`, never in claims about the company.

        **Flags** are a closed list of codes the model may raise, each with a trigger that the evidence must satisfy. The
        list is: {", ".join(f"`{f}`" for f in sorted(QUALITY_VALUE_FLAGS))} (plus the framework's `thin_history`).
        `dilution` is not the model's to raise: the lens computes it in code from `share_count_cagr`, and the model only
        weighs the share-count trend.

        | flag | trigger | source field |
        |---|---|---|
        | `high_leverage` | interest cover below 3 | `balance_sheet.interest_cover` |
        | `dilution` (computed in code) | share count growth above 3 % a year | `cash_generation.share_count_cagr` |
        | `inconsistent_earnings` | 1 or more loss years | `profitability.loss_years` |
        | `low_cash_conversion` | FCF conversion below 0.5, with positive earnings | `cash_generation.fcf_conversion` |
        | `accounting_concern` | figures that contradict each other across inputs | (judgement) |

        `debt_to_equity`, `net_income_cv` and `price_to_value` deliberately have **no** flag: normal leverage, earnings variability
        and valuation differ by kind of business, so they are weighed as context. Try the triggers:
        """
            ),
            mo.hstack([flag_cover, flag_dilution]),
            mo.hstack([flag_loss, flag_conv]),
        ]
    )
    return flag_conv, flag_cover, flag_dilution, flag_loss


@app.cell
def _(DILUTION_THRESHOLD, flag_conv, flag_cover, flag_dilution, flag_loss, mo):
    HIGH_LEVERAGE_COVER = 3.0
    DILUTION_CAGR = DILUTION_THRESHOLD
    LOSS_YEARS_MIN = 1
    LOW_CONVERSION = 0.5

    def raised_flags(
        interest_cover, share_count_cagr, loss_years, fcf_conversion, net_income_positive=True
    ):
        """The flags whose numeric trigger the evidence meets (`accounting_concern` is a judgement, not a number)."""
        flags = []
        if interest_cover < HIGH_LEVERAGE_COVER:
            flags.append("high_leverage")
        if share_count_cagr > DILUTION_CAGR:
            flags.append("dilution")
        if loss_years >= LOSS_YEARS_MIN:
            flags.append("inconsistent_earnings")
        if fcf_conversion < LOW_CONVERSION and net_income_positive:
            flags.append("low_cash_conversion")
        return flags

    _raised = raised_flags(
        flag_cover.value, flag_dilution.value / 100, flag_loss.value, flag_conv.value
    )
    mo.callout(
        mo.md(
            "**Flags raised:** "
            + (", ".join(f"`{f}`" for f in _raised) if _raised else "none")
            + "\n\nThe model may raise a flag only when its trigger holds; a flag with no trigger fails validation."
            + " `dilution` is raised by the lens's code, never by the model."
        ),
        kind="warn" if _raised else "success",
    )
    return DILUTION_CAGR, HIGH_LEVERAGE_COVER, LOSS_YEARS_MIN, LOW_CONVERSION, raised_flags


@app.cell
def _(COLOURS, FIELDS, mo, pd, raised_flags):
    _rows = [
        ("Operating margin, mean", "op_margin_mean", "{:.1%}"),
        ("Operating margin, worst year", "op_margin_min", "{:.1%}"),
        ("ROE, mean", "roe_mean", "{:.1%}"),
        ("Pre-tax ROIC, mean", "roic_pretax_mean", "{:.1%}"),
        ("Pre-tax ROIC, worst year", "roic_pretax_min", "{:.1%}"),
        ("Incremental ROIC", "incremental_roic_pretax", "{:.1%}"),
        ("Net income CV", "net_income_cv", "{:.2f}"),
        ("Loss years", "loss_years", "{:d}"),
        ("Debt to equity", "debt_to_equity", "{:.2f}x"),
        ("Interest cover", "interest_cover", "{:.1f}x"),
        ("FCF conversion", "fcf_conversion", "{:.2f}"),
        ("Owner earnings (millions)", "owner_earnings", "{:,.0f}"),
        ("Share count growth", "share_count_cagr", "{:+.1%}"),
        ("Revenue CAGR, 3y", "revenue_cagr_3y", "{:+.1%}"),
        ("Earnings yield", "earnings_yield", "{:.1%}"),
        ("Owner earnings yield", "owner_earnings_yield", "{:.1%}"),
        ("Price to value", "price_to_value", "{:.2f}"),
    ]
    _score = pd.DataFrame(
        [
            {
                "measure": lab,
                "field": key,
                **{
                    c: ("n/a" if FIELDS[c][key] != FIELDS[c][key] else fmt.format(FIELDS[c][key]))
                    for c in COLOURS
                },
            }
            for lab, key, fmt in _rows
        ]
    )
    _flags = {
        c: raised_flags(
            FIELDS[c]["interest_cover"],
            FIELDS[c]["share_count_cagr"],
            FIELDS[c]["loss_years"],
            FIELDS[c]["fcf_conversion"],
            net_income_positive=FIELDS[c]["fcf_conversion"]
            == FIELDS[c]["fcf_conversion"],  # defined only when summed net income is positive
        )
        for c in COLOURS
    }
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-12"></a>
        ## 12. A worked comparison

        Everything together: the evidence the lens would read for each company, computed by the kernels above, and the flags whose
        numeric trigger it meets.
        """
            ),
            mo.ui.table(_score, selection=None, page_size=20),
            mo.md(
                "**Flags whose numeric trigger holds.** "
                + "; ".join(
                    f"{c}: " + (", ".join(f"`{f}`" for f in v) or "none") for c, v in _flags.items()
                )
                + "."
            ),
            mo.md(
                r"""
        **How to read it.** Steady Co: high, stable margins and returns on capital (a good-quality signature), a net-cash balance sheet
        with ample interest cover, profits that turn into cash, a shrinking share count and a price near the no-growth
        floor. Cyclical Co: thin and swinging margins, two loss years, interest cover well under the flag, new shares issued, and
        heavy capex that leaves little owner earnings. The model would be expected to lean positive on the first and
        negative on the second, but remember the lens never computes: it weighs these numbers and quotes them.
        Beside each, the sector ranks would show whether the *levels* are normal for their industries.
        """
            ),
        ]
    )
    return


@app.cell
def _(BaseModel, FUNDAMENTAL_FIELD_SOURCES, FUNDAMENTAL_PEER_FIELDS, mo, pd, sector_tbl):
    class Term(BaseModel):
        """One glossary row: a term, the result field(s) it is on, and how to read it."""

        term: str
        fields: list[str]  # `<ResultModel>.<field>` ids as they appear in the lens evidence
        plain: str
        formula: str
        watch: str

    GLOSSARY = [
        Term(
            term="Operating margin",
            fields=[
                "profitability.op_margin_mean",
                "profitability.op_margin_std",
                "capital_returns.op_margin_min",
            ],
            plain="Operating income per unit of revenue, with its spread and worst year.",
            formula="operating income / revenue",
            watch="Not comparable across industries; the floor shows pricing power.",
        ),
        Term(
            term="Return on equity (ROE)",
            fields=["profitability.roe_mean", "profitability.roe_min", "profitability.roe_std"],
            plain="Profit per unit of shareholder money.",
            formula="net income / common equity",
            watch="Inflated by debt; skipped when equity is tiny or negative.",
        ),
        Term(
            term="Net income CV",
            fields=["profitability.net_income_cv"],
            plain="How volatile profit is relative to its average.",
            formula="std(net income) / mean(net income)",
            watch="Null when the mean is not positive.",
        ),
        Term(
            term="Loss years",
            fields=["profitability.loss_years"],
            plain="Years in the window with a net loss.",
            formula="count(net income < 0)",
            watch="Flag `inconsistent_earnings` at 1 or more.",
        ),
        Term(
            term="Invested capital",
            fields=[],
            plain="All the money in the business, net of idle cash.",
            formula="total debt + equity - cash",
            watch="Zero or negative years are skipped.",
        ),
        Term(
            term="Pre-tax ROIC",
            fields=[
                "capital_returns.roic_pretax_mean",
                "capital_returns.roic_pretax_min",
                "capital_returns.roic_pretax_std",
            ],
            plain="Operating return on all invested capital; independent of funding mix.",
            formula="operating income / invested capital",
            watch="Null for banks and insurers.",
        ),
        Term(
            term="Incremental ROIC",
            fields=["capital_returns.incremental_roic_pretax"],
            plain="Return on the new capital added over ~5 (else 3) years.",
            formula="change in operating income / change in invested capital",
            watch="Null if capital grew under 10 %.",
        ),
        Term(
            term="Capex intensity",
            fields=["capital_returns.capex_to_revenue_mean", "capital_returns.capex_to_da_mean"],
            plain="Capital spending against sales and against the accounting charge for past spend.",
            formula="capex / revenue;  capex / D&A",
            watch="Above 1x D&A means growth capex.",
        ),
        Term(
            term="Debt to equity",
            fields=["balance_sheet.debt_to_equity"],
            plain="Borrowed funding against shareholder funding.",
            formula="total debt / common equity",
            watch="No flag: normal level depends on the industry.",
        ),
        Term(
            term="Interest cover",
            fields=["balance_sheet.interest_cover"],
            plain="How many times operating profit pays the year's interest.",
            formula="operating income / interest expense",
            watch="Flag `high_leverage` below 3x (EBIT basis).",
        ),
        Term(
            term="Net debt",
            fields=["balance_sheet.net_debt"],
            plain="Debt after setting cash against it; negative = net cash.",
            formula="total debt - cash",
            watch="Reporting currency.",
        ),
        Term(
            term="Free cash flow (FCF)",
            fields=["cash_generation.fcf"],
            plain="Cash left after capex.",
            formula="operating cash flow - capex",
            watch="Lumpy year to year.",
        ),
        Term(
            term="FCF conversion",
            fields=["cash_generation.fcf_conversion"],
            plain="Does profit turn into cash?",
            formula="sum(FCF) / sum(net income)",
            watch="Flag `low_cash_conversion` below 0.5 with positive earnings.",
        ),
        Term(
            term="Owner earnings",
            fields=["cash_generation.owner_earnings"],
            plain="Profit left for owners after maintenance reinvestment.",
            formula="NI + D&A - max(capex, D&A), 3-year median",
            watch="A proxy, not a reported number.",
        ),
        Term(
            term="Share count CAGR",
            fields=["cash_generation.share_count_cagr"],
            plain="Growth of diluted shares; positive = dilution.",
            formula="(shares_last / shares_first)^(1/y) - 1",
            watch="Flag `dilution` above 3 % a year.",
        ),
        Term(
            term="Revenue CAGR, 3y",
            fields=["fundamental_trend.revenue_cagr_3y"],
            plain="Compound annual sales growth over three years.",
            formula="(rev_last / rev_base)^(1/y) - 1",
            watch="Cyclical windows mislead.",
        ),
        Term(
            term="Market cap",
            fields=["valuation.market_cap"],
            plain="What the market values the equity at.",
            formula="price x shares x fx",
            watch="Reporting currency.",
        ),
        Term(
            term="Earnings yield / P/E",
            fields=["valuation.earnings_yield", "valuation.pe"],
            plain="Profit per unit paid; its inverse.",
            formula="net income / market cap;  market cap / net income",
            watch="Null on a stale period or near-zero profit.",
        ),
        Term(
            term="Owner earnings yield",
            fields=["valuation.owner_earnings_yield"],
            plain="Owner earnings per unit paid.",
            formula="owner earnings / market cap",
            watch="Context only; does not move the stance.",
        ),
        Term(
            term="Value range",
            fields=["valuation.value_low", "valuation.value_high"],
            plain="A no-growth floor: owner earnings capitalised at 10 % and 6 %.",
            formula="owner earnings / r",
            watch="Not validated; not a forecast.",
        ),
        Term(
            term="Price to value",
            fields=["valuation.price_to_value"],
            plain="Price against the middle of the band.",
            formula="market cap / mean(value_low, value_high)",
            watch="Context only.",
        ),
        Term(
            term="Percentile / quartile",
            fields=[f"{f}_rank" for f in FUNDAMENTAL_PEER_FIELDS],
            plain="Position among sector-and-region peers; 0 lowest, 1 highest; quartile 1 to 4.",
            formula="(r - 1) / (n - 1)",
            watch="A position, not a grade; falls back to the whole screen when peers are few.",
        ),
    ]
    _tbl = pd.DataFrame(
        [
            {
                "term": g.term,
                "in plain words": g.plain,
                "formula": g.formula,
                "fields": ", ".join(f"`{f}`" for f in g.fields) or "(helper)",
                "watch out": g.watch,
            }
            for g in GLOSSARY
        ]
    )
    mo.vstack(
        [
            mo.md(
                r"""
        <a id="sec-13"></a>
        ## 13. Glossary

        One row per term. The fields are the evidence ids the model cites (`input.field`). The full definitions, with
        sources and pitfalls, are the glossary entries in `alpha_nodes/glossary/`.
        """
            ),
            mo.ui.table(
                _tbl,
                selection=None,
                page_size=25,
                wrapped_columns=["in plain words", "formula", "fields", "watch out"],
            ),
            mo.md(
                "**Where each ranked field's level comes from**, and how to read its percentile (section 9):"
            ),
            mo.ui.table(sector_tbl, selection=None, page_size=10),
        ]
    )
    return GLOSSARY, Term


if __name__ == "__main__":
    app.run()
