# price_behaviour lens: momentum, trend, risk and their scoring

## 1. Header

- **Date:** 2026-12-08
- **Update (TASK-141, 2026-12-09):** this note describes the lens as researched on 2026-12-08, with the trend on the split-adjusted close. The `Trend` node and the price chart now use the total-return index (section 7 task 2 is done; the basis comparison is research/signal-lab-trend-total-return.md), and the glossary id `trend-close` is now `trend-tr-index`. The sections below are left as written.
- **Method:** the whole deterministic `price_behaviour` lens: 12-1 momentum, price vs the 200-day average plus its slope, realised volatility and maximum drawdown, scored with absolute linear thresholds and a weighted mean (no cross-sectional ranking in v1).
- **Glossary ids covered:** `momentum-12-1`, `moving-average`, `pct-above-ma`, `ma-slope`, `trend-close` (renamed `trend-tr-index` by TASK-141), `volatility`, `max-drawdown`, `drawdown-dates`, `total-return-index`, `price-window`.
- **Code:** `packages/alpha_nodes/src/alpha_nodes/lenses/price_behaviour.py`, `nodes/price_calcs.py`, `series.py`, `kernels/{returns,risk,rolling}.py`, `conventions.py`; scoring in `packages/lensgraph/src/lensgraph/deterministic.py`. Design: `documentation/design/finance/lenses.md`, "v1 lenses" -> "1. `price_behaviour`" and "Pinned conventions".
- **Use case (default):** a long-only personal account (UK share dealing), liquid listed equities across the ~24 countries the broker covers, no shorting, no leverage, retail costs. Findings that hold only for this use case are marked **use case:**.
- **Method's role:** the lens screens and assesses candidates in a panel; it is not a stand-alone strategy. It is also the stage-0 gate of the universe campaign (`lens_gate`, `reject_at_or_below: -1`, design/finance/universe.md, Universe campaign).
- **How this was researched, honestly:** no paper was read in full. Each source below was appraised from its publisher or RePEc/NBER listing, abstract and secondary summaries returned by web search, and I say so per source. The quick checks (section 3.4) are my own, on Ken French library data fetched on 2026-12-08 (series run to 2026-09 or 2026-10).

## 2. Spec as implemented

### 2.1 Shared conventions

| Item | Ours | Where |
|---|---|---|
| Window unit | bars (sessions), not calendar days; 1 month = 21, 1 year = 252, 3 years = 756; annualise with 252 for every venue | `conventions.py:6-7`, design/finance/lenses.md, price_behaviour Pinned conventions |
| Return basis | total-return index $TR_t = TR_{t-1}(\text{close}_t + \text{div}_t)/\text{close}_{t-1}$, dividend on the ex-date row; splits not applied (closes already split-adjusted) | `kernels/returns.py:25-39`, `series.py` `total_return` |
| Missing / short history | the field is None and its component is skipped; lens coverage does not drop yet (TASK-25) | design/finance/lenses.md, price_behaviour Pinned conventions; `deterministic.py` `assess` |
| Suspect bars | used, counted per window; the lens adds a `data_quality` warn flag | `price_behaviour.py` `assess`, `series.py` `window_info` |
| As-of cadence | any as-of date; nothing in the lens is tied to month-ends. Backtests are planned monthly (M9) | design/finance/evaluation.md, Evaluation |

### 2.2 Components

| Component | Definition as implemented | Params and where they came from | Scorer (value -> score) | Weight |
|---|---|---|---|---|
| momentum | $TR_{t-21}/TR_{t-252}-1$ on the last 253 bars; None under 253 | `lookback=252`, `skip=21`; "12-1" convention, no source cited (`price_calcs.py:72-73`, `returns.py:42-53`) | linear, -20% -> -1, +40% -> +1 (`price_behaviour.py:37`) | 1.0 |
| trend | close / SMA200 - 1, both on split-adjusted **price** (not TR); needs 219 bars | `ma_window=200` (`price_calcs.py:99`); "price, not TR, by convention" | linear, -10% -> -1, +10% -> +1 (`price_behaviour.py:45`) | 0.5 |
| trend_slope | 252 x OLS slope of $\ln$ SMA200 over its last 20 bars | `slope_window=20` (`price_calcs.py:100,112`); no source | linear, -0.20 -> -1, +0.20 -> +1 (`price_behaviour.py:53`) | 0.5 |
| volatility | sample std ($ddof=1$) of daily **log** TR returns over the last 252 returns, x $\sqrt{252}$; None under 63 returns | `window=252`, `min_returns=63` (`price_calcs.py:135-136`, `risk.py:12-25`) | linear, reversed: 15% -> +1, 45% -> -1 (`price_behaviour.py:60`) | 0.5 |
| drawdown | $\min_t(TR_t/\max_{s\le t}TR_s)-1$ over the last up to 756 bars of TR; None under 252 bars; 0 if it never fell | `window=756`, `min_bars=252` (`price_calcs.py:161-162`, `risk.py:36-39`) | linear, -60% -> -1, -15% -> +1 (`price_behaviour.py:67`) | 0.5 |

