# Expected returns and risk from factor regression (M13 follow-up)

## 1. Header

- **Date:** 2026-12-12.
- **Question:** can regressions on factors or characteristics (Fama-MacBeth, time-series factor models, factor covariances, residual momentum) do a better job than the current plan of M13 (`expected-returns.md` 2.1: mu = IC x dispersion x blended unit scores, with an IC blend; Ledoit-Wolf covariance)? Five sub-questions, one section each: (1) cross-sectional Fama-MacBeth (FM) regression as the formal estimator of the blend, (2) time-series factor models for mu, (3) factor covariance against Ledoit-Wolf (LW) for risk, (4) residual momentum, (5) free UK factor data.
- **Scope:** long-only GB first, about 270 names, 15 to 30 held, monthly hand rebalance, free data only, survivorship-biased universe. Signals today: 12-1 momentum (GB IC 0.0396 whole sample, 0.0249 post-2009, `expected-returns.md` 4.2), `season_1y` (GB IC 0.029, near-orthogonal to momentum, `signal-lab-candidates.md`), value and quality sector ranks (short, not point in time). Hard rules unchanged: no AI output in mu; lenses never read each other; blending happens in the portfolio step.
- **Marks** (as in `expected-returns.md`): **[FT]** full text read; **[FT-skim]** full text obtained, named parts read; **[ABS]** abstract, publisher or repository page only; **[SEC]** secondary description; **[REPO]** number from this repository; **[OURS]** own computation, scripts in `spikes/m13-portfolio/`.
- **Zotero "finance" collection** checked first (database queried, then `~/Zotero/storage/`): of the papers asked for, only Hou-Xue-Zhang "Replicating anomalies" and Jacobs-Mueller "Anomalies across the globe" are in it (neither is new here); a student paper on sector-based factor models (Gu and Zeng 2014) is listed but its PDF was not read (tier 3 and not needed). Everything else below was fetched from open copies (NBER, author, AQR-hosted, university repositories), named in section 11.
- **Volatility** is treated as an ordinary input (correction 2026-12-12 in `expected-returns.md`); nothing here excludes it, except the `price_behaviour` stance.

## 2. Verdict

| # | Question | Recommendation |
|---|---|---|
| 1 | FM on characteristics as the blend estimator | **Identity, not rival.** With scores standardised each date, the per-date OLS slope is exactly `D x R^-1 IC` (Pearson IC), so FM is the correlation-aware blend (`b = R^-1 IC`) in regression clothing; the differences are in the inputs (rank IC against Pearson, per-date against averaged `R` and `D`, outliers, weighting). **Name "ridge FM" as a second estimator beside "IC blend" behind one interface**, default stays the IC blend shrunk to equal. Ridge `(R + lambda I)^-1 IC`: `lambda` by walk-forward cross-validation; the prior formula `lambda = s^2/(T tau^2)` only as a sanity bound. Not Gu-Kelly-Xiu machine learning or IPCA: wrong size. |
| 2 | Time-series factor models (betas x premia) for mu | **Not for mu.** Premia are known to within about their own size (section 4), betas add estimation error on top, and the cross-section evidence says characteristics carry the information. Use factor regressions for **risk and for residual signals**, not for expected returns. |
| 3 | Factor covariance against LW | **Yes, evaluate as arms, not as a replacement:** (a) LW constant-variance (current default), (b) LW shrunk to a single-index target, (c) statistical (PCA) factor covariance with a small number of factors, optionally (d) nonlinear shrinkage. Macro or fundamental factor models: no free data, not evaluated. Residual volatility for the own-volatility arm of R1 comes out of the same factor model. |
| 4 | Residual momentum | **Queue the lab run.** The candidates note's own condition (rank correlation with `mom_12_1` below 0.8) is met by the faithful specification: 0.67 to 0.73 against 0.92 for the crude proxy that caused the deferral (section 6, [OURS]). It needs a rolling-regression kernel and a monthly factor series, which are free; no stored index series is needed. Pre-register one definition, and count it in the Holm family. |
| 5 | Free UK factor data | Exists and is current: **Ken French Europe/Developed factors (include Great Britain; to 2026-10)**, **AQR country factors (value, size, momentum, BAB, QMJ, with GBR; to 2026-10)**, **Northumbria UK five-factor set (to 2025-06; academic terms unclear)**; the Exeter UK set stops in 2017. None is UK-only and current except AQR's. We can build market and sector factors from the lab panel; size, value, quality factors cannot be built point in time from the store. |

## 3. Question 1: cross-sectional (Fama-MacBeth) regression as the blend estimator

### 3.1 Derivation (exact, [OURS])

On each date `t`, take `N` names, `K` scores `Z` (`N x K`), each standardised across names (mean 0, variance 1) and next-period returns `r` (demeaned; the intercept absorbs the mean). The FM step is the OLS regression `r = Z gamma + e`.

- `gamma_hat = (Z'Z)^-1 Z'r = R^-1 c`, with `R = Z'Z/N` the correlation matrix of the scores and `c = Z'r/N` their covariances with returns.
- `c_k = corr(z_k, r) sd(r) = IC_k D`, where `IC_k` is the **Pearson** cross-sectional correlation and `D = sd(r)` the cross-sectional dispersion of returns.
- **Univariate:** `R = 1`, so `gamma_k = IC_k D`. The FM slope on a standardised score **is** IC x dispersion, which is Grinold's `alpha = IC x volatility x score` with the dispersion reading of "volatility" (`expected-returns.md` 3.1, R1).
- **Multivariate:** `gamma = D R^-1 IC`. This is the blend of `expected-returns.md` 2.1 (`R b = IC`, then `mu = D sum_k b_k z_k`) exactly, with `b = R^-1 IC`.
- FM then averages `gamma_t` over dates: `gamma_FM = mean_t(D_t R_t^-1 IC_t)`, and its t-statistic uses the time-series standard deviation of `gamma_t`, the same device as the lab's t on the IC series.

