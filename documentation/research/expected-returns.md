# Expected returns for M13: from deterministic signal scores to mu

## 1. Header

- **Date:** 2026-12-12.
- **Question:** how should a long-only optimiser turn our deterministic signal scores into expected-return inputs (mu)? Covers the score-to-alpha rule (which volatility), estimation error and shrinkage, parametric and score-weighted alternatives that skip mu, time variation (momentum crashes, volatility management), costs inside the objective, and, as a core question after the user's scope note, **combining several deterministic signals** (momentum now; value and quality from the fundamental peer ranks later).
- **Scope:** long-only equities, GB first (about 270 names, 15 to 30 held), monthly hand rebalance with a few days' delay, flat per-trade fee plus 50 bps stamp duty on buys, free survivorship-biased data. Momentum is a **worked example**, not the design: the recommended step takes N deterministic scores and per-signal evidence. Out of scope: any AI output as a number (hard rule), volatility as a return signal (user ruling 2026-12-08), tax, other markets.
- **How the evidence was read.** Every claim carries a mark:
  - **[FT]** full text read (the version named in section 12);
  - **[FT-skim]** full text obtained, only the sections named were read;
  - **[ABS]** abstract, publisher page or search summary only;
  - **[SEC]** a secondary source describing the paper;
  - **[REPO]** a number or rule from this repository, cited by file;
  - **[OURS]** our own computation (small numpy checks, reproducible from `spikes/m13-portfolio/`).
- **Zotero "finance" collection** was checked first (589 items, mostly non-finance). Two relevant PDFs were read in full: Asness, Moskowitz and Pedersen (value and momentum, SSRN working paper of June 2012) and Novy-Marx and Velikov (2016, RFS). The rest of the topic list is not in it.
- **Prior notes used and not repeated:** `portfolio-optimisation-methods.md` (Black-Litterman, robust risk, CVaR, cross-validation; mostly abstract-level), `library-evaluation-portfolio.md` (the spike this note reads), `price-behaviour.md` (momentum evidence), `signal-lab-momentum.md` and `signal-lab-gb-costs.md` (our IC and band results). Their sources keep their original marks.

## 2. Verdict

### 2.1 Recommended mu construction (signal-agnostic)

For each formation date `t`, for each name `i`, with `K` deterministic signals (momentum first):