Combination: weighted mean of the present components' scores, then stance cut points (-0.6, -0.2, 0.2, 0.6) and conviction margins (0.1, 0.3) (`deterministic.py:80-81,160-167`). design/finance/lenses.md says thresholds and weights are "left to the builder ... The backtest is how they get calibrated"; none is sourced.

### 2.3 Against TA-Lib (`documentation/reference/ta-lib/`)

- **SMA:** matches `SMA` (unweighted mean of the last N); oracle-tested (`tests/test_talib_reference.py`). The reference's default period is 30; our 200 is a convention, not a TA-Lib value.
- **Slope:** `linreg_slope` matches `LINEARREG_SLOPE` (OLS against 0..n-1); oracle-tested. We apply it to $\ln$ SMA and annualise, which TA-Lib does not do.
- **Volatility:** TA-Lib `STDDEV` is population (divisor N, `ddof=0`); we use `ddof=1`, and the oracle test rescales by $\sqrt{n/(n-1)}$. TA-Lib's `STDDEV` takes a series and does not log, annualise or use total return; we do all three. Deliberate and documented.
- **Max drawdown:** TA-Lib has no drawdown function. The kernel is checked only by its own tests, not against a library.
- **Warm-up:** TA-Lib leaves leading NaNs for the first N-1 outputs; the rolling kernels copy that convention.

## 3. Evidence

### 3.1 Momentum (12-2 return, skipping the latest month)

**Concept.** Stocks that did well over roughly the past year tend to keep outperforming for a few months; those that did badly tend to keep lagging. It is a cross-sectional (relative) effect: winners against losers on the same date.

**Definition check (general).** The standard research signal is the return from month t-12 to t-2, skipping t-1. Ken French's library uses exactly this (files `6_Portfolios_ME_Prior_12_2`, `10_Portfolios_Prior_12_2`, and the momentum factor on prior months 2-12). Our $TR_{t-21}/TR_{t-252}$ is the same signal with bars for months, so "12-1" and "12-2" are two names for it. The skip exists because the one-month return reverses (Jegadeesh 1990), so including it blends in a reversal. Novy-Marx (2012) argues most of the effect comes from months 12 to 7, not the most recent six; this supports the 12-month lookback and is not a reason to change our definition. Our basis (total return) is the usual one in CRSP-based studies (my background knowledge; I did not read a source that states it).

**Key sources.**

| Source | What it shows | Appraised from | Tier |
|---|---|---|---|
| Jegadeesh & Titman (1993), J. Finance | Buying past 3-12 month winners and selling losers earned significant profits over 3-12 month holds; not explained by systematic risk. Sample 1965-89 in one listing, 1965-80 in another, so the sample is not confirmed. | RePEc listing, Wharton and UCLA summaries; not the paper | 1 |
| Jegadeesh (1990), J. Finance | One-month reversal: strongly negative first-order serial correlation in monthly returns; extreme-decile spread about 2.5% a month over 1934-87. | RePEc listing and a summary | 1 |
| Rouwenhorst (1998), J. Finance | Momentum in all 12 European countries, 1978-95, about 1% a month, in firms of all sizes but strongest in small ones; correlated with the US result. | CFA Institute digest | 1 |
| Fama & French (2012), JFE | Return momentum "everywhere except Japan"; spreads shrink with size. | RePEc abstract, CFA digest | 1 |
| Novy-Marx (2012), JFE | Momentum comes mainly from past performance 12 to 7 months back. | RePEc abstract and summaries | 1 |
| Daniel & Moskowitz (2016), JFE ("Momentum crashes") | Momentum has rare, persistent crashes, partly forecastable: they occur in market stress, after the market has fallen and when volatility is high, and fit past losers having option-like payoffs. | NBER working-paper abstract | 1 |
| Barroso & Santa-Clara (2015), JFE | Momentum risk varies over time; scaling by its own recent volatility roughly doubled the Sharpe ratio (0.53 to 0.97, 1927-2011, per a secondary summary). | RePEc listing, ETF.com summary | 1 |
| Hou, Xue & Zhang (2020), RFS | With NYSE breakpoints and value weights, 65% of 452 anomalies fail t > 1.96; the working paper keeps price momentum as significant but much smaller than originally reported. Microcaps drive the failures. | RePEc and NBER summaries; I did not retrieve the momentum figures | 1 |
| Jensen, Kelly & Pedersen (2023), J. Finance | 153 factors in 93 countries: most replicate and hold out of sample, grouped into 13 themes. | CBS listing, a summary; I did not retrieve a momentum-specific rate | 1 |
| Asness, Frazzini, Israel & Moskowitz, "Fact, Fiction, and Momentum Investing" (JPM, 2014) | Argues momentum is robust, significant among large caps and about half its premium is on the long side. | Search summaries only (AQR, conflict: a fund that sells momentum) | 3 |
| Novy-Marx & Velikov (2016), RFS | Anomalies with under 50% monthly one-sided turnover mostly keep significant net spreads; few higher-turnover ones do; a buy/hold band is the best cheap cost control. | NBER abstract; no momentum-specific figures retrieved | 1 |