Numpy check [OURS], `spikes/m13-portfolio/fm_vs_ic_blend.py`, part A (seeded synthetic: 270 names, 3 signals, 240 dates, Student-t(3.5) return noise, rank-uniform scores re-standardised): the largest per-date gap between the OLS slope and `IC x D` is 8.7e-18, and between the multivariate slope and `D R^-1 IC` is 6.7e-17. The notebook `notebooks/portfolio_guide.py` (section 6, end) shows the same toy.

### 3.2 Where they differ in practice [OURS on the same toy unless marked]

| Difference | Effect in the toy | Reading |
|---|---|---|
| **Rank IC against Pearson IC.** The lab measures a Spearman IC; the FM slope uses Pearson (covariance with raw returns). | With fat-tailed returns the rank IC is larger. Time-mean slopes: true 0.0030, 0.0020, 0.0010; FM 0.00278, 0.00209, 0.00078; blend with Pearson IC 0.00288, 0.00214, 0.00090; blend with rank IC 0.00371, 0.00270, 0.00125 (about 29 % larger). | A common factor does not change weights (scale is irrelevant up to `lambda`, `expected-returns.md` 3.4), but it does change the cost trade-off and, if different per signal, the relative weights. Convert the IC to the slope scale once, or use Pearson IC for the slope and rank IC only for significance. |
| **Per date against averaged inputs.** FM averages `D_t R_t^-1 IC_t`; the blend uses `mean(D) mean(R)^-1 mean(IC)`. | Mean absolute gap 4.8 % of the slope; `sd(D_t)/mean(D_t)` = 0.127. They differ by the covariance of `D_t` with the IC. Cross-sectional correlation of the resulting mu on one date: 0.9996. | Second order. FM weights high-dispersion months more, the blend does not. |
| **Outliers.** OLS on raw returns, no robust step. | Winsorising returns at the 1st and 99th percentiles moves the slopes by up to 0.00013 (on slopes of 0.0008 to 0.0030) on this toy; winsorised FM and winsorised blend agree to 0.00007. | Winsorise returns in the slope scale; rank scores need no winsorising. |
| **Weighting.** FM is equal-weight OLS: it implicitly assumes an identity residual covariance. Ledoit and Wolf (2003) say exactly this about FM-type regressions [FT, section 3.3.1]. | Not measured. | Candidates: WLS by 1/own variance or by market cap; a GLS step is the same object as using the risk model on the return side. Test as an arm. |
| **Missing scores.** Our rule sets a missing score to 0 (neutral). | A neutral fill lowers the variance of that score below 1, and the identity is then only approximate. | Standardise on the ranked names, then fill. |
| **Pooled against per date.** A pooled panel regression ignores date structure. | Not run. | FM per date is the right form for a cross-section with time-varying dispersion. |