1. **Score.** `z_k,i = (pct_k,i - 0.5) * sqrt(12)`, where `pct_k,i` is the peer percentile of signal `k` among the eligible names (the lab's `peer_percentile`, M10 rule). A missing score is 0 (neutral), never filled by a model. Unit variance, bounded, the same rank basis as our rank IC.
2. **Blend (a multi-signal mu with visible contributions, not one opaque composite).** `s_i = sum_k b_k z_k,i`. Coefficients `b_k = IC_eff,k` (the shrunk, horizon-averaged IC of section 4) when signals are close to uncorrelated; in general solve `R b = IC_eff` (regression coefficients on standardised scores, `R` the time-averaged cross-sectional correlation of the scores, our derivation) and then **shrink `b` towards equal weights over the admitted signals** with a mixing weight `delta` that falls as measured history grows (section 5). Signs are fixed in advance per signal; a signal never enters with a negative sign because of one estimate.
3. **Scale.** `mu_i = D_t * s_i`, with `D_t` **one cross-sectional dispersion of raw 1-month returns per date** (the spike's mean over 12 non-overlapping 21-session windows). This is Grinold's rule with the dispersion reading of "volatility"; see 2.3 for the ruling asked.
4. **Optimise.** Long-only mean-variance with Ledoit-Wolf covariance, cap, name limit and an asymmetric L1 cost term (60 bps buys, 10 bps sells plus the flat fee as a minimum trade). `lambda` is set by a risk or names target, never by tuning mu (scaling is irrelevant up to `lambda`, section 3.4).

**What is ours to estimate:** `IC_eff,k` (with its standard error), `R`, `D_t`, the horizon profile per signal, `delta`, and `lambda`. Everything else is an input from deterministic nodes. All of it is walk-forward (only data before `t`); the spike used the whole-sample IC, which is in-sample [REPO: library-evaluation-portfolio.md 5.4].

### 2.2 Alternatives, ranked (for the M13 backtest, all behind one interface)

| Rank | Policy | Why this place | Evidence strength |
|---|---|---|---|
| 1 | Blended score, Grinold mu with dispersion, shrunk IC, long-only mean-variance with costs | Reuses the covariance, caps and cost terms already specified; makes the IC and cost trade-off explicit; the only option that prices diversification (a risk model) | Reasoning plus our in-sample spike. **No source read compares it with simpler weighting on a weak long-only signal out of sample.** |
| 2 | Parametric policy: `w = benchmark + theta'z / N`, truncated at zero and renormalised (Brandt, Santa-Clara, Valkanov) | No covariance or mu step; `theta` is the one number to estimate and has a mean-variance formula (section 6) | Full text of the 2004 working paper [FT]: out-of-sample split-sample results exist, but against no mean-variance comparator |
| 3 | Rank or score-weighted tilt (`w_i` proportional to a truncated rank score) | Simple, robust to outliers, cheap to explain | Asness et al. use rank weights [FT]; long-short, no cost study |
| 4 | Equal-weight top-N with a buy/hold band | The cheapest baseline; the spike's portfolio (b) | Novy-Marx and Velikov [FT] for the band; our own lab says the band does not help in GB [REPO: signal-lab-gb-costs.md] |

Ranks 2 to 4 need no mu. The honest reading: the ranking of 1 above 2 to 4 rests on reasoning and the spike (portfolio (c) Sharpe 1.29 against 1.10 for equal-weight top 20, in sample and survivorship-biased [REPO: library-evaluation-portfolio.md 5.2]). M13 should run all four walk-forward before 1 is final (section 10).

### 2.3 Open rulings for the user

| # | Ruling | Recommendation |
|---|---|---|
| R1 | **Which volatility in Grinold's rule: each stock's own residual volatility, or one cross-sectional dispersion?** | **Dispersion** (one number per date). Our IC is a rank IC on raw returns, which is the quantity that pairs with a raw-return dispersion [FT: Qian and Hua]. Own-volatility scaling raised the mean own volatility of the held names by about a third at matched name counts (31 to 33 % at 35 names, section 3.2) in a GB check [OURS]: it carries a volatility bet into mu, against the 2026-12-08 ruling. Own volatility belongs in the covariance only. |
| R2 | Which IC feeds mu: whole sample (0.0396), post-2009 (0.0249), or a haircut? | The **recent, walk-forward estimate**, with the McLean-Pontiff range as a stress case (0.0396 x 0.42 = 0.0166). Section 4. Scale matters only through costs and relative signal weights. |
| R3 | May a signal without a measurable IC (value, quality from free, short, not point-in-time fundamentals) enter mu? | **Not on its own estimate.** Admit it only with a ruled prior IC (stated, labelled `prior`, capped total weight) or after TASK-180-style validation; never from an AI lens. Section 5. |
| R4 | Blend rule | Equal weight over admitted signals as the shrinkage target, IC-proportional as the data-driven end, `delta` by months of history. Section 5. |
| R5 | `lambda` definition | A names or risk target (as the spike did: names held), not a free tuning knob. |
| R6 | Market state | **Not in mu.** A separate, optional exposure overlay (cash share or `lambda` scaling) decided later; section 7. |
| R7 | Cost handling | Penalty in the objective, asymmetric by side, plus a minimum trade; test a buy/hold band as an arm, since the lab and the literature disagree. Section 8. |

## 3. Question 1: score to alpha

### 3.1 The rule and its source

- **Grinold's rule: alpha = IC x volatility x score.** The original is Grinold (1994, JPM 20(4), 9-16) and Grinold and Kahn, *Active Portfolio Management*. **Neither was available to read** [ABS: titles and DOI only]. What I read is: (a) a one-page CFA Institute technical appendix that gives the matrix form `mu = IC * Lambda * S`, with `Lambda` the diagonal of the assets' **benchmark residual risks** [FT, one page, tier 3]; (b) an MSCI Barra case study that states the rule with "Volatility_i: residual volatility of asset i", defines residual risk as the standard deviation of the CAPM residual, calls an IC of 0.05 "good" and 0.10 "very good", and sets missing scores to zero [FT, practitioner, tier 3]. So the rule as practised uses **each stock's own residual volatility**, which is the reading the user has to rule on.
- **Algebra of the own-volatility form (our derivation from the appendix, [OURS]).** With a covariance `Omega = Lambda Pi Lambda` (own volatilities times a correlation matrix) and `mu = IC Lambda S`, the unconstrained, active-risk-scaled solution is `w proportional to Omega^-1 mu = IC Lambda^-1 Pi^-1 S`: the weight is score per unit of volatility, so in the dollar-neutral, benchmark-relative setting the own-volatility factor in mu cancels most of the volatility in the weights. With a single dispersion `D` instead, `w` is proportional to `Lambda^-1 Pi^-1 Lambda^-1 S`, which divides by volatility twice.
- **That derivation does not carry over to our book** (long-only, fully invested, capped): there is no short side to use the negative scores, and positive-score high-volatility names have the largest mu. The check below shows the effect.

### 3.2 Own volatility against dispersion: the check

Check [OURS], `spikes/m13-portfolio/vol_scale_check.py`, GB lab panel (survivorship-biased), 41 formation dates (every 6th month-end of the spike window), median 267 names, Ledoit-Wolf on 252 daily returns scaled to months, cap 10 %, long-only, budget 1, IC 0.0396. No returns are used, only the construction. `own` = `IC * sigma_i * z_i` with total volatility; residual volatility (CAPM against the equal-weight mean) gives the same picture. "Mean own vol" is the weight-averaged monthly volatility of the held names (not the portfolio's volatility).

| Variant | lambda 1: names held | mean own vol (monthly) | lambda 4: names held | mean own vol (monthly) |
|---|---|---|---|---|
| dispersion `D` (spike) | 23.9 | 0.0946 | 35.7 | 0.0793 |
| own total vol | 17.9 | 0.1526 | 35.2 | 0.1056 |
| own residual vol | 17.6 | 0.1514 | 34.9 | 0.1048 |
| own vol, normalised to the same average scale | 18.2 | 0.1509 | 35.7 | 0.1039 |

Reference points: the universe's mean own volatility is 0.0996; equal-weight top 25 by momentum is 0.1215. The mean cross-sectional Spearman correlation between the momentum percentile and own volatility is -0.116 (residual: -0.078), so this is **not** momentum winners being volatile on average; it is the shape of mu. At matched name counts (lambda 4, about 35 names) own-volatility mu holds names about 31 to 33 % more volatile than the dispersion version, and a slightly higher average momentum percentile (0.89 against 0.88). At lambda 1 the own-volatility book is also more concentrated (18 against 24 names).

**Reading.**
- Own-volatility scaling in a long-only book **does smuggle a volatility bet into mu**: expected return rises with risk by construction, and the optimiser, which pays for risk only through `lambda`, takes some of it. The evidence the repo holds says volatility earns about no extra raw return (the low-minus-high spread is about zero, `price-behaviour.md` 3.3 and 3.4 [REPO]), so this is risk bought without a return reason. That is the thing the 2026-12-08 ruling forbids in mu.
- **The theory supports dispersion for our IC.** Qian and Hua (JOIM 2004) [FT] call Grinold's 1994 assumption (individual-security alphas of the form volatility x IC x score) "questionable in reality", and use a descriptive identity instead: single-period excess return = IC x (dispersion of **risk-adjusted** returns) x (dispersion of forecasts). Their dispersion is of returns divided by each stock's risk-model volatility. So own volatility enters only if the IC is defined against `r_i / sigma_i`. Our lab's IC is a rank IC on raw forward returns [REPO: evaluation.md, Rank IC], which pairs with a raw-return dispersion. If the user prefers the textbook form, the matching change is to measure the IC against volatility-scaled returns in the lab; that is a different, untested signal quality.
- Caveats: one market, one signal, survivorship-biased panel, no realised returns used. The size of the tilt depends on `lambda`; its direction did not change in any variant run.

### 3.3 Z-score, percentile or rank input

- **Our IC is a Spearman rank IC** on peer percentiles [REPO: evaluation.md]. The matching input is the percentile mapped to a unit-variance uniform score `(pct - 0.5) sqrt(12)` (range +-1.73), as the spike used. It cannot be driven by outliers and no winsorisation is needed.
- **Raw z-scores** (cross-sectionally standardised raw momentum) are what Brandt, Santa-Clara and Valkanov use: standardised to zero mean and unit standard deviation each date so the cross-sectional distribution is stationary and weights sum to one [FT, 2004 WP]. They carry outlier risk the rank form does not.
- **Rank weights** are used by Asness, Moskowitz and Pedersen: "using ranks of the signals as portfolio weights helps mitigate the influence of outliers, but portfolios constructed using the raw signals are similar and generate slightly better performance" [FT]. So the choice is second-order for performance.
- **Normal scores** (inverse-normal of the percentile) have fatter tails (a 99th-percentile name gets 2.33 against 1.70 under the uniform map [OURS]); with a 10 % cap and 15 to 30 names, the top tail is where the portfolio lives. No source tests the shape. Recommendation: uniform scores, flagged as our choice; the shape is a one-line change behind the interface.
- **Rank IC against Pearson mapping.** `mu = IC x D x z` assumes next-month returns are linear in the score with standard deviation `D`. A rank IC and a raw-return dispersion are not the same object when returns are fat-tailed; the product is an approximation. Using the mean over 12 monthly windows for `D` (the spike) is a robust choice; a median or MAD-based dispersion is a likely improvement, untested here.

### 3.4 Is scaling irrelevant up to lambda?

- **Exactly, for the pure problem.** Maximising `c mu'w - lambda w'Sigma w` over a fixed feasible set (long-only, budget, cap) is `c` times maximising `mu'w - (lambda/c) w'Sigma w`. The weights depend on `mu` and `lambda` only through `lambda/c` [OURS, algebra]. A shrunk or haircut IC is therefore a change of `lambda`, and the spike's sensitivity runs (scaling mu by `k` is `lambda/k`) already show it [REPO: library-evaluation-portfolio.md 5.2].
- **Not for terms that live in return units.** (i) A turnover or fee penalty is in return units, so the mu scale sets how much turnover is worth. In the spike with a 35 bps penalty Sharpe was 1.20 / 1.21 / 1.42 at lambda 0.25 / 1 / 4, against 1.27 / 1.29 / 1.30 without it [REPO]. (ii) The two-pass name selection depends on the ordering of weights, which changes with `lambda/c`. (iii) Relative scale between signals matters in a blend (section 5).
- **Consequence:** do not spend effort on the absolute accuracy of `IC x D`. Spend it on the **relative** scale across signals, on the cost trade-off, and on how `lambda` is pinned (names or risk target).

## 4. Question 2: estimating and shrinking mu

### 4.1 Estimation error in means against covariance

| Source | Finding | Mark | Reliability |
|---|---|---|---|
| Chopra and Ziemba (1993, JPM 19(2)) | Errors in means matter far more than errors in variances, which matter more than covariances. Secondary sources quote different ratios: "about ten times" and "about two times" in one, "11 times" and "over 21 times" in another, so the ratios are **not** reliable | [SEC] | Original unread |
| Bengtsson (2003, Lund WP 2003:17) | Re-ran the simulation (CARA of CZ, then CRRA, 30 DJIA stocks 1986-95). With **no short selling** and CZ's error sizes, the cash-equivalent loss from mean errors is at most 0.1469 %, "not several percent as in CZ", seemingly from an error in CZ (his Appendix D); means still matter more than covariances (about 7.6 times at risk aversion 5, error scale 0.10); with 10 % shorting allowed the ratio drops to about 1.3 | [FT] | Moderate-low: unreviewed working paper, one author, 30 stocks, 10 years; but the only long-only comparison found |
| Brandt, Santa-Clara, Valkanov (2004 WP) | Calls mean-variance results "notoriously noisy and unstable (e.g. Michaud, 1989)" and lists the usual fixes (shrinkage, factor structure, constraints) | [FT, intro] | Citation of Michaud, not a test |
| Jagannathan and Ma (2003, JF) | A no-short-sale constraint acts as shrinkage of the covariance | [ABS] via `portfolio-optimisation-methods.md` | High |
| DeMiguel, Garlappi, Uppal (2009, RFS) | Across 14 models and seven datasets none beats 1/N consistently; the estimation window needed to beat it is about 3000 months for 25 assets | [ABS] | High, but tests **estimated** means, not signal-based mu |

**Reading for us.** The textbook claim that mean errors dominate is plausible but its size is contested, and long-only constraints cut it sharply (Bengtsson, one unreviewed source). Our mu is not a sample mean: it is a fixed linear map of a score, with one scale parameter (IC) per signal. The estimation problem is therefore **the IC and its time variation**, not 270 means. Black-Litterman and Bayes-Stein shrinkage (Jorion 1986, **unread**; its rule is described in Tu and Zhou's intro [FT-skim]) are shrinkage devices for sample means; with an equation `mu = IC x D x z` the shrinkage is already built in (the target is zero tilt), see the BL discussion in `portfolio-optimisation-methods.md` 3.1 [REPO, own reasoning].

### 4.2 How uncertain is our IC

All from the lab report `m9_lab-20261209T084832Z.json` (GB, `mom_12_1`, market ranking, 1-month horizon) [REPO], with the derived numbers [OURS]:

| Period | IC | EWC standard error | n months |
|---|---|---|---|
| whole | 0.0396 | 0.0084 (t 4.71) | 381 |
| pre-2009 | 0.0581 | 0.0143 (t 4.06) | 168 |
| post-2009 | 0.0249 | 0.0154 (t 1.61) | 213 |

- The per-month IC series has standard deviation about 0.171 (from mean x sqrt(n) / naive t [OURS]). The "IC information ratio" of Qian and Hua, mean IC over standard deviation of IC [FT], is 0.23 per month, about 0.80 annualised.
- A new signal needs `(2 x 0.17 / IC)^2` months for a t of 2: 72 months at IC 0.04, 185 months at 0.025 [OURS]. A standard error of 0.17/sqrt(T) is 0.028 at 36 months, which is **as large as a typical IC**.
- **Shrinkage factor** (normal prior with mean zero and standard deviation `tau`, normal estimate with standard error `se`): `tau^2 / (tau^2 + se^2)` [OURS, standard Bayes]. At `se` 0.0084 and `tau` 0.01 / 0.02 / 0.03 the factor is 0.59 / 0.85 / 0.93; at `se` 0.0155 it is 0.29 / 0.62 / 0.79. `tau` is a prior belief and is a ruling, not an estimate.
- **Decay of published anomalies** gives an outside haircut: McLean and Pontiff (2016, JF) [FT] on 97 US predictors: long-short returns are **26 % lower out of sample** (an upper bound for data mining) and **58 % lower post-publication**. US, long-short, not momentum-specific; but it fits our own fall: the GB post-2009 IC is 63 % of the whole-sample one (0.0249 / 0.0396 [OURS]).
- **Effect on mu** [OURS], 95th-percentile name (`z` = 1.56), `D` = 0.0939: IC 0.0396 gives 0.58 % a month (7.0 % a year), 0.0581 gives 10.2 %, 0.0249 gives 4.4 %, a 58 % haircut (0.0166) gives 2.9 %. These are predicted cross-sectional excess returns before costs, in the form the optimiser sees them.
- **Fundamental law ceiling:** `IC sqrt(N)` = 0.0396 x sqrt(267) = 0.65 [OURS], an upper bound that assumes independent bets and no constraints. Clarke, de Silva and Thorley (2002) add a transfer coefficient for constraints; the figures I saw (0.3 to 0.8, 0.3 with 50 % turnover cap, no shorting, cap-neutral) are from a search summary [SEC]. Qian and Hua: the variability of IC is a source of active risk the risk model does not see [FT]. Zhou (2008, JPM) argues the law's inputs carry estimation error that can erase its value; proposes diversifying the active portfolio [ABS].
- **Recommendation.** Use the **recent walk-forward IC** (post-2009: 0.0249) as the base, report the McLean-Pontiff haircut as a stress case, and keep `se` in the evidence object so a later Bayesian shrink is a parameter change (section 9). Do not tune `lambda` against the in-sample IC.

## 5. Question 6, promoted: combining signals

### 5.1 The boundary with the AI lenses

- `quality_value`, `price_vs_fundamentals` and `momentum_context` are AI lenses. Their stances and verdicts never become numbers in mu (evaluation.md, "Optimiser inputs are deterministic") and lenses never read other lenses' verdicts (overview.md). So combining happens **downstream of the lenses, in the portfolio step**, reading the same deterministic nodes the lenses read, not their outputs [REPO].
- Concretely, mu may consume: the peer-rank nodes and the calc fields they rank. Momentum: `mom_12_1` and the other lab signal percentiles (M10: `momentum_rank`, `momentum_6_1_rank`, `reversal_1m_rank`, `season_1y_rank`). Fundamentals (M15): the ten sector ranks `<field>_rank`, of which two are yields (`earnings_yield`, `owner_earnings_yield`: a value reading), and profitability and capital-return fields (`op_margin_mean`, `roe_mean`, `roic_pretax_mean`, `fcf_conversion`: a quality reading) [REPO: lenses.md]. It must **not** consume a `Stance`, a flag, a coverage weight, a lens `Verdict` or any AI-written field.
- Practical points from the repo for the boundary: the rank nodes are candidate-scope and carry fallbacks (`peer_set`, `fallback`, `note`), while mu needs the **whole cross-section at once**. So the portfolio step should read the `PeerDistribution` values with the same `peer_percentile` kernel, not call rank nodes per name. The fundamental ranks are **sector within region** (and absent for small sectors, financials and members with stale periods), whereas momentum in the lab is market-ranked (sector ranking is also measured, pooled within-sector Spearman). A blend therefore mixes bases: `IC_k` must be measured on the same basis as the score it multiplies, and a name with no rank gets `z = 0` for that signal (neutral).
- **Fundamentals evidence is thin.** yfinance fundamentals are short (M7 pilots use 3 to 8 annual periods) and not point-in-time, so restatement look-ahead is possible; the sector-relative-quality note finds no return evidence from the US-only 12-to-15-year sample for sector-relative valuation; TASK-180 only checks whether ranks predict next-year fundamentals [REPO: lenses.md M15; sector-relative-quality.md]. So **no honest IC for value or quality exists yet**. The lab has measured price signals only.

### 5.2 Evidence on how to blend

| Source | What it shows | Mark | Reliability |
|---|---|---|---|
| Asness, Moskowitz, Pedersen (2012 WP; JF 2013) | Value and momentum are negatively correlated within and across asset classes: average return correlation **-0.60** within markets, **-0.54** within asset classes, **-0.53** for value in one stock market with momentum in others, -0.64 in Japan. A 50/50 combination beats either alone in every market; all-asset-class combination Sharpe 1.42. Factors built from rank weights: `w = c (rank - mean rank)`. **These are correlations of long-short factor returns, not of the stock scores** | [FT] (Zotero copy) | High (top journal, global, but long-short, US/UK/Europe/Japan plus other asset classes, no costs) |
| Fernandez-Perez, Fuertes, Miffre (2019, JBF) | Equal-weight integration of styles is "unrivalled in terms of risk-adjusted performance" against sophisticated schemes (utility maximisation, style rotation, volatility timing, cross-sectional pricing, style momentum, PCA), with relatively low turnover; robust to longer windows, scoring schemes, data snooping, sub-periods and equities in place of futures | [FT] (accepted manuscript) | Moderate-high: top-field journal, but futures markets, long-short |
| DeMiguel, Martin-Utrera, Nogales, Uppal (2020, RFS) | Combining characteristics in one portfolio nets trades: marginal transaction cost of a characteristic's stocks falls by **65 %** on average when characteristics are combined optimally; jointly significant characteristics rise from **6 to 15** with costs; the out-of-sample net Sharpe of 51 characteristics is "around 100 % larger" than the three traditional ones; significance tests depend on the order characteristics are added one at a time, a reason to test them jointly | [FT] (accepted manuscript) | High (RFS, 51 characteristics, costs modelled, parametric portfolios, but US, long-short-capable) |
| Tu and Zhou (2011, JFE) | Optimally mixing the 1/N rule with an estimated rule (Markowitz, Jorion, MacKinlay-Pastor, Kan-Zhou) improves the sophisticated rules and "outperform[s] the 1/N rule in most scenarios" | [FT-skim] (abstract, intro, setup) | High (JFE); asset-allocation, not characteristics |
| Claeskens, Magnus, Vasnev, Wang (2016, IJF) | Explains the "forecast combination puzzle": once weights are estimated the combination has extra bias and variance, so equal weights can beat estimated optimal ones | [FT-skim] (working paper) | Moderate-high (forecasting literature, not finance-specific) |
| Fitzgibbons, Friedman, Pomorski, Serban (2017, J. Investing) | Long-only: integrate styles into one score before building the portfolio, rather than mixing single-style portfolios. Result is for a tracking-error-constrained long-only portfolio | [SEC] (AQR page, search summary) | Moderate-low: authors at a firm that sells the product; hypothetical |
| Ghayur, Heaney, Platt (2018, FAJ) | Portfolio blending has higher information ratios at low or moderate average factor exposure; signal blending wins beyond an exposure of about 0.9 (a secondary summary's figure); signal blending loses attribution | [SEC] | Moderate (peer-reviewed, practitioner authors) |
| Rueegg and Leippold (2018, EFM) | Title: "The mixed vs the integrated approach to style investing: much ado about nothing?" | [ABS] (title and snippet only) | Moderate; findings unread |

**Our small illustration** [OURS, `spikes/m13-portfolio/blend_sim.py`, **assumed** ICs and correlations, not measurements]. Two or three signals, each month's IC estimate has standard deviation 0.17 (our GB series), so `T` months give a standard error `0.17/sqrt(T)`. Table: mean **true** IC of the blend (4000 draws) when weights are estimated from `T` months, signs forced non-negative.

| Case (true ICs; signal correlation) | oracle | equal weight | IC-weighted, T = 24 / 60 / 120 / 380 | optimised `R^-1 IC`, T = 24 / 60 / 120 / 380 | 50/50 shrink of IC-weighted to equal, T = 24 / 60 / 120 / 380 |
|---|---|---|---|---|---|
| A: 0.03 and 0.02; -0.3 | 0.0427 | 0.0423 | 0.0333 / 0.0353 / 0.0374 / 0.0404 | 0.0364 / 0.0382 / 0.0400 / 0.0419 | 0.0389 / 0.0398 / 0.0408 / 0.0420 |
| B: 0.03, 0.02 and 0.0; -0.1 | 0.0383 | 0.0323 | 0.0280 / 0.0309 / 0.0334 / 0.0365 | 0.0288 / 0.0316 / 0.0340 / 0.0368 | 0.0318 / 0.0336 / 0.0350 / 0.0367 |
| C: 0.03 and 0.01; +0.6 | 0.0316 | 0.0224 | 0.0236 / 0.0249 / 0.0259 / 0.0268 | 0.0233 / 0.0250 / 0.0266 / 0.0288 | 0.0234 / 0.0240 / 0.0245 / 0.0249 |

What it shows: with negatively correlated signals of similar strength (case A, the value and momentum situation) **equal weights are within 1 % of the oracle and beat every estimated scheme even at 380 months**. A signal with no real IC (case B) costs equal weights about 16 % against the oracle, and the 50/50 shrink beats equal weights from 60 months on. When one signal is weak and correlated (case C) equal weights lose by about 29 % and estimating the weights pays at every history length tried. It is an existence argument for shrinking towards equal and against full IC-optimisation on short histories, not a forecast.

### 5.3 Answers to the sub-questions

- **IC-weighted, equal-weighted or optimised?** Equal weights are the strongest simple baseline in the sources (Fernandez-Perez et al. [FT]; the combination-puzzle logic [FT-skim]; Asness et al.'s 50/50 [FT]; our illustration). Optimised weights need a long, stable history that fundamentals will not have for years (section 4.2: 72 to 185 months for one t of 2). **Default: equal weight over admitted signals, shrunk partly towards IC-proportional as history grows**; fully optimised weights only for signals with long histories and only walk-forward.
- **Signal correlation.** Value and momentum are strongly negatively correlated as factor returns (-0.60 [FT]), which is why a 50/50 mix is a good prior. The correlation of the **scores** across our names is unmeasured; it is needed to standardise the blend (`w'Rw`) and must be measured per market and basis. Also measure each signal's score correlation with volatility and with size, because a blend of quality and value scores can smuggle a low- or high-volatility tilt just as own-volatility scaling does (section 3.2).
- **Orthogonalisation.** Sequential orthogonalisation is order-dependent (DMNU: significance results depend on the sequence in which variables are selected [FT]); simultaneous regression coefficients (`R^-1 IC`) are order-free. Recommendation: **do not orthogonalise scores**; use the blend with `R`, and neutralise unwanted exposures (volatility, size, sector) as optimiser constraints or risk terms, which keeps volatility out of mu and in the risk side where the ruling puts it.
- **Estimating ICs with short or noisy histories.** Per-signal `IC_k` carries its `se` and `n_months`; those with `se` above about half the IC are `prior` or `unmeasured`. A prior IC for a fundamentals signal is a ruling, labelled and capped; it never comes from an AI lens (R3). Hierarchical shrinkage across signals (a common prior IC for "published characteristic signals", with McLean-Pontiff as the outside haircut) is the principled form; no source read gives its parameters.
- **Shrinking blend weights towards equal.** Supported in spirit by Tu and Zhou [FT-skim] and the combination puzzle [FT-skim]; the mixing weight `delta` is ours. A starting point, not derived from a source: `delta` = 1 (pure equal) for any signal with fewer than about 60 months, 0.5 around 120 months, 0 only above 240; the illustration supports the direction (shrinking beat equal weights from 60 months in case B) but not these cut-offs, so the walk-forward backtest should set them.
- **Composite score or multi-factor mu?** For a linear blend they are the same mu. Keep the **multi-factor form** (`mu = D sum_k b_k z_k`) in the data model: contributions per signal are auditable per name, and each `IC_k` and its `se` are estimated where the evidence lives, without needing a history of the composite (which does not exist for fundamentals). The long-only literature on integrated against mixed portfolios is split [SEC/ABS above]; in the blended-score design the choice is made once, at the score.
- **Different horizons and decay in one monthly mu.** See section 8: scale each signal's IC by its horizon-averaged IC over the expected holding period.

## 6. Question 3: alternatives that skip mu

- **Parametric portfolio policies** (Brandt, Santa-Clara, Valkanov, 2004 WP [FT]; RFS 2009 version not read). Weight `w_i = w_bench,i + (1/N) theta' z_i`, characteristics standardised each date, coefficients found by maximising average realised utility over the sample. Long-only: truncate at zero and renormalise (their equation 13). In the CRSP-Compustat sample 1964-2002 with size, value, momentum (CRRA, risk aversion 5): the long-only policy still gave an alpha of 5.4 %, information ratio 0.62, average maximum weight 2.5 %, and **average turnover of about 50 % a year (base-case, unconstrained policy) against 12 % for the market** (their text; costs not modelled). Out of sample (unconstrained policy): policies estimated on one half of 1964-2002 and applied to the other kept most of the benefit (certainty equivalent 17.7 % in sample, 12.1 % out of sample for the second half; a 3.8 % loss in the other direction). **Limits:** in-sample significance of the long-only coefficients was only marginal; the out-of-sample test is a split of the same data, with no mean-variance comparator; US, costless.
- **Mean-variance parametric portfolios with costs** (DeMiguel et al. [FT]): for the mean-variance problem, the optimal `theta` solves `min (gamma/2) theta' Sigma_c theta + gamma theta' sigma_bc - theta' mu_c`, where `Sigma_c` and `mu_c` are the covariance and mean of the characteristic-portfolio returns (their Proposition 1). For **one** signal and no benchmark the solution is `theta = mu_c / (gamma sigma_c^2)` [OURS, from the proposition]: the scale of the tilt is the Sharpe-ratio-like quantity of the characteristic portfolio itself. This is the same object our `IC x D` stands for, but estimated from realised characteristic-portfolio returns rather than from an IC. It is a **cross-check** for the scale in our rule.
- **Direct score and rank weighting.** Asness et al.'s rank weights are long-short and cost-free [FT]. For a long-only book a rank-weighted tilt means positive weights on the top names, proportional to a truncated rank score, with a cap.
- **Equal-weight top-N.** Novy-Marx and Velikov: anomalies with under 50 % monthly one-sided turnover mostly keep significant net spreads when designed to cut costs; few with higher turnover do [FT]. In GB our own lab found the 12-month top quartile survives costs and shorter horizons are weak [REPO: signal-lab-gb-costs.md]. Equal-weight results should be viewed with suspicion because the small stocks they hold are costly [FT, NMV].
- **How they compare out of sample on a weak signal: not shown by any source read.** DeMiguel, Garlappi, Uppal's 1/N result is about *estimated means* and does not transfer to a signal tilt [REPO note, own reasoning]. The only comparison we hold is the spike's, in sample and survivorship-biased. This is why 2.2 asks for all four arms in the M13 backtest, walk-forward.

## 7. Question 4: time variation in IC and market state

- **Repo check.** `price-behaviour.md` already records Daniel-Moskowitz and Barroso-Santa-Clara (abstract level) and lists "momentum crash regime" as **unguarded**, with a proposed warn flag after 24-month market falls plus high volatility (item 4 of its recommendations). The deterministic `market_state` node and `MarketStateResult` fields (`market_return_12m`, `market_return_24m`, `market_vol_126`, `crash_conditions`) exist for the AI lens `momentum_context` [REPO: lenses.md, Peer ranking (M10), Market state (M11)]. Those numeric fields are deterministic calc output and could be read by the portfolio step; the lens's stance never.
- **Daniel and Moskowitz (2016, JFE)** [FT, NBER w20439]: momentum crashes are partly forecastable; they occur in "panic" states after market declines and with high volatility, contemporaneous with rebounds. Bear-market up-beta of the momentum portfolio is -1.51 against a down-beta of -0.70 (t of difference 4.5). **The crash is mostly the short side**: in July-August 1932 the market rose 82 %, the winner decile rose 32 %, the loser decile rose 232 %; March to May 2009: market +26 %, losers +163%. Winners are the more negatively skewed deciles (top decile monthly skewness -0.82) and the winner beta can exceed 2 after large market rises. A dynamic strategy weighting WML by forecast mean over forecast variance (equation 5, `w = mu / (2 lambda sigma^2)`) roughly doubles the Sharpe ratio of static momentum (an improvement in every market and asset class tested, a doubling in most; Japan 0.07 to 0.42). The mean forecast uses a bear-market indicator times past market variance.
- **Barroso and Santa-Clara (2015, JFE)** [ABS/SEC: not retrieved]: scaling by the strategy's own recent volatility roughly doubles the Sharpe ratio (0.53 to 0.97, 1927-2011, per a secondary summary quoted in `price-behaviour.md`). Daniel and Moskowitz [FT] explain why this differs from their forecast: momentum's return is negatively related to its forecast volatility, so the Sharpe ratio is not constant and constant-volatility scaling is not optimal.
- **Moreira and Muir (2017, JF)** [FT-skim, abstract]: managed portfolios that take less risk when volatility is high produce large alphas and Sharpe gains, because changes in volatility are not offset by proportional changes in expected returns. **Cederburg, O'Doherty, Wang, Yan (2020, JFE)** [FT-skim, abstract and Panel C]: across 103 equity strategies, volatility-managed versions beat the unmanaged ones in 53 cases and lose in 50; **only eight are significantly better, concentrated in momentum strategies**; real-time versions generally earn lower Sharpe and certainty-equivalent returns, because the spanning regressions are unstable. So the managed-momentum result survives their critique; generic volatility timing does not.
- **Distinction kept explicit.** Scaling the *strategy's* exposure by market or momentum volatility is a **timing or risk-budget decision on gross exposure**, not a cross-sectional return signal. It does not rank names and must not enter `mu_i` as a name-level volatility term. In a fully invested long-only book it means holding cash or changing `lambda`.
- **Recommendation.**
  - **Keep `mu` static in market state.** The evidence that crashes are in the loser leg [FT] weakens the case for scaling a long-only book's tilt, and the only forecasts of the IC with out-of-sample support are for long-short momentum.
  - Provide a **separate optional overlay** later: `exposure_scale` in `[0, 1]` from a deterministic rule on `MarketStateResult`, applied after the optimiser (cash share) and recorded in the output. Its ruling (R6) is separate; the walk-forward backtest should decide whether it adds anything. It is not a way to reintroduce volatility as a return signal.
  - Do add the **time variation of the IC as an uncertainty**: the monthly IC has standard deviation 0.17 around a mean of 0.04, so an IC estimated on 60 months has `se` 0.022 [OURS].

## 8. Question 5: costs inside the objective and the decay horizon

### 8.1 Garleanu and Pedersen

Garleanu and Pedersen (2013, JF; NBER w15205, 2009 version read) [FT]:
- Optimal policy with quadratic costs and predictors that mean-revert at different speeds: trade **partially towards an aim portfolio**; the aim is a weighted average of the current Markowitz portfolio and expected future Markowitz portfolios, so the investor "aims in front of the target". The new position is `x_t = (1 - a/lambda) x_{t-1} + (a/lambda) aim_t` (their equation 10, `a/lambda` the trading rate): the rate is higher when costs are lower or risk aversion higher.
- **Proposition 4 (weight signals by alpha decay).** The aim equals a Markowitz portfolio built as if each factor `f_k` were scaled down by `1 / (1 + phi_k a / gamma)` (decay rate `phi_k`, cost scale `a`, risk aversion `gamma`): fast-decaying signals are scaled down more, and relatively **more as costs rise**.
- Application (commodity futures; predictors 5-day, 12-month and 5-year returns): net Sharpe about **20 % better than the best static cost-aware strategy** [FT].
- **Fit to our case.** Their costs are quadratic and the model is long-short and dynamic; ours are proportional (60 bps buys, 10 bps sells) plus a flat fee, which is kinked and non-convex. The qualitative content (trade partway, weight slow signals more, the aim is not today's optimum) carries over; the formulas do not carry over exactly.

### 8.2 Using the decay horizon for a monthly manual trader

- The lab already measures the monthly IC by lead `k` [REPO: signal-lab-momentum.md, one-month profile, `LabSpec.profile_months`]. For GB `mom_12_1` the monthly IC at `k` = 1, 3, 6, 12 is 0.058 / 0.050 / 0.026 / 0.001 pre-2009 and 0.025 / 0.019 / 0.018 / 0.012 post-2009. Averages over the first `h` months [OURS]: pre-2009 0.058 (h=1), 0.055 (3), 0.045 (6), 0.030 (12); post-2009 0.025, 0.023, 0.020, 0.019. Post-2009 the momentum signal is flat but small (no month significant at the tier level); pre-2009 it decays roughly linearly to zero.
- **Rule (ours, a simplification of G&P's Proposition 4):** for a signal held about `h` months, use `IC_eff,k = mean of IC_k(1..h)` rather than `IC_k(1)`. Slow signals (value, quality: expected to persist, not measured) are then scaled down less than fast ones (`rev_1m`, which decays quickly), which is the direction G&P prove for quadratic costs. `h` is a user parameter tied to the expected turnover (the spike held monthly with 32 % one-way turnover; a no-penalty book turns over about a third each month [REPO]).
- **Trade delay.** A few days' delay between formation and execution loses a few sessions of a slowly decaying alpha (3 of 21 sessions of the first month); with a flat or slowly decaying profile this is minor [OURS, reasoning], and the spike already includes a 3-session delay.

### 8.3 Penalty against band against limit

- **Spike** [REPO]: with a symmetric 35 bps L1 penalty, one-way turnover fell from 32 % to 5.4 % a month and cost drag from 4.57 to 0.88 points a year, but gross return fell about 5 points and drawdown rose (-50.1 % against -39.2 %); a hard 25 % turnover limit scored better than the penalty (Sharpe 1.33 against 1.21 in sample). So the penalty value is a tuning knob with large effects; a 35 bps penalty against monthly tilts of a few tens of bps over-penalises.
- **Lab** [REPO: signal-lab-gb-costs.md]: the 0.5 holding band (exit at the median) **does not help** in GB: banded buys fall, but gross excess falls by more; post-2009 12-month banded net 1.7 to 2.3 % against 2.7 to 3.3 % for the plain top quartile.
- **Literature** [FT: Novy-Marx and Velikov]: a **buy/hold spread** (buy in the top decile, hold until the top quintile) "is the most effective cost mitigation technique" among the three tried; for the momentum factor (US, long-short, 1973-2012) gross return rose from 0.62-0.66 % a month (staggered or low-cost-universe variants) to 0.77 %, costs fell to 0.26 %, net 0.51 % a month (t 2.87). Their wider rule: under 50 % monthly one-sided turnover is the dividing line.
- **The two disagree** and the settings differ (decile-to-quintile against quartile-to-median, US costs against 60 bps GB buys, long-short against long-only equal weight). A band is also not the same as a penalty in an optimiser. **M13 should test the arms**, with asymmetric costs (buy 60, sell 10) rather than one symmetric 35 bps, and a minimum trade for the flat fee.
- **Trading diversification across signals** (DMNU [FT]): combining characteristics cancels trades (their example: buy 3000 of one stock for momentum, sell 2000 for value, trade 1000), cutting the marginal cost of a characteristic by 65 % on average. This is a concrete reason to blend signals **before** the optimiser, not to run one book per signal.

## 9. Implications for the M13 contracts

The method must stay swappable at two levels: **expected returns** (scores and evidence to mu) and the **portfolio policy** (inputs to target weights), because alternatives 2 to 4 need no mu.

**Inputs to the expected-return step** (all deterministic; typed, no AI fields):

| Object | Fields | Rule |
|---|---|---|
| `SignalScores` (per signal, per date) | `signal_id`, `basis` (`market` or `sector@region`), source node or lab signal name, `percentile` per name in `[0, 1]` or `None`, `eligible` mask, `n_ranked` | Built from `PeerDistribution` values with `peer_percentile`, never from a lens output; a validator rejects any `source` that resolves to a lens id or AI node |
| `SignalEvidence` (per signal) | `ic_mean`, `ic_se`, `n_months`, `horizon_profile` (monthly IC by lead, optional), `basis`, window start and end, `source` (`lab:<report id>` or `prior:<ruling id>`), `status` (`measured`, `prior`, `unmeasured`) | **Dated and walk-forward**: the window must end before the formation date. A `prior` is explicit and capped. `unmeasured` signals get no weight unless ruled otherwise |
| `ScaleEstimate` | `dispersion` (one number per date), window rule, optional `scale_kind` (`dispersion`, default; `own_vol` as an explicit, flagged alternative) | R1 sits here, a switch with a recorded value, so changing the ruling is a parameter |
| `BlendSpec` | `weighting` (`equal`, `ic`, `regression`), `delta_by_history` schedule, sign constraints, standardisation, `haircut` or prior (`tau`) for shrinking, `horizon_months` for the profile average | Plain data, versioned in the run config |

**Outputs of the step:** `ExpectedReturns` with `mu` (monthly decimal per name), `composite_score`, `contributions[signal][name]`, `weights_used[signal]`, `ic_eff[signal]`, `scale`, `coverage` per name (number of signals that ranked it), `flags` (`ic_unmeasured`, `short_history`, `prior_used`, `own_vol_scale`) and a provenance block. Contributions and flags let the trade list explain each tilt.

**Policy level:** `PortfolioPolicy.target_weights(scores, evidence, state, constraints) -> TargetWeights`, with `MeanVariancePolicy` (uses `ExpectedReturnModel`, a covariance model and the cost term), `ParametricPolicy`, `ScoreTiltPolicy` and `TopNPolicy` (only scores). The optimiser for 1 uses mu; 2 to 4 use only `SignalScores` and `BlendSpec`.

**Guards** (tests, in the project's style): a test that the module imports no lens verdict type and that every `SignalScores.source` is in an allow-list of deterministic nodes; a scale-invariance test (`mu x c` with `lambda x c` gives the same weights, without a cost term); a test that a signal with no ranked name contributes zero, not a placeholder; a walk-forward test that evidence dated after the formation date raises; a test that a duplicated signal (same ranks under two ids) does not double its weight (check on `R`).

Boundary reminder: `momentum_context` and the other lenses read `PeerRankResult`; the portfolio step reads the underlying distributions. Both rely on the same deterministic nodes, so they never depend on each other's verdicts.

## 10. What would change the verdict

- **A walk-forward backtest of the four arms** (2.2) on the lab panel, with asymmetric costs, IC estimated only from earlier data, and the survivorship delisting grid applied: if equal-weight top-N with a band or a parametric policy is within noise of the optimiser net of costs, the simpler policy wins (no covariance, fewer parameters). The spike's evidence is in sample.
- **The own-volatility check with realised returns.** The construction check uses no returns. If own-volatility mu earned a clearly higher out-of-sample return per unit of risk net of costs across several markets, R1 should be reopened; the 2026-12-08 ruling would then need to be revisited by the user, not by this note.
- **Measuring value and quality ICs** with point-in-time fundamentals (or at least the lab's pooled sector ranking on a long enough history). If they come out at a few hundredths with `se` near 0.01, their weights can move from equal towards IC-proportional; if unmeasurable, they stay prior-capped.
- **Score correlations across names** (value, quality, momentum), measured per market: if value and momentum scores are close to uncorrelated rather than negatively correlated, the diversification gain of the blend is smaller than the factor-return correlation of -0.60 suggests.
- **Reading Barroso and Santa-Clara and Grinold (1994)** in full: if either contradicts the readings in 3.1 or 7, update.
- **A reliable estimate of transfer-coefficient loss** for a 15 to 30 name capped book: if it is low, the weak IC may not survive construction at all.
- **A rule in the lab for IC against volatility-scaled returns** (the Qian-Hua risk-adjusted form): if that IC is materially higher than the raw one, own-volatility scaling gets a legitimate basis.

## 11. Papers wanted

Full text not freely available (or not found) and a conclusion depends on it. In order of priority; the user can upload any they can access.

1. **Grinold, R. C. (1994). "Alpha is volatility times IC times score, or real alphas don't get eaten." *Journal of Portfolio Management* 20(4), 9-16.** DOI 10.3905/jpm.1994.409482. Why: the original statement of the rule and its volatility; R1 and section 3.1 rest on a CFA appendix and a vendor case study.
2. **Grinold, R. C. and Kahn, R. N. (2000). *Active Portfolio Management*, 2nd ed., McGraw-Hill: chapters on forecasting, alphas and combining forecasts.** Why: the textbook basis for own residual volatility, alpha scaling and multi-signal combination (`R^-1 IC`); sections 3 and 5.
3. **Barroso, P. and Santa-Clara, P. (2015). "Momentum has its moments." *Journal of Financial Economics* 116(1), 111-120.** DOI 10.1016/j.jfineco.2014.11.010 (SSRN 2041429 not downloadable here). Why: only a secondary summary read; section 7's long-only reading of volatility-managed momentum.
4. **DeMiguel, V., Garlappi, L. and Uppal, R. (2009). "Optimal versus naive diversification: how inefficient is the 1/N portfolio strategy?" *Review of Financial Studies* 22(5), 1915-1953.** DOI 10.1093/rfs/hhm075. Why: abstract only; sections 4.1 and 6.
5. **Brandt, M. W., Santa-Clara, P. and Valkanov, R. (2009). "Parametric portfolio policies." *Review of Financial Studies* 22(9), 3411-3447** (published version; the 2004 NBER working paper was read). Why: any changes to the long-only results and the estimator.
6. **Chopra, V. K. and Ziemba, W. T. (1993). "The effect of errors in means, variances, and covariances on optimal portfolio choice." *Journal of Portfolio Management* 19(2), 6-11.** Why: only conflicting secondary ratios; Bengtsson's contrary result needs the original to adjudicate (section 4.1).
7. **Jorion, P. (1986). "Bayes-Stein estimation for portfolio analysis." *Journal of Financial and Quantitative Analysis* 21(3), 279-292.** Why: the shrinkage device named in the brief; unread.
8. **Kan, R. and Zhou, G. (2007). "Optimal portfolio choice with parameter uncertainty." *Journal of Financial and Quantitative Analysis* 42(3), 621-656.** Why: working-paper PDF link failed; section 4.1's estimation-risk argument.
9. **Kozak, S., Nagel, S. and Santosh, S. (2020). "Shrinking the cross-section." *Journal of Financial Economics* 135(2), 271-292.** Why: shrinking factor or signal weights towards a prior, the principled form of sub-section 5.3; not retrieved.
10. **Ghayur, K., Heaney, R. and Platt, S. (2018). "Constructing long-only multifactor strategies: portfolio blending vs. signal blending." *Financial Analysts Journal* 74(3), 70-85.** DOI 10.2469/faj.v74.n3.5. Why: the long-only signal-versus-portfolio blending result; only summaries read.
11. **Fitzgibbons, S., Friedman, J., Pomorski, L. and Serban, L. (2017). "Long-only style investing: don't just mix, integrate." *Journal of Investing*; and Rueegg, A. and Leippold, M. (2018), *European Financial Management* 24(5), 829-855.** Why: the integrated-versus-mixed question for long-only books; the first is vendor-affiliated, the second is the independent test and is unread.
12. **Zhou, G. (2008). "On the fundamental law of active portfolio management: what happens if our estimates are wrong?" *Journal of Portfolio Management* 34(4).** Why: IC estimation error (section 4.2); abstract only.
13. **Clarke, R., de Silva, H. and Thorley, S. (2002). "Portfolio constraints and the fundamental law of active management." *Financial Analysts Journal* 58(5), 48-66.** DOI 10.2469/faj.v58.n5.2468. Why: transfer coefficient for a capped long-only book; the figures quoted are from a search summary.
14. **Best, M. J. and Grauer, R. R. (1991). "On the sensitivity of mean-variance-efficient portfolios to changes in asset means." *Review of Financial Studies* 4(2), 315-342.** Why: named in the brief, not read at all; section 4.1.
15. **Michaud, R. O. (1989). "The Markowitz optimization enigma: is 'optimized' optimal?" *Financial Analysts Journal* 45(1), 31-42.** Why: known only as cited by Brandt et al.

## 12. Sources

Reliability uses the quant-research tiers: 1 top journal or NBER/SSRN working paper by credible authors; 2 serious practitioner research or reviewed practitioner journal; 3 vendor or one-off practitioner document. "Version" is what was read.

**Read in full or in the sections named**
- Daniel, K. and Moskowitz, T. J. (2016), "Momentum crashes", JFE 122(2), 221-247. NBER w20439 working paper [FT]. https://www.nber.org/papers/w20439. Tier 1.
- Garleanu, N. and Pedersen, L. H. (2013), "Dynamic trading with predictable returns and transaction costs", JF 68(6), 2309-2340. NBER w15205 (Aug 2009) [FT]. https://www.nber.org/papers/w15205. Tier 1.
- Brandt, M. W., Santa-Clara, P. and Valkanov, R. (2009), RFS 22(9), 3411-3447. NBER w10996 (Dec 2004) [FT]. https://www.nber.org/papers/w10996. Tier 1.
- DeMiguel, V., Martin-Utrera, A., Nogales, F. J. and Uppal, R. (2020), "A transaction-cost perspective on the multitude of firm characteristics", RFS 33(5), 2180-2222. Accepted manuscript (Jan 2019) [FT]. https://eprints.lancs.ac.uk/id/eprint/133724 ; DOI 10.1093/rfs/hhz085. Tier 1.
- Asness, C. S., Moskowitz, T. J. and Pedersen, L. H. (2013), "Value and momentum everywhere", JF 68(3). SSRN 2174501, June 2012 version [FT] (Zotero). https://ssrn.com/abstract=2174501. Tier 1.
- Novy-Marx, R. and Velikov, M. (2016), "A taxonomy of anomalies and their trading costs", RFS 29(1), 104-147 [FT] (Zotero). https://www.nber.org/papers/w20721. Tier 1.
- Fernandez-Perez, A., Fuertes, A.-M. and Miffre, J. (2019), "A comprehensive appraisal of style-integration methods", JBF 105, 134-150. Accepted version [FT]. https://openaccess.city.ac.uk/id/eprint/22246/. Tier 1.
- McLean, R. D. and Pontiff, J. (2016), "Does academic research destroy stock return predictability?", JF 71(1), 5-32 [FT, abstract and main results]. https://www.gwern.net/doc/economics/2016-mclean.pdf (copy of the journal version). Tier 1.
- Qian, E. and Hua, R. (2004), "Active risk and information ratio", JOIM 2(3), 1-15 [FT]. https://www.panagora.com/assets/JOIM-Active-Risk-and-Information-Ratio.pdf. Tier 2.
- Cederburg, S., O'Doherty, M. S., Wang, F. and Yan, X. S. (2020), "On the performance of volatility-managed portfolios", JFE 138(1), 95-117 [FT-skim: abstract, introduction, Panel C]. https://www.lehigh.edu/~xuy219/research/COWY.pdf. Tier 1.
- Moreira, A. and Muir, T. (2017), "Volatility-managed portfolios", JF 72(4), 1611-1644 [FT-skim: abstract, introduction]. https://amoreira2.github.io/alan-moreira.github.io/VolPortfolios_published.pdf. Tier 1.
- Tu, J. and Zhou, G. (2011), "Markowitz meets Talmud", JFE 99(1), 204-215 [FT-skim: abstract, introduction]. https://guofuzhou.github.io/TZ_JFE_10.pdf. Tier 1.
- Claeskens, G., Magnus, J. R., Vasnev, A. L. and Wang, W. (2016), "The forecast combination puzzle: a simple theoretical explanation", IJF 32(3), 754-762 [FT-skim, working paper]. https://lirias.kuleuven.be/retrieve/373254. Tier 1-2.
- Bengtsson, C. (2003), "The impact of estimation error on portfolio selection for investors with constant relative risk aversion", Lund University Dept of Economics WP 2003:17 [FT]. https://lup.lub.lu.se/search/files/5920367/2060057. Tier 3 (unreviewed working paper).
- CFA Institute, "Technical appendix to Analysis of Active Portfolio Management" [FT, one page]. https://www.cfainstitute.org/-/media/documents/support/programs/cfa/technical-append-to-analysis-of-active-portfolio-mgmt.pdf. Tier 3.
- Gleiser, I. and McKenna, D. (2010), "Converting scores into alphas", MSCI Barra [FT]. https://www.msci.com/documents/10199/1645561/PI_Converting_Scores_Into_Alphas.pdf. Tier 3 (vendor).

**Abstract, listing or secondary only**
- Grinold (1994), JPM 20(4), 9-16. https://doi.org/10.3905/jpm.1994.409482. Not read.
- Barroso, P. and Santa-Clara, P. (2015), JFE 116(1), 111-120. https://doi.org/10.1016/j.jfineco.2014.11.010. Not read; secondary summary in `price-behaviour.md`.
- DeMiguel, V., Garlappi, L. and Uppal, R. (2009), RFS 22(5), 1915-1953. https://econpapers.repec.org/RePEc:oup:rfinst:v:22:y:2009:i:5:p:1915-1953. Abstract.
- Chopra and Ziemba (1993): via Bengtsson [FT] and search summaries [SEC].
- Zhou, G. (2008), JPM: https://profiles.wustl.edu/en/publications/on-the-fundamental-law-of-active-portfolio-management-what-happen/ . Abstract.
- Clarke, de Silva, Thorley (2002), FAJ 58(5): https://doi.org/10.2469/faj.v58.n5.2468. Search summary.
- Fitzgibbons et al. (2017): https://www.aqr.com/library/journal-articles/long-only-style-investing . Search summary; vendor (tier 3).
- Ghayur, Heaney, Platt (2018): https://doi.org/10.2469/faj.v74.n3.5 . Search summaries.
- Rueegg and Leippold (2018): https://econpapers.repec.org/RePEc:bla:eufman:v:24:y:2018:i:5:p:829-855 . Title and snippet.
- Frazzini, Israel, Moskowitz, "Trading costs of asset pricing anomalies": NBER conference draft (https://conference.nber.org/conf_papers/f68262/f68262.pdf) listed but not retrievable; its figures are not used.
- Jagannathan and Ma (2003), Black-Litterman and others: as in `portfolio-optimisation-methods.md` (abstract level).

**Repository**
- `documentation/design/finance/evaluation.md`, `lenses.md` (v1 lenses, Peer ranking M10, Fundamental peer ranking M15), `design/overview.md`; `research/library-evaluation-portfolio.md`, `portfolio-optimisation-methods.md`, `price-behaviour.md`, `signal-lab-momentum.md`, `signal-lab-gb-costs.md`, `sector-relative-quality.md`, `fundamental-peer-ranks-m7.md`; lab report `.lensgraph/lab/m9_lab-20261209T084832Z.json`.
- Our checks: `spikes/m13-portfolio/vol_scale_check.py` (section 3.2) and `spikes/m13-portfolio/blend_sim.py` (section 5.2), both throwaway, assumed parameters stated in their docstrings; the arithmetic in sections 3.4, 4.2 and 8.2 is closed form from the numbers cited.