**Trust (general):** the effect's existence is **high** (decades, many countries, survives replication projects, sensible mechanism). Its current size is **moderate**: see 3.4, the US and developed ex-US momentum factors have been flat since 2009.

### 3.2 Trend (price vs moving average) and the MA slope

**Concept.** Hold an asset while its price is above a long moving average, leave when below. Mostly evidenced as an absolute (time-series) rule on indices and asset classes.

| Source | What it shows | Appraised from | Tier |
|---|---|---|---|
| Brock, Lakonishok & LeBaron (1992), J. Finance | Moving-average and trading-range-break rules on the Dow, 1897-1986, give returns not consistent with four null models (random walk, AR(1), GARCH-M, EGARCH); sell-signal returns are negative. A blog summary says the best rule was a 50-day average; not verified. | RePEc listing, summaries | 1 |
| Faber (2007), J. Wealth Management | 10-month SMA timing rule on asset classes, in-sample on US stocks from 1900, out-of-sample on other classes since 1973; equity-like return with lower drawdown. | Secondary summaries only; SSRN page not fetched. Practitioner paper, author sells strategies. | 1 (practitioner journal) |
| Moskowitz, Ooi & Pedersen (2012), JFE ("Time series momentum") | The past 12-month excess return of each of 58 liquid futures predicts its next return; persists about a year, partly reverses later. | RePEc and SSRN listings, summary | 1 |
| Hurst, Ooi & Pedersen (2017), JPM | A trend strategy back to 1880 over 67 markets was profitable for 110 years, with drawdowns up to about 25%. | AQR listing, summary (AQR sells trend funds) | 3 |
| Han, Yang & Zhou (2013), JFQA | A moving-average timing rule applied to volatility-sorted stock portfolios (July 1963 to Dec 2009 per an earlier summary) earns abnormal returns, largest for high-volatility portfolios, not explained by CAPM or FF3. | RePEc abstract, CFA digest | 1 |
| Zhu & Zhou (2009), JFE | When returns are somewhat predictable, adding a moving-average rule to fixed-weight allocation adds value, and is robust to model uncertainty. | RePEc listing | 1 |
| Zakamulin (2015-16, SSRN working papers) | Out-of-sample MA rules do not beat a simple momentum rule over a long sample; MA timing outperformance deteriorated, with no significant outperformance after 1932 per one commentary. | SSRN listing and a commentary site (not evidence itself) | 2 |
| George & Hwang (2004), J. Finance | Nearness to the 52-week high predicts returns better than past return, and does not reverse in the long run. | RePEc listing and summaries | 1 |