**Our own numbers in slope units** [OURS arithmetic on REPO figures]: with `D` = 0.0939 (the spike's dispersion), momentum's IC 0.0396 gives a slope of 0.37 % a month per unit score, and the post-2009 IC 0.0249 gives 0.23 % (`IC_post` standard error 0.0154, `expected-returns.md` 4.2, so the slope's relative uncertainty is about 60 %).

### 3.3 Evidence: which estimator is sensible at our size

| Source | What it shows | Mark | Fit for us |
|---|---|---|---|
| **Lewellen (2015), Critical Finance Review 4(1), 1-44** | Fama-MacBeth forecasts from a model with 15 characteristics and rolling 10-year slopes: cross-sectional sd of the expected-return estimate about 0.87 % a month, and the slope of next-month returns on the estimate is 0.74 (se 0.07). Longer slope histories forecast best. | [ABS] (publisher summary and search snippet; PDF not retrieved) | **Best fit.** A few characteristics, plain FM, rolling slopes: exactly the plan. US, so the sizes are not ours. |
| **Gu, Kelly, Xiu (2020), RFS 33(5), 2223-2273** | US 1957-2016, 900+ predictors. Monthly out-of-sample R^2: a size/book-to-market/momentum OLS 0.16 %; OLS on all predictors negative; elastic net 0.11 %; PCR 0.26 %, PLS 0.27 %; trees and neural nets 0.33 to 0.40 %. Among the top-1,000 stocks, trees and nets 0.52 to 0.70 %. | [FT] (AQR-hosted open-access copy) | **Lesson only:** a few well-chosen characteristics beat unpenalised many-variable OLS; penalising or reducing dimension fixes the many-variable case. Their nets are trained on 60 years of the whole US cross-section; we have 270 names. Nonlinear methods are out. |
| **Kozak, Nagel, Santosh (2020), JFE 135(2), 271-292** | An economically motivated prior shrinks stochastic-discount-factor coefficients along low-variance principal components; the estimator is a modified ridge; the penalty is chosen by cross-validated out-of-sample cross-sectional R^2 or set through the prior expected maximum squared Sharpe ratio. Sparse (4 or 5 factor) models do not summarise the cross-section. | [FT-skim] (NBER/EPFL working paper: abstract, introduction, section 2.3, ridge discussion) | **The method that justifies a ridge.** It acts on factor-portfolio returns, not on stock scores, so the transfer is by analogy: ridge on `R^-1 IC` shrinks along the small eigenvalues of `R`, which are the contrast directions between correlated signals. |
| **Green, Hand, Zhang (2017), RFS 30(12), 4389-4436** | 94 characteristics tested jointly: 12 stay independent among non-microcap stocks, 1980-2014; predictive power fell sharply in 2003, and since then only 2 characteristics are independent; non-microcap hedge returns from characteristics are insignificant since 2003. | [ABS] (search summaries of the abstract) | A warning on size and decay: independent information is a handful of characteristics, and it fades. Argues for few signals and a walk-forward IC, as planned. |
| **Kelly, Pruitt, Su (2019), JFE 134(3), 501-524** | IPCA: latent factors with loadings instrumented by characteristics; 5 factors fit average returns better than existing models, small anomaly intercepts, and 10 characteristics matter (per the JFE listing; a search summary of the working paper said 4 factors and 8 characteristics). | [ABS] | Needs thousands of stocks and long panels to estimate latent factors. **Not sensible at 270 names and 3 to 12 signals.** |

**Reliability.** Lewellen, GKX, KNS and GHZ are top-journal; all use the broad US universe (GKX the full CRSP, so micro-caps matter unless the large-stock rows are used). None is UK, none is long-only with 15 to 30 names. GHZ and the McLean-Pontiff decay (`expected-returns.md` 4.2) both say expect lower numbers post-publication.

### 3.4 Ridge on standardised scores: setting `lambda`

Define `b_ridge = (R + lambda I)^-1 IC` and `mu = D sum_k b_k z_k`. Two limits: `lambda -> 0` gives the correlation-aware blend `R^-1 IC`; `lambda -> infinity` gives weights proportional to the ICs (the IC-proportional blend). So **ridge FM is a one-parameter family between the two blends already in the note**, not a new idea. Its shrinkage target is zero along small-eigenvalue directions, not "equal weights"; the existing `delta` shrinks towards equal.

**A prior-based start** [OURS, derivation]: if the estimated ICs are `IC_hat = IC + e`, with `e ~ N(0, (s^2/T) R)` (estimation error of per-signal ICs from `T` months, `s` = 0.17, the sd of the monthly GB IC; correlated across signals through `R`, an assumption) and the true coefficient vector has prior `b ~ N(0, tau^2 I)`, the posterior mean is `(R + lambda I)^-1 IC_hat` with `lambda = s^2/(T tau^2)`. With `tau` = 0.03: `lambda` = 0.54 at T = 60, 0.27 at T = 120, 0.13 at T = 240. So `lambda` falls like `1/T`, the same direction as the schedule for `delta` in `expected-returns.md` 5.3.

**Simulation** [OURS], `fm_vs_ic_blend.py` part B (assumed true ICs and correlations, 4000 draws, signs forced non-negative; mean true IC of the blend):

| Case | Oracle / equal | T | IC-proportional | `R^-1 IC` | ridge (prior `lambda`) | 50/50 IC-prop and equal |
|---|---|---|---|---|---|---|
| A: ICs 0.03, 0.02; corr -0.3 | 0.0427 / 0.0423 | 60 | 0.0346 | 0.0378 | 0.0367 | 0.0396 |
| B: add a signal with no IC; corr -0.1 | 0.0383 / 0.0323 | 60 | 0.0307 | 0.0314 | 0.0311 | 0.0335 |
| C: ICs 0.03, 0.01; corr 0.6 | 0.0316 / 0.0224 | 120 | 0.0266 | 0.0285 | 0.0283 | 0.0249 |
| D: 5 signals, 3 real; corr 0.5 | 0.0444 / 0.0194 | 120 | 0.0278 | 0.0296 | 0.0295 | 0.0241 |
| E: 10 collinear signals (5 real at 0.012); blocks 0.7/0.2 | 0.0143 / 0.0087 | 120 | **0.0104** | 0.0089 | 0.0096 | 0.0099 |

Reading: (i) **with 5 or fewer signals ridge adds nothing over `R^-1 IC`**: from T = 120 the two differ by 0.0002 or less, and at short histories `R^-1 IC` is the better of the two (case A, T = 24: 0.0356 against 0.0337), because with estimation noise correlated through `R` the unregularised weights are not much noisier while ridge pulls them towards the wrong target; (ii) the shrink-to-equal blend wins when signals are similar and one has no IC (A, B) and loses when a weak signal is correlated with a strong one (C, D), which is the existing note's result; (iii) **with 10 collinear signals (the shape of the fundamentals ranks, `expected-returns.md` 5.1) `R^-1 IC` is the worst data-driven rule and IC-proportional the best**, ridge moves between them as `lambda` grows. The prior `lambda` is too small there; a larger one (2 in the sweep) gets within 0.0003 of the best. So `lambda` cannot be set by one formula for all `K`.

**Recommended rule for `lambda`:** walk-forward cross-validation, not the prior formula (which is a sanity bound), and only where `K` is large, say above 5: expanding window, blocked folds in time (never shuffled), the objective the out-of-sample mean rank IC of the blended score, a grid from 0.1 to 10 in log steps, and `lambda` frozen between re-estimations (annual). The prior formula is a documented starting point and a sanity bound. Caveat: the simulation assumes noise correlated through `R` and true ICs that are constant; with time-varying ICs (post-2009 halving) every data-driven rule loses to a more cautious one.

### 3.5 Verdict for question 1

Add **"ridge FM"** as a named estimator beside **"IC blend"**; the IC blend (equal-shrunk) stays the default until a walk-forward comparison on the lab panel says otherwise. The case for naming it is not a measured gain (none at `K` <= 5 in the simulation) but that (a) it is the FM/KNS estimator the literature recognises, (b) it covers the many-collinear-signals future (ten fundamentals ranks) with one parameter, and (c) the two share their inputs (section 8), so adding it costs one function.

## 4. Question 2: time-series factor models for mu (CAPM, FF3, FF5, Carhart)

**Method.** Regress each stock's returns on factor returns, estimate betas, set `mu_i = rf + sum_j beta_ij premium_j`.

- **Daniel and Titman (1997), JF 52(1), 1-33** [ABS: EconPapers and repository abstract]: the return premia of small and high book-to-market stocks do not arise from comovement with pervasive factors; characteristics, not covariances, account for the differences in average returns. Contested later (Kelly-Pruitt-Su argue characteristics instrument covariances, section 3.3), but the contest is about interpretation, not about which gives the better forecast for a stock.
- **Fama and French (2020), "Comparing cross-section and time-series factor models", RFS 33(5), 1891-1926** [ABS: Chicago Booth working-paper summary and RePEc]: time-series models whose factors are built from cross-section (FM) regressions describe average returns better than the same models with the usual time-series factors, with constant or time-varying loadings. The direction is towards the cross-sectional estimator of question 1, not away from it.
- **Estimation error in premia** [OURS], `spikes/m13-portfolio/factor_premia_check.py`, French Europe monthly factors (1990-11 to 2026-10, 432 months) and Northumbria UK factors (1980-07 to 2025-06). Annual premium, with half-width of a 95 % interval (+/-):

| Factor | Europe, full | Europe, last 10 years | UK (Northumbria), full | UK, last 10 years |
|---|---|---|---|---|
| Market | 6.58 +/- 5.49 | 8.24 +/- 10.19 | 6.27 +/- 4.34 | 5.74 +/- 7.45 |
| Size (SMB) | 0.15 +/- 2.36 | -1.32 +/- 3.73 | 1.40 +/- 3.14 | -0.63 +/- 7.35 |
| Value (HML) | 4.31 +/- 2.95 | 4.73 +/- 6.45 | 2.49 +/- 3.48 | 0.11 +/- 8.06 |
| Profitability (RMW) | 3.68 +/- 1.83 | 0.46 +/- 3.41 | **-1.95** +/- 2.32 | -1.88 +/- 5.88 |
| Investment (CMA) | 1.65 +/- 2.03 | -0.26 +/- 3.50 | 4.82 +/- 2.33 | 3.27 +/- 4.95 |
| Momentum (WML) | 10.17 +/- 4.33 | 7.22 +/- 7.02 | not in file | not in file |

Over 10 years the half-width is as large as the premium or larger for every factor but momentum in Europe. The profitability premium has opposite signs in the two UK-inclusive sources (the samples differ: Europe is 16 countries from 1990, the UK set is GB only from 1980). Since `mu = beta x premium`, the premium's error multiplies the beta spread across names, and betas (from 36 to 60 months of data) are added on top of that. Compare question 1: the FM slope is estimated in each cross-section and averaged, with its error visible in the lab's IC standard error.

- **Beta-return relation:** the cross-section evidence in `expected-returns.md` 5.4 (GB lab IC of volatility about zero, low-risk anomaly mostly a Sharpe and drawdown effect) says a CAPM mu would price a relation we do not see in the raw return.

**Verdict.** Not for mu: a time-series factor model has the same K signals' worth of information as the FM approach but with two layers of estimation error and no gain in forecasts. Where it earns its place: **risk** (factor covariance, question 3), **residual signals** (question 4) and **attribution** (what the book's factor loadings are).

## 5. Question 3: factor covariance against Ledoit-Wolf for the risk model

| Source | Finding | Mark | Fit |
|---|---|---|---|
| **Ledoit and Wolf (2003), J. Empirical Finance 10, 603-621** | Shrinking the sample covariance towards the single-index covariance. NYSE/AMEX, N = 909 to 1,314, 10 years monthly, August 1972 to July 1995, global minimum variance, shorting allowed. Annualised out-of-sample sd of the minimum-variance portfolio, unconstrained / with a 20 % expected-return constraint: shrinkage to market 9.55 / 10.43; shrinkage to identity 10.21 / 11.11; principal components 10.31 / 11.30; industry factors 10.84 / 12.32; market model 12.00 / 13.77; identity 17.75 / 17.94. The optimal intensity is about 80 % and stable. | [FT] | The one study found that puts shrinkage to a single-index target against PCA and industry factor models on one table; shrinkage wins. Monthly data, 120 months, 900+ names, shorts allowed. |
| **Ledoit and Wolf (2017), RFS 30(12), 4349-4388** | Nonlinear shrinkage; daily CRSP 1972-2011, covariance on the last 250 daily returns, monthly update, N = 30 to 500, 10,080 out-of-sample days, minimum-variance portfolios. Nonlinear shrinkage beats linear shrinkage at every N (significant at 1 % for N >= 50); Sharpe gains of 0.08 and 0.06 at N = 250 and 500 (15 % and 12 % relative); 1/N is beaten by every other portfolio except the sample-covariance and Frahm-Memmel ones at N = 250; the factor-based portfolios (single factor, Fama-French 3, POET) generally beat the Frahm-Memmel portfolio; a single-factor-preconditioned nonlinear estimator is the best of the factor-based ones. | [FT-skim] (sections 1, 4.1, the discussion of Table 1, one table) | **Our exact setting for the window and update** (250 days, monthly, hundreds of names); unconstrained minimum variance, not our long-only mean-variance. |
| **Chan, Karceski, Lakonishok (1999), RFS 12(5), 937-974** | A few factors capture the general covariance structure; a three-factor model is adequate for minimum variance; the models give similar risk; larger differences appear for tracking-error objectives, where more factors help. | [ABS] (RePEc and NBER summaries) | Supports "small number of factors", not a winner. |
| **Fan, Liao, Mincheva (2013), JRSS-B 75(4) (volume from memory, unchecked), POET** | Principal-component estimator with thresholded residual covariance; rates of convergence when the number of assets grows; a calibrated simulation shows lower portfolio-risk regret than the sample covariance and than a strict factor model. | [FT-skim] (abstract, sections 1 and 7, simulation text) | Theory plus simulation, not an out-of-sample market test; Ledoit-Wolf 2017 includes POET in the horse race. |

**Reliability.** The two Ledoit-Wolf papers are top-journal, US, long samples, unconstrained shorts and minimum variance. In our setting the long-only cap already acts as shrinkage (Jagannathan and Ma 2003, [ABS] via `portfolio-optimisation-methods.md`), so the gaps will be smaller than in their tables. The ranking (shrinkage to a factor-aware target at least as good as PCA and industry factors) is the transferable part.

**Residual volatility as Grinold's input** (R1's own-volatility arm, `expected-returns.md` 2.3, 3.2b). Grinold-Kahn use each stock's residual risk [FT of a CFA appendix and a vendor case study, not the originals]. The repo's checks found residual and total volatility give the same picture [REPO: 3.2]. A factor covariance gives the residual (specific) variances as its diagonal for free, from the same fit as the covariance; if the own-volatility arm is run, take its scale from the same risk model that prices the portfolio, so the pairing rule of Qian and Hua (scale matches what the IC was measured on) is not broken by two estimators of one thing. Blitz-Huij-Martens find that scaling the residuals by their standard deviation lowers the strategy's risk (their footnote 2: the unstandardised one-month version earns 11.88 % a year at 13.28 % volatility, Sharpe 0.89) [FT].

**What to evaluate.** In the M13 walk-forward backtest, run the covariance as an interchangeable arm, scored on out-of-sample realised volatility of the optimised book (the objective the evidence uses) and on realised tracking against its target:
1. `ledoit_wolf` (constant-variance target): the spike default.
2. `ledoit_wolf_single_index`: target = one-factor covariance with the panel's equal-weight mean as the factor (needs no index; its correlation with French Europe's market excess return is 0.79 and its beta 0.70, 2000-01 to 2026-10 [OURS, `residual_momentum_check.py`]).
3. `factor_pca`: K principal components (K = 3 to 5 by an eigenvalue rule fixed in advance) plus shrunk diagonal specific variances.
4. Optional `nonlinear_shrinkage` (about 50 lines, no sklearn implementation).
Macro and fundamental-attribute factor models (sector, size, value dummies) need point-in-time characteristics the store does not hold (section 7); sector dummies alone are possible and cheap. A model that raises the realised volatility of the optimised book or makes weights unstable (turnover) loses.

**Verdict.** Yes, evaluate; no, do not replace LW by assumption. Expectation, stated as a hypothesis: arm 2 is the likeliest improvement and costs one function; arm 3 is the one that gives residual volatilities; differences will be small for a capped long-only book.

## 6. Question 4: residual momentum