**Reading.** The evidence supports "price above a long average" at index and asset-class level and as a stock-level screen when sorted by volatility. I found no tier 1-3 source that tests a 200-day price-over-SMA rule on single stocks across countries. The 200-day length is conventional (about Faber's 10 months), not an evidence-derived optimum. **Slope of the MA:** no source tests it. By construction, $\text{SMA}_t - \text{SMA}_{t-1} = (x_t - x_{t-200})/200$, so a 20-bar slope of the average is a smoothed 200-bar price change that includes the latest month. It is another momentum measure, not independent trend information (my derivation, not from a source).

**Trust:** trend at asset-class level **moderate to high**; the 200-day SMA on single stocks **moderate-low** (weakly sourced; heavily overlaps momentum).

### 3.3 Risk: realised volatility and maximum drawdown

**Definitions.** Realised volatility is the standard deviation of log returns annualised by $\sqrt{252}$ (Wikipedia, Volatility (finance); it notes sqrt-time scaling assumes a random walk, returns are fat-tailed, and it is backward looking). Maximum drawdown is the largest peak-to-valley decline of a level series as a share of the running peak (Wikipedia, Drawdown (economics), pseudocode DD = (peak - NAV)/peak; that article uses an expanding window from inception, we use a rolling 3 years). Both match our code; sample vs population $ddof$ is not specified by the sources, and TA-Lib differs (see 2.3). These tier-4 sources are for definitions only.

**Does low risk earn more (volatility)?**

| Source | What it shows | Appraised from | Tier |
|---|---|---|---|
| Ang, Hodrick, Xing & Zhang (2006), J. Finance | Stocks with high idiosyncratic volatility (vs FF3, using recent daily returns) earn low average returns; not explained by size, value, momentum or liquidity. | RePEc and NBER abstracts | 1 |
| Baker, Bradley & Wurgler (2011), FAJ | 1968-2008 low-volatility and low-beta portfolios combine high average returns with small drawdowns; attributed to benchmarking and demand for lottery-like stocks. | SSRN/RePEc listing, summaries | 1 |
| Moreira & Muir (2017), J. Finance | Scaling exposure by inverse of last month's realised variance gives large alphas for several factors including momentum; later work (Xu & Yan 2020) finds mixed evidence. | RePEc/NBER listing, summaries | 1 |

**Max drawdown as a predictor.** I found no tier 1-3 source that shows a stock's own trailing maximum drawdown predicting its returns. Related evidence points both ways: nearness to a 52-week high predicts higher returns (George & Hwang 2004), which fits penalising a stock far below its peak, but a 3-year maximum drawdown includes episodes that have since recovered; and De Bondt & Thaler (1985, J. Finance, a summary says 3-year losers beat 3-year winners over the next 3 years) and the French long-term reversal factor (3.4%/yr, t 2.4 over 1931-2026, below) point the other way for stocks with a bad 3-5 year record. Magdon-Ismail-type drawdown theory was not searched. Treat drawdown as a risk descriptor with no demonstrated return effect.

**Trust:** low volatility as a risk-adjusted anomaly **moderate** (see 3.4: the raw return gap is small); drawdown as a return predictor **low** (no direct evidence found; I did not search exhaustively).

### 3.4 Quick checks (my own, Ken French library, fetched 2026-12-08)

All US unless noted, gross of costs, monthly, Newey-West t-statistics from `factor_stats.py`. Split dates are my choice (publication of Jegadeesh-Titman, March 1993; post-crisis, January 2009). "BIG" is the large half of the 2x3 size sort; I did not check what share of market value it covers.

| Series | Full sample | 1927 to 1993-02 | 1993-03 to 2008-12 | 2009-01 to 2026-09 |
|---|---|---|---|---|
| Momentum factor (long-short), 1927-2026 | 7.41%/yr, t 4.69 | 8.75%, t 4.70 | 10.64%, t 2.84 | **-0.45%, t -0.11** (max drawdown in this period -56.4%; worst month 2009-04, -34.4%) |
| **Use case:** BIG HiPRIOR (long-only, large, past winners) minus market, 1927-2026 | 3.04%/yr, t 4.42 | 3.86%, t 4.46 | 3.25%, t 2.06 | **-0.22%, t -0.16** (worst month -7.8%, 2009-04) |
| BIG HiPRIOR minus BIG LoPRIOR | 5.95%, t 3.42 | 7.47%, t 3.54 | 8.14%, t 1.96 | -1.67%, t -0.39 |
| BIG LoPRIOR minus market (the leg a long-only account only avoids) | -2.91%, t -2.44 | -3.60%, t -2.53 | -4.88%, t -1.66 | +1.44%, t 0.47 |
| Developed ex-US momentum (WML), 1990-11 to 2026-10 | 6.41%, t 2.75 | n/a | 10.10%, t 3.05 (to 2008) | 2.64%, t 0.82 |
| Short-term reversal factor | 7.65%, t 5.93 | 10.48%, t 6.38 | 4.29%, t 1.41 | 0.11%, t 0.05 |
| Long-term reversal factor (includes small stocks) | 3.39%, t 2.39 | 4.36%, t 2.27 (from 1931) | 4.50%, t 2.01 | -1.00%, t -0.35 |
| Variance sorts, value-weighted (all sizes), 1963-07 to 2026-09: lowest-variance quintile vs highest, excess over T-bill | 6.99%/yr at 12.2% vol vs 5.73% at 28.5% vol (Sharpe 0.58 vs 0.20) | | from 2000: 8.07% at 12.0% vol vs 7.08% at 32.3% vol | |

What these show, and what they do not:

- Momentum in the long-only large-stock leg is real over the long run, and about half of the long-short spread sits on each side (3.0% above market from winners, 2.9% below market for losers). **use case:** a long-only account captures the winners half, which is the half this lens can reward, and the losers half only as avoidance.
- Since 2009 the US momentum factor and the large-cap long-only winners leg earn roughly nothing over about 17 years. Developed ex-US is positive but not distinguishable from zero (t 0.82). With ~17 years at ~16% volatility a true 6%/yr premium would have an expected t of only about 1.6 (my arithmetic), so this is consistent with both decay and noise. It does not show the effect is gone. It does mean the largest-weighted component has had no recent payoff in these series.
- The 1993 split shows no decay in the first 16 years after publication (the 10.6%/yr is higher than before), so a McLean-Pontiff-style decay is not visible until after 2008. It is a single dated split; do not over-read it.
- Low variance earns about the same raw return with less than half the risk, i.e. the evidence is for a better Sharpe ratio, not a higher return. The long-short low-minus-high-variance series itself has a near-zero return (1.26%/yr, t 0.41), with large drawdowns.
- **Couldn't check:** single-stock 200-day rule performance (no free stock-level data in the toolkit); momentum for the broker's non-US countries individually (only the developed ex-US aggregate); costs; absolute vs ranked scoring (the library has no absolute-threshold series); max drawdown as a predictor.

## 4. Ours vs evidence

Severity: **wrong**, **weak**, **unguarded**, **ok**. No item is **wrong**.

| Aspect | Ours | Evidence | Gap | Severity |
|---|---|---|---|---|
| Momentum definition and skip | return from 252 to 21 bars ago | prior 12-2 months, skipping the latest month because of one-month reversal | none | ok |
| Return basis (momentum, vol, drawdown) | total-return index, dividends on ex-date | studies use total returns (background knowledge) | none | ok |
| Absolute vs relative scoring of momentum | fixed band: -20% scores -1, +40% scores +1 | the evidence is cross-sectional (winners vs losers on one date); absolute evidence is time-series momentum on excess return over cash, mostly diversified futures and indices | in a strong market nearly every stock scores positive and the lens becomes a market-direction reading; a weak market the reverse. Excess-over-cash is not used | weak |
| Momentum and trend thresholds and weights | lo/hi bands and weights 1.0/0.5/0.5/0.5/0.5 unsourced; "backtest will calibrate" | no source for any value | uncalibrated defaults sit under every stance | weak |
| Double counting | momentum 1.0 + trend 0.5 + slope 0.5 = 2.0 of 3.0 total weight on three functions of one price path; the slope is a 200-bar price change including the latest month | MA rule and momentum are two forms of the same evidence | two-thirds of the verdict is one factor, and the recent month the momentum skip excludes re-enters through the slope | weak |
| Trend basis | SMA200 on split-adjusted **price**, "by convention" | Faber and Brock et al. work on index price levels, where dividends are small; for stocks the TA-Lib reference does not say. Other components use TR | payers drift down by their yield in price: back-of-envelope, a 4% yield biases close/SMA200 by about -1.6% (on a +/-10% scale) and the slope by -0.04 (on +/-0.20). Not a contradiction of the evidence, an inconsistency inside the lens | weak |
| 200-bar length and 20-bar slope window | conventional / unsourced | Faber 10 months (about 210 bars); no stock-level optimum; slope window has no source | defensible, not evidence-backed | weak |
| Momentum crash regime | none | crashes follow market declines and high volatility (Daniel-Moskowitz); risk-managing helps (Barroso-Santa-Clara) | no flag. **use case:** long-only lowers exposure (crashes come from the loser leg's rebound per the abstract), but the winners leg still lagged badly (-7.8% vs market in 2009-04) | unguarded |
| Recent payoff of momentum | weight 1.0 (largest) | US and developed ex-US momentum flat since 2009 (section 3.4) | the biggest weight rests on an effect whose latest 17 years are statistically indistinguishable from zero and from its earlier size. No source gives a reason to drop it | weak |
| International coverage | same thresholds and band for every market | momentum everywhere except Japan (Fama-French 2012); spreads vary by region | **use case:** for 24 broker countries, Japan-listed names get a momentum score the evidence does not support, and volatility bands tuned on one market misgrade others | unguarded |
| Volatility definition | sample std of log TR returns x sqrt(252), 252 returns, min 63 | same as the reference definition; evidence uses idiosyncratic volatility on about one month of daily data (AHXZ) or total variance sorts | window is longer and total, not idiosyncratic; defensible. The check in 3.4 uses total variance and shows the direction | ok |
| Volatility direction (lower is better) | penalty | low vol: similar raw return at lower risk (3.4); moderate evidence | the lens treats volatility as "bad" in absolute terms; the evidence is a better Sharpe ratio, not a higher return. Bands 15%-45% are unsourced and not market-specific | weak |
| Max drawdown as a score | penalty, -15% best to -60% worst | no tier 1-3 evidence that it predicts returns; long-term reversal points the other way for 3-year losers | an uncertified component; justified only as a risk descriptor | weak |
| Drawdown window | up to 756 bars, minimum 252 | maximum drawdown never falls as the window grows | a stock with 252-755 bars is scored on a shorter, therefore less demanding, window against the same bands; `price_window.bars` is reported but not used in scoring | unguarded |
| Coverage rule | missing components are skipped and weights renormalised | not a research matter | a young stock may be judged on risk alone; already tracked as TASK-25 | ok (known) |
| Costs and turnover (**use case:**) | the lens is a snapshot, no turnover model | momentum is a higher-turnover anomaly; Novy-Marx-Velikov find few high-turnover anomalies keep net spreads without cost mitigation; I retrieved no momentum-specific net figure | the lens as a screen is fine; any strategy built directly on its stance changes needs a buy/hold band and retail costs | unguarded |
| Gate role (**use case:**) | `lens_gate` drops stance <= -1 at stage 0 | losers underperform the market by about 2.9%/yr long-run (3.4) but not since 2009; value and momentum are known to be negatively related (Asness, Moskowitz & Pedersen 2013, J. Finance; not fetched) | the gate will tend to reject deep-value names before `quality_value` sees them; that is a design choice with historical support, not a flaw | ok |

## 5. Verdict

**General.** The lens uses standard definitions: its momentum is the standard 12-2 signal, its SMA and regression slope match TA-Lib, its volatility and drawdown match the reference definitions, and no component contradicts the evidence. The effects behind the inputs are real but unequal: momentum is well established over the long run (trust high; size currently moderate), long-window trend is established mainly at index level (moderate), low volatility is a Sharpe-ratio effect more than a return effect (moderate), and drawdown has no demonstrated return effect (low). The weakness is not in the inputs but in how they are combined: three of five components restate one signal, thresholds are uncalibrated, and the scoring is absolute where the strongest evidence is relative.

**use case:** for a long-only account in liquid names across the broker's countries, the lens is sound as a context and risk screen and as a veto on names in a persistent downtrend, which has historical support (the avoided leg underperformed by about 2.9%/yr to 2008). It should not be read as a return forecast: the long-only large-cap winners leg has earned about nothing over the market since 2009, the non-US evidence has a Japan exception, costs matter if anyone trades on its stance changes, and the fixed bands treat every market alike.

**As one lens input.** Reasonable, because the lens never claims to be a strategy and the claims it makes are templated and cited. Two cautions for the panel: its stance leans two-thirds on one factor (so agreement with a value or quality lens is less informative than it looks), and a negative stance on a stock in market-wide stress partly says "the market fell".

**What a proper backtest needs** (M9): point-in-time constituents (survivorship-free), monthly formation with a skip, ranked and absolute versions side by side, each component's rank IC alone, subsamples (pre-2009, post-2009, ex-US, Japan), and net-of-cost results with a buy/hold band.

## 6. Glossary changes

Upgraded to `verified` (the definition and convention are standard and sourced; `verified` says nothing about whether the signal works):

- `momentum-12-1`: prior 12-2 definition confirmed by the Ken French library and the original paper; added the 12-2 equivalence to the text.
- `moving-average`: SMA definition confirmed by the TA-Lib reference; 200 bars is the conventional length (Faber's 10-month rule appraised from summaries).
- `volatility`: reference definition (log returns, sqrt of 252) and the TA-Lib `STDDEV` $ddof$ difference; added the TA-Lib difference to the text.
- `max-drawdown`, `drawdown-dates`: peak-to-valley as a share of the running peak (tier-4 definition). The tie-break and rolling-window choice are ours.

Left as `draft`, with reasons:

- `pct-above-ma`: sources confirm the sign rule (price above or below its average) but not close/SMA - 1 as a scaled score, and the basis is price rather than total return.
- `ma-slope`: the regression kernel matches TA-Lib, but the annualised log slope of an SMA over 20 bars has no source; by the identity in 3.2 it is a smoothed 200-bar price change.
- `trend-close`: no source for the term; it is a plain latest close, and the price-vs-TR basis question (section 4) is open.
- `total-return-index`: dividends reinvested at the ex-date close is the usual construction, but I read no source that states or tests it; the basis is also unresolved for the trend inputs.
- `price-window`: internal bookkeeping with no external definition.

## 7. Proposed tasks (not created; to be confirmed before drafting in Backlog)

1. **Backtest calibration of thresholds, weights and component value.** Report rank IC and decile spreads for each component alone and combined, ranked vs absolute, pre/post-2009, ex-US and Japan, with a buy/hold band and retail costs. Files: the M9 evaluation module, then `lenses/price_behaviour.py` params. Addresses: absolute scoring, uncalibrated defaults, double counting, recent decay, cost.
2. **Consistent basis for the trend inputs.** Compute `pct_above_ma` and `ma_slope` on the total-return index (or document why price), and update `nodes/price_calcs.py` `Trend`, glossary `moving-average`, `trend-close`, `pct-above-ma`, `ma-slope`, and design/finance/lenses.md Pinned conventions. Addresses: the dividend bias.
3. **Reduce the redundancy between momentum, trend and slope.** Evaluate dropping `trend_slope` or replacing it with proximity to the 52-week high (George and Hwang), and re-balance weights from task 1. Files: `lenses/price_behaviour.py`, `nodes/price_calcs.py`, `metrics.py`.
4. **Momentum-crash and market-state flag.** A warn flag when the benchmark has fallen over the prior 24 months and volatility is high, so a positive momentum stance carries lower conviction in rebound regimes. Needs a benchmark input; files: new calc node, `lenses/price_behaviour.py`, design/finance/lenses.md. Lower priority.
5. **Comparable drawdown window.** Require the full 756 bars (or pass `price_window.bars` into scoring or a conviction penalty) so short histories are not scored on an easier basis. Files: `nodes/price_calcs.py` `Drawdown`, `lenses/price_behaviour.py`.
6. **Market-aware bands and a Japan caveat.** Per-market (or per-country) volatility and drawdown bands from the candidate's country, and a data-limit note for momentum on Japan-listed names. Files: `lenses/price_behaviour.py`, `listing-profile` use, design/finance/lenses.md.
7. **Source the remaining draft entries** (`pct-above-ma`, `ma-slope`, `trend-close`, `total-return-index`, `price-window`) after task 2 settles the basis.

## 8. Sources

Tier 1 (peer-reviewed or NBER), all appraised from listings, abstracts and summaries, not read in full:

- Jegadeesh, N. and Titman, S. (1993), Returns to Buying Winners and Selling Losers: Implications for Stock Market Efficiency, Journal of Finance 48(1), 65-91. https://econpapers.repec.org/RePEc:bla:jfinan:v:48:y:1993:i:1:p:65-91
- Jegadeesh, N. (1990), Evidence of Predictable Behavior of Security Returns, Journal of Finance 45(3), 881-898. https://econpapers.repec.org/RePEc:bla:jfinan:v:45:y:1990:i:3:p:881-98
- Rouwenhorst, K. G. (1998), International Momentum Strategies, Journal of Finance 53(1), 267-284. https://rpc.cfainstitute.org/research/cfa-digest/1998/08/international-momentum-strategies-digest-summary
- Fama, E. F. and French, K. R. (2012), Size, value, and momentum in international stock returns, Journal of Financial Economics 105(3), 457-472. https://econpapers.repec.org/RePEc:eee:jfinec:v:105:y:2012:i:3:p:457-472
- Novy-Marx, R. (2012), Is momentum really momentum?, Journal of Financial Economics 103(3), 429-453. https://econpapers.repec.org/RePEc:eee:jfinec:v:103:y:2012:i:3:p:429-453
- Daniel, K. and Moskowitz, T. J. (2016), Momentum crashes, Journal of Financial Economics 122(2), 221-247 (NBER w20439 abstract read). https://www.nber.org/papers/w20439
- Barroso, P. and Santa-Clara, P. (2015), Momentum has its moments, Journal of Financial Economics 116(1), 111-120. https://econpapers.repec.org/RePEc:eee:jfinec:v:116:y:2015:i:1:p:111-120
- Hou, K., Xue, C. and Zhang, L. (2020), Replicating Anomalies, Review of Financial Studies 33(5), 2019-2133. https://econpapers.repec.org/RePEc:oup:rfinst:v:33:y:2020:i:5:p:2019-2133.
- Jensen, T. I., Kelly, B. and Pedersen, L. H. (2023), Is There a Replication Crisis in Finance?, Journal of Finance 78(5), 2465-2518. https://www.nber.org/papers/w28432
- Novy-Marx, R. and Velikov, M. (2016), A Taxonomy of Anomalies and Their Trading Costs, Review of Financial Studies 29(1), 104-147. https://www.nber.org/papers/w20721
- Brock, W., Lakonishok, J. and LeBaron, B. (1992), Simple Technical Trading Rules and the Stochastic Properties of Stock Returns, Journal of Finance 47(5), 1731-1764. https://econpapers.repec.org/RePEc:bla:jfinan:v:47:y:1992:i:5:p:1731-64
- Moskowitz, T. J., Ooi, Y. H. and Pedersen, L. H. (2012), Time series momentum, Journal of Financial Economics 104(2), 228-250. https://econpapers.repec.org/RePEc:eee:jfinec:v:104:y:2012:i:2:p:228-250
- Han, Y., Yang, K. and Zhou, G. (2013), A New Anomaly: The Cross-Sectional Profitability of Technical Analysis, Journal of Financial and Quantitative Analysis 48(5), 1433-1461. https://econpapers.repec.org/RePEc:cup:jfinqa:v:48:y:2013:i:05:p:1433-1461_00
- Zhu, Y. and Zhou, G. (2009), Technical analysis: An asset allocation perspective on the use of moving averages, Journal of Financial Economics 92(3), 519-544. https://econpapers.repec.org/RePEc:eee:jfinec:v:92:y:2009:i:3:p:519-544
- George, T. J. and Hwang, C.-Y. (2004), The 52-Week High and Momentum Investing, Journal of Finance 59(5), 2145-2176. https://academicnewsletter.sufe.edu.cn/info/361244
- De Bondt, W. F. M. and Thaler, R. (1985), Does the Stock Market Overreact?, Journal of Finance 40(3), 793-805 (a secondary summary supplied the 3-year result). https://www.nber.org/papers/w2533.pdf
- Ang, A., Hodrick, R. J., Xing, Y. and Zhang, X. (2006), The Cross-Section of Volatility and Expected Returns, Journal of Finance 61(1), 259-299. https://www.nber.org/papers/w10852
- Baker, M., Bradley, B. and Wurgler, J. (2011), Benchmarks as Limits to Arbitrage: Understanding the Low-Volatility Anomaly, Financial Analysts Journal 67(1), 40-54. https://papers.ssrn.com/abstract=1745108
- Moreira, A. and Muir, T. (2017), Volatility-Managed Portfolios, Journal of Finance 72(4), 1611-1644. https://www.nber.org/papers/w22208
- Asness, C. S., Moskowitz, T. J. and Pedersen, L. H. (2013), Value and Momentum Everywhere, Journal of Finance 68(3), 929-985. Not fetched; cited from background knowledge for one qualitative point only.

Tier 1 practitioner and tier 3 (conflict: authors or firms sell the strategies):

- Faber, M. T. (2007), A Quantitative Approach to Tactical Asset Allocation, Journal of Wealth Management, Spring 2007. https://papers.ssrn.com/abstract=962461 (SSRN page not fetched; appraised from secondary summaries)
- Asness, C., Frazzini, A., Israel, R. and Moskowitz, T. (2014), Fact, Fiction, and Momentum Investing, Journal of Portfolio Management (40th anniversary issue). https://www.aqr.com/insights/research/journal-article/fact-fiction-and-momentum-investing (search summaries only)
- Hurst, B., Ooi, Y. H. and Pedersen, L. H. (2017), A Century of Evidence on Trend-Following Investing, Journal of Portfolio Management, Fall 2017. https://www.aqr.com/insights/research/journal-article/a-century-of-evidence-on-trend-following-investing (search summary only)

Tier 2 (unrefereed): Zakamulin, V., Market Timing with Moving Averages and related SSRN working papers, 2015-16. https://papers.ssrn.com/abstract=2677212 (listing only; a commentary site was used for the 1932 point and is not evidence).

Tier 4 (definitions only): Wikipedia, Volatility (finance), https://en.wikipedia.org/wiki/Volatility_(finance); Wikipedia, Drawdown (economics), https://en.wikipedia.org/wiki/Drawdown_(economics). Investopedia could not be fetched.

Reference data and tools: Ken French Data Library (momentum factor, 2x3 size-prior-return portfolios, short- and long-term reversal factors, developed momentum factor, variance-sorted portfolios, Fama-French 3 factors for the market and risk-free series), fetched with the `quant-research` scripts; TA-Lib per-function docs in `documentation/reference/ta-lib/functions/` (`sma.md`, `stddev.md`, `linearreg_slope.md`).