**Method** (Blitz, Huij, Martens 2011, J. Empirical Finance 18(3), 506-521) [FT, accepted manuscript]: each month regress each stock's excess return on the market, size and value factors over a rolling 36 months (an intercept is included and is **not** part of the residual); form the signal as the sum of the monthly residuals over months t-11 to t-1, divided by the standard deviation of the 36 residuals; rank on it.

**Evidence.**
- **BHM 2011 [FT]:** US (CRSP), January 1926 to December 2009 (post-formation returns from 1930), top minus bottom decile, one-month holding. Residual momentum has returns comparable to total-return momentum **at about half the risk, a Sharpe ratio about double** and 0.4 to 0.9 depending on the holding period; from January 2000 to December 2009 total-return momentum returned **-8.5 % a year and residual momentum +4.7 %**; the first-quarter-2009 rebound hurt total-return momentum through its negative market beta and residual momentum less; results hold when the sample is restricted to large caps and under alternative factors and windows (stated in the text; the tables for those rows were not checked).
- **HXZ replication** [REPO, `signal-lab-candidates.md` row "Residual momentum"]: 11-1 residual momentum 0.67 % a month, t = 3.91, survives the q-factor model, against 1.19 %, t = 4.06 for raw 11-1 momentum: a similar t at a lower return.
- **Critiques [ABS, search summary only]:** Huij and Lansdorp (2017) say the main findings of BHM need re-examination; Ehsani and Linnainmaa (2022) argue that residual momentum mixes firm-specific momentum with omitted-factor momentum and betting-against-beta. I could not read either; both are in Papers wanted.
- **UK and Europe:** no residual-momentum study of GB or Europe was found. The evidence is US.

**Crash behaviour.** By design the strategy carries smaller and less time-varying factor exposures, which is where the 2009 loss of total-return momentum came from [FT, BHM]. The long-only top bucket is not the long-short decile; the short leg's crash risk (`expected-returns.md` 7) does not apply to a long-only book, so the benefit that remains for us is the signal's own information, not the hedge. That benefit is unmeasured.

**Feasibility check** [OURS], `spikes/m13-portfolio/residual_momentum_check.py`, no forward returns used. The deferral rule (`signal-lab-candidates.md`, section 5) is: median per-date Spearman rank correlation of residual 11-1 momentum with `mom_12_1` on the GB panel, formation months from 2000-01, below 0.8. The factors are Ken French Europe monthly (which include Great Britain) or the panel's own equal-weight mean; 323 formation months; the raw comparison is the return over the same 11 months.

| Specification | Median rank correlation with raw 11-1 return | Quartiles |
|---|---|---|
| A: CAPM, French Europe market, with intercept (alpha excluded from the residual) | 0.726 | 0.678 to 0.774 |
| B: FF3, French Europe, with intercept (BHM's specification) | 0.670 | 0.551 to 0.726 |
| C: CAPM, panel equal-weight mean, with intercept | 0.731 | 0.673 to 0.775 |
| D: as C **without** intercept (the earlier proxy) | 0.917 | 0.820 to 0.949 |

Row D reproduces the 0.89 to 0.90 of the candidates note (0.917 here, a different monthly grid), so the check is consistent with it; the difference is the intercept. A 36-month regression with an intercept removes each stock's own average return, including its last 11 months, so the signal departs from raw momentum; without it the residual is nearly the raw return. The earlier deferral rested on the cruder proxy. Caveats: survivor-only panel, monthly grid (the lab's `mom_12_1` is a 252-day kernel with a 21-day skip), stocks need a full 36-month history, GB stocks against Europe's factors.

**What it needs:** (1) a rolling-regression kernel (OLS on monthly returns with intercept; a few lines of numpy, no new dependency); (2) a monthly factor series per market. **No stored index series is needed:** the CAPM version with the panel's own mean gives the same rank correlation (0.731) as with French's market (0.726); FF3 Europe is available free to 2026-10 (section 7). (3) one pre-registered definition. The lab's family-wise count `N` grows by the tests the new signal adds, so the Holm bar rises slightly.

**Verdict.** **Queue the lab run**, as the next addition to the lab's primary family, as a pre-registered signal `resid_mom_11_1` (specification B or A, one of them, fixed before the run; expected sign positive; 1-month horizon; GB, DE, US; net of costs). Honest expectation: a rank correlation of 0.7 means it is a genuinely different ranking, but a GB long-only IC above momentum's 0.025 post-2009 is a hypothesis, not a finding; the US evidence is mostly long-short and pre-2010.

## 7. Question 5: free UK factor data

Checked 2026-12-12 (page reads, HTTP headers, and one file's header and ends in a scratch directory; nothing stored in the repo).

| Source | What | Coverage | Update | Terms | URL |
|---|---|---|---|---|---|
| **Ken French, Europe and Developed factors** | Europe 3 and 5 factors (Mkt-RF, SMB, HML, RMW, CMA, RF), Europe momentum, Developed and Developed ex-US equivalents; monthly and daily; CSV and TXT. **Europe is 16 countries including Great Britain; there is no UK-only series.** Value-weighted; "Big" is the top 90 % of June market cap; breakpoints from big stocks. | Europe 3 and 5 factors monthly from 1990-07 to **2026-10**; Europe momentum from 1990-11; "created using the 202610 Bloomberg database" (files modified 2026-11-30) | Monthly, a month or so behind | Only "Copyright Eugene F. Fama and Kenneth R. French" on the page; no licence text | https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html ; e.g. `.../ftp/Europe_5_Factors_CSV.zip` |
| **AQR datasets (country level)** | One workbook per factor with a `GBR` column: **BAB** (from 1989-02), **QMJ** (from 1993-07), plus market (1986-01), SMB and HML FF (1988-07), HML Devil (1988-07), UMD momentum (1987-01), RF, all in the same file's extra tabs, to **2026-10**. "United States and 23 international markets" plus aggregates; monthly, daily for BAB and HML Devil. | GBR series 400 to 490 months | "Updated as they become available"; AQR rebuilds the full history each time; page dates Sep to Oct 2026 | Workbook says "Copyright 2014 Frazzini and Pedersen" and points to a disclosures tab and AQR terms of use; no explicit research-use licence found; the dataset descriptions credit the original papers | https://www.aqr.com/Insights/Datasets |
| **Northumbria "Risk factors for the UK"** (Tharyan, Gregory, Chen) | UK five-factor and q-model set: SMB, HML, CMA, RMW, SIZE, INV, ROE, market and RF; daily, monthly, annual; 6 and 10-portfolio files. **No momentum factor** in the monthly file (momentum only as 10 portfolios). | Monthly 1980-07 to **2025-06** (540 months); daily from 1988-07 | Page republished 2026-07-22; the data are 18 months old | "Subject to copyright permission"; no dataset licence or citation text on the data page | https://www.northumbria.ac.uk/about-us/academic-departments/newcastle-business-school/nbs-research/responsible-business/risk-factors-for-the-uk/data-set/ |
| **Exeter Xfi / Gregory, Tharyan, Christidis (2013, JBFA 40(1-2), 172-214)** | UK SMB, HML, UMD, market, RF; daily (largest 350 firms), monthly, annual; 6, 25 portfolios | Monthly 1980-10 to **2017-12**; daily from 1988-10 | Not updated since 2017 | **Academic research only; commercial use needs the author's permission** (search summary of the page; the fetched page itself states no terms and asks only for a citation of the 2013 paper) | https://business-school.exeter.ac.uk/finance-accounting/research/famafrench/files/ |
| UK Data Service deposit of the Exeter set (2018) | UK SMB, HML, momentum | 1980 to 2015 | one-off | open download, no registration (search summary) | https://reshare.ukdataservice.ac.uk/852704 |

**Which to use:** French Europe for current Fama-French and momentum factors in estimation windows and regressions (includes GB, current to the month before last); AQR GBR series where a country-specific value, momentum, quality or BAB factor is wanted (current, and it is a different construction, so do not mix with French in one regression without checking); Northumbria and Exeter for UK-only validation of a result, not for live estimation (stale, terms unclear).

**What we can build ourselves from the store** (the task brief says fundamentals history is short and not point in time; prices and sector labels are stored):
- **Market:** panel equal-weight mean return. Correlation with French Europe's Mkt-RF 0.79 and slope 0.70 (monthly, 2000-01 to 2026-10, [OURS]); it is a survivor-only, equal-weight series, not a value-weighted market.
- **Sector factors:** sector-mean returns from the stored sector labels (current classification, so mildly look-ahead); fine for risk, not for premium estimates.
- **Momentum:** winners-minus-losers from the panel's own 12-1; tautologically related to the signal, so only for attribution, not as a regressor in a residual-momentum estimate.
- **Size, value, quality:** **not point in time.** Market cap and fundamentals are current or short; sorting on them uses the present to classify the past. Use the French or AQR series for these.
- A factor built from about 270 names (about 90 per tercile, fewer in the sector cuts) has much more idiosyncratic noise than a series built from thousands, which matters for betas (section 4) more than for risk.

## 8. Contract implications (M13 interfaces)

**Expected-return step: one interface, interchangeable estimators.** `ExpectedReturnEstimator.fit(history, spec) -> SignalWeights` and `mu = D x sum_k b_k z_k` stay as in `expected-returns.md` 9. The estimators named in `BlendSpec.weighting`:
- `equal`, `ic` (IC-proportional), `ic_blend` (`R b = IC`, then shrunk towards equal with `delta` by history length: the default), `ridge_fm` (`(R + lambda I)^-1 IC`, parameter `lambda` or `lambda_rule` in `{prior, walk_forward_cv}`), later `regression` on a returns panel.

**Both "IC blend" and "ridge FM" consume the same sufficient statistics**, because section 3.1 shows the per-date slope needs only the per-date `R_t`, `IC_t` (Pearson, plus rank IC for inference) and `D_t`. So `SignalEvidence` should carry, per signal pair and date, the score correlation matrix and the per-date IC and dispersion series, not only `ic_mean`/`ic_se`. A returns panel is then only needed for the variants that change the weighting or winsorising of the regression (WLS, robust). Evidence still has to end before the formation date (walk-forward), and a signal with `status = unmeasured` enters with a labelled prior or not at all (R3, unchanged).

**Output of the step** additionally reports `b_k`, `lambda` (if ridge), the effective shrinkage, and the slope-scale conversion (Pearson against rank IC) so the cost term and the relative signal weights are auditable.

**Risk step: one interface, named options.** `CovarianceModel.estimate(returns_window) -> (Sigma, diagnostics)` with `kind` in `{ledoit_wolf, ledoit_wolf_single_index, factor_pca, nonlinear_shrinkage}`; diagnostics carry the shrinkage intensity or the number of factors, the explained variance and, for factor models, the specific variances (the residual volatilities the own-volatility arm of R1 uses). `ledoit_wolf` stays the default; the others are arms of the walk-forward backtest.

**Lab:** one new pre-registered signal (`resid_mom_11_1`) and a rolling-regression kernel; the lab report also stores the per-date score correlations and Pearson IC and dispersion, so M13 can read them. Factor series are a data input with provenance (source URL, vintage, coverage), never fetched inside a lens run.

## 9. What would change the verdict

- **A walk-forward comparison on the lab panel** of IC blend, ridge FM and `equal`, with the IC series as the only input and the delisting grid applied: if ridge FM beats the IC blend by more than the standard error of their difference in out-of-sample mean IC, ridge becomes the default; if not, the named estimator stays an option.
- **Value and quality ICs measured with enough months** (`expected-returns.md` 10): with ten collinear fundamentals ranks the case for ridge is strongest (simulation E); if the ranks are reduced to two or three composites the ridge adds nothing over `R^-1 IC`.
- **Reading Lewellen (2015) in full:** if his out-of-sample results are dominated by the smallest stocks or break for large stocks, the evidence for FM at our universe weakens (question 1).
- **The lab result for `resid_mom_11_1`:** a net IC below `mom_12_1`'s or a correlation of its top bucket with the momentum bucket near 0.9 ends the line; the critiques (Huij-Lansdorp, Ehsani-Linnainmaa) could reduce the prior (question 4).
- **A covariance arm that clearly wins out of sample** at long-only, capped, monthly: the default moves; if all four arms are within noise, keep `ledoit_wolf` (question 3).
- **A point-in-time size and book-to-market history** (paid data is out of scope): would let the store build size and value factors and a characteristic-based factor model (question 5).
- **A large change in the post-2009 momentum IC** (the IC falls to zero or recovers) changes every slope in section 3.2, not the structure.

## 10. Papers wanted

Priority order; each is one whose conclusion above rests on an abstract or a summary.

1. **Lewellen, J. (2015). "The cross-section of expected stock returns." *Critical Finance Review* 4(1), 1-44.** DOI 10.1561/104.00000024. Why: sections 3.3 and 9; only the publisher summary was read; his large-stock and out-of-sample tables decide whether plain FM is a sound forecaster at our universe.
2. **Huij, J. and Lansdorp, S. (2017), "Are residual momentum strategies robust?" (JAE or SSRN; title from memory, unchecked), and Ehsani, S. and Linnainmaa, J. (2022), "Factor momentum and the momentum factor", *Journal of Finance* 77(3).** Why: the two critiques of residual momentum, read from a search summary only (section 6).
3. **Chan, L., Karceski, J. and Lakonishok, J. (1999). "On portfolio optimization: forecasting covariances and choosing the risk model." *RFS* 12(5), 937-974.** Why: the factor-count and tracking-error results (section 5) are from abstracts; NBER w7039 would not download here.
4. **Daniel, K. and Titman, S. (1997), JF 52(1), 1-33, and Fama, E. and French, K. (2020), RFS 33(5), 1891-1926.** Why: section 4's verdict leans on abstracts for both.
5. **Kozak, Nagel, Santosh (2020), JFE 135(2) published version; Green, Hand, Zhang (2017), RFS 30(12) full text.** Why: the ridge penalty choice and the post-2003 decline (sections 3.3, 3.4); only the working paper (KNS) and abstract summaries (GHZ) were read.
- Also unread and cited second hand: Ledoit and Wolf (2004), "A well-conditioned estimator for large-dimensional covariance matrices" (JMVA) and "Honey, I shrunk the sample covariance matrix" (JPM); Jagannathan and Ma (2003); Kelly, Pruitt, Su (2019) full text.

## 11. Sources

**Read in full or in the parts named**
- Gu, S., Kelly, B. and Xiu, D. (2020), "Empirical asset pricing via machine learning", RFS 33(5), 2223-2273 [FT]. https://www.aqr.com/-/media/AQR/Documents/Journal-Articles/Empirical-Asset-Pricing-in-Machine-Learning.pdf (open-access copy); NBER w25398. Tier 1.
- Kozak, S., Nagel, S. and Santosh, S. (2020), "Shrinking the cross-section", JFE 135(2), 271-292 [FT-skim, working paper]. https://www.nber.org/papers/w24070 ; copy at https://memento.epfl.ch/public/upload/files/PaperNagel.pdf. Tier 1.
- Ledoit, O. and Wolf, M. (2003), "Improved estimation of the covariance matrix of stock returns with an application to portfolio selection", JEF 10, 603-621 [FT]. https://uzh.ch/cmsssl/econ/dam/jcr:ffffffff-935a-b0d6-ffff-ffff9961f70f/jef.pdf. Tier 1.
- Ledoit, O. and Wolf, M. (2017), "Nonlinear shrinkage of the covariance matrix for portfolio selection: Markowitz meets Goldilocks", RFS 30(12), 4349-4388 [FT-skim]. https://www.uzh.ch/cmsssl/econ/dam/jcr:ee86799b-f478-4495-b6c5-9e3ee0b07a51/rfs_2017.pdf. Tier 1.
- Fan, J., Liao, Y. and Mincheva, M. (2013), "Large covariance estimation by thresholding principal orthogonal complements", JRSS-B 75(4) [FT-skim]. https://arxiv.org/abs/1201.0175. Tier 1.
- Blitz, D., Huij, J. and Martens, M. (2011), "Residual momentum", JEF 18(3), 506-521 [FT, accepted manuscript]. https://repub.eur.nl/pub/22252/ResidualMomentum-2011.pdf. Tier 1.
- Hou, K., Xue, C. and Zhang, L., "Replicating anomalies" and the other items quoted via `expected-returns.md` and `signal-lab-candidates.md` [REPO].

**Abstract, listing or summary only**
- Lewellen, J. (2015), Critical Finance Review 4(1), 1-44. https://econpapers.repec.org/RePEc:now:jnlcfr:104.00000024 ; publisher page returned 403. [ABS]
- Kelly, B., Pruitt, S. and Su, Y. (2019), "Characteristics are covariances", JFE 134(3), 501-524. https://econpapers.repec.org/RePEc:eee:jfinec:v:134:y:2019:i:3:p:501-524 ; NBER w24540. [ABS]
- Green, J., Hand, J. and Zhang, X. (2017), RFS 30(12), 4389-4436. https://econpapers.repec.org/RePEc:oup:rfinst:v:30:y:2017:i:12:p:4389-4436. [ABS, via search summaries]
- Daniel, K. and Titman, S. (1997), JF 52(1), 1-33. https://econpapers.repec.org/RePEc:bla:jfinan:v:52:y:1997:i:1:p:1-33 ; NBER w5604. [ABS]
- Fama, E. and French, K. (2020), RFS 33(5), 1891-1926. https://econpapers.repec.org/RePEc:oup:rfinst:v:33:y:2020:i:5:p:1891-1926. [ABS and a Chicago Booth summary]
- Chan, L., Karceski, J. and Lakonishok, J. (1999), RFS 12(5), 937-974. https://www.nber.org/papers/w7039. [ABS]
- Huij, J. and Lansdorp, S. (2017); Ehsani, S. and Linnainmaa, J. (2022): [SEC] via a search summary of the Journal of Empirical Finance listing.
- Gregory, A., Tharyan, R. and Christidis, A. (2013), JBFA 40(1-2), 172-214. https://ore.exeter.ac.uk/repository/handle/10036/86955.

**Data** (read 2026-12-12): Ken French Data Library, https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html and `Data_Library/f-f_5developed.html` (region definitions); AQR datasets, https://www.aqr.com/Insights/Datasets (workbooks `Betting-Against-Beta-Equity-Factors-Monthly.xlsx`, `Quality-Minus-Junk-Factors-Monthly.xlsx`; GBR column coverage computed from the files); Northumbria, https://www.northumbria.ac.uk/.../risk-factors-for-the-uk/data-set/ (`monthlyfactors_062025.zip` header and ends read); Exeter, https://business-school.exeter.ac.uk/finance-accounting/research/famafrench/files/.

**Our checks (throwaway, assumed parameters in each docstring):** `spikes/m13-portfolio/fm_vs_ic_blend.py` (3.1, 3.2, 3.4), `factor_premia_check.py` (4), `residual_momentum_check.py` (5, 6, 8); the notebook toy in `notebooks/portfolio_guide.py`.
