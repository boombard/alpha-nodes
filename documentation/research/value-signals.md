# Value signals for a long-only monthly Europe + US book

## 1. Header

- **Date:** 2026-12-19 (TASK-272).
- **Method:** equity "cheapness" measures and how they should score candidates: `earnings_yield`, `pe`,
  `owner_earnings_yield`, `price_to_value` (and the sector ranks of the two yields).
- **Glossary ids:** `earnings-yield`, `pe`, `owner-earnings-yield`, `price-to-value` (also read: `owner-earnings`,
  `value-range`). **Code:** `alpha_nodes.valuation.valuation_on`, `alpha_nodes.nodes.valuation_calcs`,
  `alpha_nodes.nodes.signal_scores`, `alpha_nodes.nodes.fundamental_rank`, `runs/mvp_live.yaml`.
- **Use case:** long-only, about 20 names, rebalanced monthly by hand, GBP 40k sleeve on IG UK share dealing
  ([ig-dealing-costs.md](ig-dealing-costs.md): GBP 0 commission, about 0.7 % FX per side, 50 bps UK stamp duty, spreads
  assumed). Large and mid caps in GB, DE, NL, AT and the US. Free data only: yfinance (about 4 annual periods, not
  point-in-time, restated outside the US) and EDGAR for US point-in-time (TASK-180).
- **How the evidence was read.** [FT] full text read, [ABS] abstract or publisher page only, [SEC] secondary summary,
  [OURS] own check (commands in 3.5). The papers were taken from the user's Zotero "finance" collection and read in full
  where a text layer exists (round 4 added Novy-Marx and Velikov, Loughran and Wellman, Arnott et al., Novy-Marx 2013, Asness,
  Frazzini and Pedersen, and Fama and French's international five-factor paper). Papers still unread are in 9.
- **Order.** Sections 3 to 5 answer Questions 1 to 7 from the evidence before any code was read for this note's
  verdicts; our implementation (section 6) is read after them.

## 2. Verdict (summary)

| Measure | Verdict for this book |
|---|---|
| Earnings yield (annual net income / market cap) | **Usable as one tilt, not as a stand-alone signal; do not trust its present prior.** The value premium is real in the long run and international (Fama-French 1998, Asness et al. 2013, Jacobs-Mueller 2020) but is **statistically indistinguishable from zero since 2007 in every free series we could test** ([OURS], 3.5; the sign differs between the two UK sources). On Hou et al.'s 1967-2014 table `E/P` is one of the weaker price ratios (t 2.34, against 3.50 for operating cash flow-to-price and -3.12 for the enterprise multiple; not tested against each other), and in Loughran and Wellman's value-weighted deciles (US, 1963-2009) the E/P spread is 0.27 %/month against 0.51 for book-to-market [FT, 3.2]. No measured IC exists for it in our runs. |
| P/E | Same signal inverted; **do not score on it** (non-linear, undefined for losses). Context only. |
| Owner-earnings yield (3-year median, D&A-floored capex) | **No evidence for this exact form.** Cash-flow and earnings yields are in the literature (Hou et al.: `Cp` t 2.47, `Ocp` t 3.50 [FT]), but our owner-earnings proxy is our own. Lab-only until measured. |
| Price-to-value (no-growth band at 6 to 10 % yield) | **Not tradable as a signal.** It is an arbitrary yield hurdle (6 and 10 %, no growth term) applied to the 3-year median of owner earnings (`statements.py:223-251`). For positive owner earnings it equals 0.075 / `owner_earnings_yield` (the midpoint of OE/10 % and OE/6 % is 13.3 OE), a monotone transform of that yield, so it adds nothing to it, and it has no source. Context only (matches the existing stance rule). |
| Several measures together (Question 7) | **Two things are now separated.** (1) *Averaging several value ratios*: the evidence is about stability, not return (AQR: same mean, 20 % lower volatility for a five-measure composite, with five-year reversal in it [FT, tier 2]); our French check (US value-weighted) finds the three ratio factors correlate 0.73 to 0.92, a three-ratio composite has 8 % lower volatility than B/M, and **no benefit after 2007, when every single measure and the composite are negative** (3.7). (2) *Conditioning value on profitability or quality* is the better-evidenced combination and survives costs: Novy-Marx 2013 [FT]: value conditioned on gross profitability earns 0.54 %/month (t 5.01) against 0.40 (t 3.25) for plain HML, US 1963-2010; Novy-Marx and Velikov [FT]: a value-plus-profitability rank sum has a net spread of 0.77 %/month (t 4.82) after estimated trading costs against 0.42 (t 2.39) for value alone; Asness-Frazzini-Pedersen [FT]: the Sharpe-maximising blend of QMJ and HML is about 63/37 and has a Sharpe ratio of about 0.7 in the US and 0.9 globally. Our book already blends a profitability signal (`roic_pretax_mean`) with `earnings_yield`, which is the structure these papers support, but **neither the profitability measure (return on capital against gross profits-to-assets) nor the weights are the evidenced ones, and the post-2007 and non-US evidence for the combination is thin**. Our four fields are **two measures on one denominator** (`earnings_yield` and `owner_earnings_yield`), so there is nothing yet to compose; their gap only flags capex above depreciation or lumpy earnings, not leverage, intangibles or accounting. |
| Prior IC on `earnings_yield` (`runs/mvp_live.yaml:56-60`) | **Not supported.** The five values (0.0125, 0.0135, 0.0035, 0.0135, 0.0135) are copies of the `roic_pretax_mean` priors (lines 51-55), not a value-specific estimate. They give a signal with no measured support a weight in `mu` (up to `max_prior_weight` 0.4). Replace with a lab-measured IC (post-2009, sector-within-region ranking as used) or drop the signal from the blend until measured. |

**Measured (2026-12-22, TASK-286):** the value lab run measured the rank IC of these fields in US_broad on EDGAR point-in-time statements (2010-02 to 2026): `earnings_yield` 0.007 (h = 1) and 0.017 (h = 12), `owner_earnings_yield` 0.007 and 0.013, none passing Holm over the registered family of 4. Results, data limits and the per-signal verdicts: `value-lab-run.md`; registration: `value-lab-preregistration.md`.

**Resolved conclusions** (round 4: the full texts of all three papers were read; earlier versions of these were provisional):

- **Enterprise-value conclusion (Loughran-Wellman): partly corrected.** Confirmed: the enterprise multiple (EV over EBITDA) earns a factor premium of 0.44 %/month, 5.28 %/yr, against 0.42 for HML, is significant after the four-factor model, and the EM and HML factors correlate 0.81 (US, 1963-2009; Table 7 and text p. 17). **Corrected: it does not outperform book-to-market.** The paper says the two have "very similar average slope values" and that neither dominates (section on cross-sectional regressions); in value-weighted deciles the value-minus-growth spread is 0.51 %/month for book-to-market and for market leverage, 0.27 for E/P, 0.25 for D/P (Table 9, Panel B). Their strongest claim is that in value-weighted returns the EM factor explains the other value measures' alphas (Table 10, Panel B). The international extension is not in this paper (Walkshaeusl and Lobe, still unread). So the evidence for an enterprise measure is **as good as book-to-market, better than E/P and D/P in US value-weighted sorts**, not "better than all".
- **Low-turnover / cost conclusion (Novy-Marx-Velikov): confirmed, with limits.** Table 3 (value-weighted decile sorts on NYSE breakpoints, US, signals from 1963): value (book-to-market) gross 0.47 %/month (t 2.68), estimated trading cost 0.05 %/month, net 0.42 (t 2.39); the paper's abstract states most anomalies with under 50 % monthly turnover keep significant net spreads, and value is in the lowest-turnover group (Table 2, Panel A). Limits: US, long-short, costs from estimated effective spreads (no commission, no stamp duty, no FX, so far below our 0.7 % FX per side and 50 bps UK stamp duty), and capacity figures (about USD 21 to 51 billion for value) are irrelevant at GBP 40k.
- **Intangibles conclusion (Arnott et al.): confirmed for book-to-price, with two corrections.** Confirmed: US CRSP/Compustat, post-2007 (January 2007 to June 2020) HML -5.4 %/yr (t -2.00) against -3.2 (t -1.27) for the intangibles-adjusted iHML, a 2.2 %/yr gap, which cuts the drawdown from 54.8 % to 43.0 % (Table 3). Corrections: (a) the paper says revaluation explains **two-thirds** of the variance of HML, not "70 %" (text p. 8 and section on revaluation); (b) every definition underperformed after 2007 and **book-to-price is the worst**: earnings-to-price -2.2 %/yr (t -0.93), sales-to-price -1.0 (t -0.51), the B/P-E/P-S/P composite -3.6 (t -1.34), large-cap HML -6.2 (t -1.92) (Table 4). So the intangibles critique concerns the book measure, which we do not use. E/P was also negative after 2007, only less so, and that figure is for five-year averaged E/P with t -0.93 (indistinguishable from zero), so it does not show that our single-year `earnings_yield` was spared. Their E/P and S/P use **five-year averaged** earnings and sales, which is evidence for smoothing the numerator that our single-year `earnings_yield` lacks.

The headline: value is a **long-horizon, slowly varying, partly mis-measured** effect. A monthly book of 20 names should
not hope for a reliable one-month IC from it; its realistic role is a diversifier to momentum (negative correlation) and a
guard against the most expensive names, and the choice of measure matters more than the weight.

## 3. Evidence (Questions 1 to 7)

### 3.1 Q1. Do value premia exist in the US, UK and continental Europe, and since 2007?

- **Existence, international.** Fama and French (1998) find value beats growth in 12 of 13 major markets, a global
  high-minus-low book-to-market spread of 7.68 %/yr over 1975-95 [ABS, Journal of Finance 53(6)]. Asness, Moskowitz and
  Pedersen (2013) find a value premium in US, UK, continental Europe and Japan stocks, 1972-2011, with a consistent
  negative value-momentum correlation (about -0.60 on average) [FT, Journal of Finance 68(3); SSRN working paper read].
  Sharpe ratios of value and momentum both fell a little in the second half of their sample (1992-2011) [FT].
- **Robustness and decay.** Hou, Xue and Zhang (2020, RFS) replicate 447 anomalies with NYSE breakpoints and
  value-weighted returns (microcaps controlled) and find **64 % insignificant (85 % at t = 3)**; in the value-versus-growth
  family **37 of 68 fail**, among them debt-to-market, dividend yield and payout yield; the book-to-market decile survives
  but its q-factor alpha is 0.18 %/month (t = 1.15), loaded on the investment factor (1.33, t = 3.09) [FT]. Their
  Appendix A.2.9 defines earnings-to-price as annual earnings before extraordinary items over end-of-December market
  equity, non-positive earnings excluded, annual rebalance [FT]. Jacobs and Mueller (2020, JFE) study 241 anomalies in 39
  markets: **the US is the only market with a reliable post-publication decline**; elsewhere the return predictability
  persists, which they attribute to barriers to arbitrage [FT, tables and abstract]. Their per-anomaly rows for value in the
  UK, DE and NL were not extracted.
- **Since about 2007.** Arnott, Harvey, Kalesnik and Linnainmaa (2021, FAJ 77(1)) attribute the poor recent decade
  mainly to **revaluation**: changes in the valuation spread between value and growth explain two-thirds of the variance
  of HML (text, section on revaluation); the abstract adds that revaluation and value portfolios "explain the entire
  drawdown, with room to spare". Capitalising intangibles adds 2.2 %/yr post-2007 to the value factor (HML -5.4 %,
  iHML -3.2 %/yr, US, January 2007 to June 2020) [FT]. All value definitions underperformed in that window, book-to-price
  worst; E/P was also negative, -2.2 %/yr (t -0.93, not distinguishable from zero), sales-to-price -1.0 [FT, Table 4]. Their E/P uses five-year averaged earnings, so this is evidence for that form, not for a single-year `earnings_yield`. Lev and Srivastava (2022, Critical Finance Review 11(2)) reach a similar view from
  accounting deficiencies (growth in intangibles misclassifies glamour stocks) [SEC].
- **Regional evidence, Fama and French (international five-factor paper, SSRN 2015 draft; published JFE 2017) [FT].**
  Regions North America (US and Canada), Europe (including the UK, Germany, the Netherlands and Austria), Japan, Asia
  Pacific; July 1990 to October 2015. Average monthly factor returns (Table 1 Panel A): Europe HML 0.33 % (t 2.40), RMW 0.40 % (t 4.70);
  North America HML 0.21 % (t 1.13), RMW 0.35 % (t 2.52). The value premium is larger for small stocks (Europe HMLS 0.47 %,
  t 3.12; HMLB, big stocks, 0.20 %, t 1.14, both Table 1 Panel B; North America HMLB -0.01 %), and in the 5x5 size-B/M sorts North America has **no
  relation between B/M and returns among megacaps** while Europe and Asia Pacific keep it. The HML factors of Europe and North
  America correlate 0.61, the RMW factors 0.21. The five-factor model absorbs most patterns; for Europe the investment
  factor is redundant and MKT, HML and RMW do the work. Credibility: **high** on the regional factor facts (peer-reviewed
  authors, a data library we also use); the data are built by Dimensional (the authors consult for it) and end in 2015.
  **Agreement with our own French-library checks:** over the same window (July 1990 to October 2015) our series give
  Europe HML 0.336 %/month, Europe RMW 0.406, US HML 0.262 (their North America 0.21, which includes Canada) and
  Europe big value minus big growth 0.189 (their HMLB 0.20); the numbers agree because they are the same data, so this is
  a reproduction check, not independent confirmation. **Where they differ:** the paper stops in 2015, so it cannot show
  the post-2007 fade our extension to 2026 finds (3.5); its own sample is split at 1990, not 2007.
- **[OURS], Ken French regional data to October 2026 (3.5).** Gross, no costs: US HML **5.95 %/yr (NW t 1.93) before July
  2007 and -0.89 % (t -0.30) after**; Europe HML 7.69 % (t 2.59) before and **1.13 % (t 0.45) after**. The long-only
  big-value leg minus the market (Europe, "BIG HiBM" minus Mkt): 2.38 %/yr (t 1.74) before, 0.90 % (t 0.47) after; US
  2.92 % (t 1.16) before, 0.27 % (t 0.10) after. **No premium that is statistically distinguishable from zero since 2007
  in either region**; the factors' maximum drawdowns are in the 3.5 table.
- **UK separately [OURS, 3.5].** French publishes no UK-only file, but two free UK-only value series exist, from AQR and
  from Northumbria, and were run. AQR's GBR value factors (to 2026-10): `HML FF` **7.03 %/yr (t 1.82)
  before July 2007 and 4.58 % (t 1.74) after**; `HML Devil` (current price in the ratio, the Asness et al. convention)
  5.01 % (t 1.17) before and 3.20 % (t 0.93) after. Northumbria UK HML (to 2025-06): 5.55 % (t 1.84) before and
  **-2.09 % (t -0.70) after**. The two UK sources disagree on the sign after 2007 and none is significant, so **UK value
  since 2007 is not established either way**; the construction differs (AQR rebuilds the factors in its own pipeline, and
  the workbook's data-source tab, not read in detail, is the place to check; Northumbria follows the Fama-French recipe on
  UK data). Asness et al. include a UK sample to 2011 (UK value-momentum correlation -0.43 to -0.62, Table I) [FT].

**Reading.** The long-run premium is credible and not a US artefact. Post-2007 it is statistically absent in the free
US and Europe series and ambiguous in the UK (AQR positive, Northumbria negative, neither significant); the best-supported
reason (Arnott et al.) is revaluation and mis-measurement, not a proven end of value, but a 19-year zero is also what a
decayed premium looks like. **Trust: moderate for existence, low for the premium
being available over the next few years.**

### 3.2 Q2. Which measures of cheapness hold up?

- **Book-to-market** is the original measure but is the one hit by intangibles: it loads on the investment factor
  (Hou et al., above [FT]) and is distorted by intangible-heavy firms (Arnott et al. [FT]; Lev and Srivastava [SEC]).
  Capitalising R&D (and SG&A in Lev-Srivastava) repairs most of the post-2007 shortfall in those studies. We hold no book
  value measure (see 6), and yfinance book values for Europe are the same intangible-blind figure.
- **Price ratios compared, Hou et al. Table 4 [FT]** (high-minus-low decile, NYSE breakpoints, value-weighted, January
  1967 to December 2014, 576 months; % per month, Newey-West t; annual sorts unless "q" for quarterly accounts):

  | Ratio (Hou symbol) | Spread | t |
  |---|---|---|
  | Book-to-market `Bm` | 0.59 | 2.84 |
  | Earnings-to-price `Ep` | 0.47 | 2.34 |
  | Cash flow-to-price `Cp` (earnings + depreciation) | 0.49 | 2.47 |
  | Operating cash flow-to-price `Ocp` | 0.77 | 3.50 |
  | Sales-to-price `Sp` | 0.53 | 2.44 |
  | Enterprise book-to-price `Ebp` | 0.47 | 2.36 |
  | Enterprise multiple (EV/EBITDA) `Em`, high minus low | -0.59 | -3.12 |
  | Quarterly earnings-to-price `Epq 1` (1-month hold) / `Epq 12` | 0.98 / 0.49 | 5.08 / 2.93 |

  Dividend yield `Dp`, payout yield `Op`, debt-to-market `Dm` and net debt-to-price `Ndp` are insignificant (Table 3, text
  at 3.2.2). All the annual price ratios give 0.47 to 0.77 %/month with t between 2.3 and 3.5; whether those t-statistics differ from each
  other was not tested, so **no ratio is shown to be better than `Ep`**, only that `Ocp` and `Em` have the largest
  t-statistics. Two readings follow: `Ep` is a legitimate member of the family (its definition: 3.1), and the quarterly
  `Epq 1` row (t 5.08) says the freshness of the earnings figure matters: our annual figure is up to 15 months old
  (`valuation.py:32`). The sample ends in 2014, so it says nothing about 2007-2026 on its own.
- **Enterprise-value multiples** (EV/EBITDA; Hou's `Em`: enterprise value over operating income before depreciation,
  negative enterprise value or EBITDA excluded, Appendix A.2.20 [FT]; row in the table above): Loughran and Wellman (2011,
  JFQA 46(6), US non-financials, 1963-2009) find an enterprise multiple factor premium of 0.44 %/month (5.28 %/yr), similar to
  HML (0.42), with the two factors correlated 0.81; the multiple's cross-sectional slopes and book-to-market's are "very
  similar" and neither dominates; in value-weighted deciles the value-minus-growth spread is 0.51 %/month for book-to-market
  and market leverage, 0.27 for E/P, 0.25 for D/P, 0.21 for sales growth (Table 9 Panel B) [FT]. Walkshaeusl and Lobe
  extend it internationally [SEC, unread]. The relevant point is **leverage**: an equity yield mixes business cheapness
  with capital structure, while an enterprise measure (EBITDA over EV) is leverage-neutral. The evidence says the enterprise
  multiple is **as good as B/M and better than E/P in US value-weighted sorts**; it does not show it beats B/M.
- **Profitability-adjusted value [FT].** Novy-Marx (2013, JFE 108(1), US non-financials July 1963 to December 2010) shows
  gross profits-to-assets has about the power of book-to-market; the Spearman rank correlation of the two is about -0.18;
  profitable firms earn more despite higher valuation ratios; and among the largest stocks the profitability spread is
  0.26 %/month (t 1.88) against only 0.14 (t 0.95) for value, the two strategies correlated -0.58. Developed markets outside
  North America (including Great Britain, Germany, the Netherlands and Austria; Compustat Global, July 1990 to October 2009,
  Table 5): profitability spread 0.76 %/month (t 2.25), larger than the book-to-market spread 0.51 (t 2.12). Asness,
  Frazzini and Pedersen (2019, RAS 24(1)) define quality as profitability, growth and safety (a payout variant in 6.3) and
  find that QMJ earns 0.29 %/month (t 3.62) in the US, 1957-2016, and 0.38 (t 3.33) globally in 24 developed markets,
  1989-2016, with a negative HML loading (-0.37 US, -0.30 global) and positive alpha in all but one of 24 countries [FT].
  So cheapness is better read **together with quality**, not alone (3.3, 3.7).
- **Sector.** Within-sector or industry-adjusted ranking removes composition effects; our own earlier note argues the same
  ([sector-relative-quality.md](sector-relative-quality.md)); no source read here tests it for value in these markets.

**Reading.** Evidence supports (a) at least one price-ratio family, (b) enterprise value or other leverage-neutral
forms (as good as B/M, not shown better), (c) intangible adjustment for the book measure only, and smoothing of the earnings numerator (Arnott et al.), (d) combining with profitability. It does not support our price-to-value band.
**Trust: moderate** on the family, **low** on any specific ratio's superiority (most comparisons are US).

### 3.3 Q3. Interaction with quality and momentum

- **Momentum, the paper.** Asness et al. Table I [FT]: correlation of value and momentum returns, long-short top-minus-
  bottom-third portfolios, US -0.53, UK -0.43, Europe -0.52, Japan -0.60; for the signal-weighted factors -0.65, -0.62,
  -0.55, -0.64 (the text's "about -0.60" is the average of these factors). Their value ratio uses the **most recent
  price** (book value lagged six months), which they note makes the correlation more negative than with a lagged price
  [FT, sample text at p. 7]. The 50/50 combination has a higher Sharpe than either in every market they study [FT].
- **Momentum, ours [OURS, 3.5].** French HML uses the June-lagged price, and the correlations are weaker: US HML-UMD
  -0.20 (-0.34 after 2007), Europe HML-WML -0.31 (-0.46 after), big-value minus big-growth against momentum -0.26 US and
  -0.40 Europe. With AQR's UK series, `HML Devil` (current price) against UMD is -0.63 (-0.56 before 2007, -0.70 after),
  matching the paper's range. So the diversification depends on the value definition: **about -0.2 to -0.5 with a
  lagged-price ratio, about -0.6 with a current-price one.**
- **Quality.** Value and profitability are not the same bet: **[OURS]** Europe HML against RMW is **-0.59** (post-2007
  -0.75), US 0.32 (post-2007 0.05). Europe's profitability factor is positive and significant in both halves (3.67 %/yr,
  t 3.61 overall; 3.12 %, t 2.31 post-2007), the opposite pattern to value. The sources agree on the direction [FT]: Novy-Marx
  (2013) finds profitability and book-to-market negatively correlated (rank correlation about -0.18; large-cap strategy
  returns -0.58) and the two strategies "perform well together"; Asness, Frazzini and Pedersen find QMJ has a negative HML loading
  in the US and globally. Fama and French's regional factors show the same sign in Europe: HML and RMW both earn in
  1990-2015, and Europe's RMW is the more reliable (t 4.70 against 2.40).
- **Implication for a book that already scores momentum and `roic_pretax_mean`.** The existing two signals are
  profitability and momentum; value adds a third factor that diversifies the first two (negative correlation to both in
  Europe). It will, however, **pull candidates the opposite way from ROIC** (cheap names tend to be less profitable in
  Europe), so a naive blend partly cancels. Conditional effects are in the literature [FT]: controlling for gross profitability lifts
  HML from 0.40 %/month (t 3.25) to 0.54 (t 5.01) in the US (Novy-Marx 2013), and a value-plus-profitability rank
  sum is the best low-turnover strategy after costs (Novy-Marx and Velikov, 3.7), so **the book's blend of a profitability
  signal and a value signal is the structure the evidence supports**; the evidence uses gross profits-to-assets and comes mainly from the US (the only Europe evidence is a pooled
  ex-North America sample, 1990-2009), so the verdict is supported in the US, moderate in Europe; what it does not support is the particular
  profitability measure (ours is pre-tax return on invested capital, theirs gross profits over assets) or any weight. Not
  tested on our panel; see the proposed lab run.
  **Measured** (TASK-289, 2026-12-23): conditioning value on gross profitability, or a rank sum, was not shown to improve it on our panel at its power
  (`value-quality-run.md`; registration `value-quality-preregistration.md`).

### 3.4 Q4. Horizon, turnover and costs

- The classic evidence forms portfolios on annual accounts, rebalanced yearly (Hou's `Ep` is annual, rebalanced in June)
  [FT]; Hou also reports monthly-sorted variants at 1, 6 and 12-month holding periods for quarterly ratios, so the premium
  is not a one-month phenomenon. Value spreads **widen and revert slowly** (Asness et al. link them to arbitrageur
  capital) [FT]; Arnott et al.'s revaluation result is on a multi-year clock [FT].
- **Turnover is the cheap part.** A price-ratio signal changes through price moves (monthly) and through new filings
  (annual or half-yearly), so a held-name band is easy to run. Novy-Marx and Velikov (2016, RFS 29(1), US, from 1963)
  find that most anomalies with under 50 % monthly turnover keep significant net spreads when designed to limit costs, and
  that a buy/hold spread is the most effective cost mitigation; for value-weighted book-to-market deciles the cost is about
  0.05 %/month against a gross 0.47 (net 0.42, t 2.39), and their effective-spread cost model excludes commissions, stamp
  duty and FX [FT, Tables 2 and 3]. They also warn that equal-weighted results are inflated by costly small stocks.
- **Use case:** the cost drag is dominated by what the book already pays for momentum, not by value: about 0.7 % FX per side
  and 50 bps UK stamp duty ([ig-dealing-costs.md](ig-dealing-costs.md)). A value tilt that is stable between rebalances
  adds little turnover; a **one-month IC target for value is the wrong yardstick** (the evidence is for a 6 to 12-month
  and longer horizon).
- **Long-only.** Value's long-short premium comes from both legs; the long leg alone is what we hold. Our big-value leg
  minus market is 1.6 %/yr overall in both regions ([OURS], t about 0.8 to 1.3), smaller than the long-short factor,
  and statistically zero since 2007. **Use case:** the net, after costs, of a long-only value tilt on 20 names is small.

### 3.5 Q5. What can be measured with free data

[OURS] Free factor data, monthly to 2026-10 (Northumbria to 2025-06); splits at 2007-07-01; all gross of costs. Sources:
Ken French library (US and Europe 2x3 size/BE-ME portfolios, Europe 3 and 5 factors, Europe momentum, US `ff3`, `ff5`,
`mom`), AQR datasets page "Betting Against Beta: Equity Factors, Monthly" (tabs `HML FF`, `HML Devil`, `UMD`, column
`GBR`; terms: the workbook points to AQR's disclosures, no explicit research-use licence, so it was used here for a
check and kept in a temp directory, not in the repo), and Northumbria "Risk factors for the UK" (`monthlyfactors_062025.zip`;
terms unclear, same handling).

Reproduce (the code is below, nothing is kept in the repo):

```
S=~/.claude/skills/quant-research/scripts            # quant-research skill scripts
mkdir -p /tmp/vr/out && cd /tmp/vr
for n in 6_Portfolios_2x3 Europe_6_Portfolios_ME_BE-ME Europe_3_Factors Europe_5_Factors Europe_Mom_Factor; do
  uv run $S/french_data.py fetch $n --table 0 > out/$n.csv; done
S=$S uv run --with pandas python check.py                  # builds out/series.csv and prints the French correlations
# one column at a time, then: uv run $S/factor_stats.py one.csv --split 2007-07-01
cd /tmp/aqr   # AQR xlsx and the Northumbria zip downloaded here
uv run --with pandas --with openpyxl python uk_value.py   # builds uk_series.csv; stats and correlations as above
```

| Series (monthly, gross) | Start to 2007-06 mean/yr (NW t) | 2007-07 to end mean/yr (NW t) | Full (NW t) | Max drawdown | Worst month |
|---|---|---|---|---|---|
| US HML (French, from 1990-07) | 5.95 % (1.93) | -0.89 % (-0.30) | 2.31 % (1.04) | -57.8 % | 2020-03 -13.9 % |
| Europe HML (French, from 1990-07) | 7.69 % (2.59) | 1.13 % (0.45) | 4.20 % (2.06) | -50.9 % | 2020-03 -11.3 % |
| US big value minus big growth | 3.40 % (1.12) | -1.56 % (-0.44) | 0.76 % (0.31) | -65.0 % | 2020-03 -18.3 % |
| Europe big value minus big growth | 5.85 % (2.26) | 0.13 % (0.04) | 2.81 % (1.29) | -61.1 % | 2020-03 -14.5 % |
| US big value minus market | 2.92 % (1.16) | 0.27 % (0.10) | 1.51 % (0.80) | -49.8 % | 2020-03 -14.0 % |
| Europe big value minus market | 2.38 % (1.74) | 0.90 % (0.47) | 1.59 % (1.31) | -38.4 % | 2020-03 -7.8 % |
| Europe RMW (profitability) | 4.30 % (2.84) | 3.12 % (2.31) | 3.67 % (3.61) | -19.6 % | 2022-01 -5.4 % |
| **UK** AQR GBR `HML FF` (from 1988-07) | 7.03 % (1.82) | 4.58 % (1.74) | 5.79 % (2.45) | -47.4 % | 2000-02 -15.3 % |
| **UK** AQR GBR `HML Devil` (from 1988-07) | 5.01 % (1.17) | 3.20 % (0.93) | 4.10 % (1.48) | -59.5 % | 2000-02 -18.8 % |
| **UK** Northumbria HML (from 1980-07, to 2025-06) | 5.55 % (1.84) | -2.09 % (-0.70) | 2.49 % (1.13) | -65.8 % | 2000-02 -18.5 % |
| UK AQR GBR UMD (momentum, from 1987-01) | 12.84 % (3.46) | 11.89 % (2.71) | 12.38 % (4.35) | -53.9 % | 2009-04 -34.2 % |

Monthly correlations (Pearson, full overlap; French sample from 1990-11):

| Pair | Full | To 2007-06 | From 2007-07 |
|---|---|---|---|
| US HML with US UMD | -0.20 | -0.04 | -0.34 |
| Europe HML with Europe WML | -0.31 | -0.13 | -0.46 |
| US big value minus growth with UMD | -0.26 | -0.09 | -0.39 |
| Europe big value minus growth with WML | -0.40 | -0.20 | -0.53 |
| US HML with US RMW | 0.32 | 0.57 | 0.05 |
| Europe HML with Europe RMW | -0.59 | -0.38 | -0.75 |
| UK AQR `HML Devil` with GBR UMD | -0.63 | -0.56 | -0.70 |

Not used: the Northumbria RMW column has a negative mean (-1.95 %/yr, t -1.50) against +3.67 % for French Europe RMW, a
sign difference this note could not explain from the file's header, so it is not reported as evidence.

Code used (throwaway; run from the directories above):

```python
# check.py: French series and correlations (needs S set as above)
import os
import pandas as pd
o="/tmp/vr/out/"
rd=lambda n:pd.read_csv(o+n+".csv",index_col=0,parse_dates=True)
us=rd("6_Portfolios_2x3"); eu=rd("Europe_6_Portfolios_ME_BE-ME")
f3=rd("Europe_3_Factors"); f5=rd("Europe_5_Factors"); wml=rd("Europe_Mom_Factor")
import subprocess,io
us3=pd.read_csv(io.StringIO(subprocess.run(["uv","run",os.environ["S"]+"/french_data.py","fetch","ff3"],capture_output=True,text=True).stdout),index_col=0,parse_dates=True)
us5=pd.read_csv(io.StringIO(subprocess.run(["uv","run",os.environ["S"]+"/french_data.py","fetch","ff5"],capture_output=True,text=True).stdout),index_col=0,parse_dates=True)
umd=pd.read_csv(io.StringIO(subprocess.run(["uv","run",os.environ["S"]+"/french_data.py","fetch","mom"],capture_output=True,text=True).stdout),index_col=0,parse_dates=True)
def norm(df): df=df.copy(); df.index=df.index.to_period("M").to_timestamp("M"); return df
us,eu,f3,f5,wml,us3,us5,umd=map(norm,[us,eu,f3,f5,wml,us3,us5,umd])
s={}
s["US_HML"]=us3["HML"]; s["EU_HML"]=f3["HML"]
s["US_bigVminusG"]=us["BIG HiBM"]-us["BIG LoBM"]; s["EU_bigVminusG"]=eu["BIG HiBM"]-eu["BIG LoBM"]
s["US_bigV_excess_mkt"]=us["BIG HiBM"]-(us3["Mkt-RF"]+us3["RF"])
s["EU_bigV_excess_mkt"]=eu["BIG HiBM"]-(f3["Mkt-RF"]+f3["RF"])
s["US_RMW"]=us5["RMW"]; s["EU_RMW"]=f5["RMW"]
s["US_UMD"]=umd.iloc[:,0]; s["EU_WML"]=wml["WML"]
d=pd.DataFrame(s)
d.loc["1990-07":].to_csv("/tmp/vr/out/series.csv")
for a,b in [("US_HML","US_UMD"),("EU_HML","EU_WML"),("US_HML","US_RMW"),("EU_HML","EU_RMW"),("US_bigVminusG","US_UMD"),("EU_bigVminusG","EU_WML")]:
    x=d.loc["1990-11":,[a,b]].dropna()
    print(a,b,"corr all %.2f"%x.corr().iloc[0,1],"pre07 %.2f"%x[:"2007-06"].corr().iloc[0,1],"post07 %.2f"%x["2007-07":].corr().iloc[0,1])
```

```python
# uk_value.py: AQR GBR and Northumbria series
"""UK value check for documentation/research/value-signals.md (3.5b). Throwaway; data in a temp dir, not the repo."""
import pandas as pd
A = "Betting-Against-Beta-Equity-Factors-Monthly.xlsx"   # https://www.aqr.com/Insights/Datasets, "Betting Against Beta: Equity Factors, Monthly"
def aqr(sheet, col):
    d = pd.read_excel(A, sheet, header=18).set_index("DATE")
    d.index = pd.to_datetime(d.index, format="%m/%d/%Y") + pd.offsets.MonthEnd(0)
    return d[col].dropna().astype(float)
s = {"GBR_HML_Devil": aqr("HML Devil", "GBR"), "GBR_HML_FF": aqr("HML FF", "GBR"), "GBR_UMD": aqr("UMD", "GBR"),
     "USA_HML_Devil": aqr("HML Devil", "USA")}
nb = pd.read_csv("nb/monthlyfactors.csv")   # Northumbria UK factors, monthlyfactors_062025.zip
nb.index = pd.PeriodIndex(nb.pop("month").str.replace("m", "-"), freq="M").to_timestamp("M")
s["NB_UK_HML"], s["NB_UK_RMW"] = nb["hml"], nb["rmw"]
pd.DataFrame(s).to_csv("uk_series.csv")
```

Caveats: the French "big" is above the NYSE (US) or regional median, bigger than our large and mid caps floor
(USD 300 m) but the same direction; book-to-market is the sort variable, **not** earnings yield, so this tests the value
premium, not our measure; French Europe includes the UK; AQR's and Northumbria's constructions differ from French's and
from each other (universe, breakpoints, price lag), which is a candidate reason for the UK sign disagreement and was not
tested; no sector-neutral or cost-adjusted series; a regional factor t-stat from 232 months has wide error bars (a 1 %/yr
true premium would not be detected).

**What our own data can measure.** The lab ranks signals by rank IC with Newey-West t (design/finance/evaluation.md,
Signal lab). yfinance fundamentals give about four annual periods, **not point-in-time, with restatement look-ahead
outside the US** (task Context), so a lab run on the whole panel is feasible for the **2020s only** and non-US results would
be optimistic. EDGAR (TASK-180) gives a US point-in-time panel back further. Free data can therefore measure **US value
reliably, GB/DE/NL/AT only roughly**. **Couldn't check:** a point-in-time European (including UK) value IC over 2009-2026 (would need a
point-in-time fundamentals feed, which the no-paid-data rule excludes).

### 3.6 Q6. Should AI judgement of valuation have a role?

- **Look-ahead is the blocker for backtests, not for live use.** Lopez-Lira, Tang and Zhu (2025, working paper) show LLMs
  recall exact economic and financial values from before their knowledge cutoff and that instructions or masking do not
  prevent it [ABS, arXiv 2504.14765]; Glasserman and Lin (2023, arXiv 2309.17322) separate look-ahead bias from a
  "distraction" effect for sentiment strategies and find larger firms, which the model knows best, are most affected
  [ABS]. Our own live probe agrees ([m11-ai-momentum-demo.md](m11-ai-momentum-demo.md): year-within-one 19 % against
  10.8 % chance, "not backtest-valid").
- **Consequences.** (a) An AI "valuation" lens cannot be replayed over history, so its stance has **no measurable IC and
  cannot enter `mu`**, which agrees with the hard rule that AI nodes never produce numbers used in scoring. (b) Its
  defensible role is the one the stance rule already gives: read the deterministic yields **against the business** (is the
  low P/E a cyclical peak, a leveraged equity stub, an intangible-heavy firm whose book value misleads) and raise
  flags, as context. (c) Model memory of prices makes it a poor *forecaster* of cheapness for names it knows well, which is
  most of a large-cap screen.
- **Trust: low-moderate** (the sources read are abstracts; the conclusion rests on logic plus our own probe).

### 3.7 Q7. Do several value measures together add anything over one?

- **Composites.** Asness, Frazzini, Israel and Moskowitz (2015, JPM 42(1), full text read) argue that value is best
  measured by a composite: they use Ken French's HML-style portfolios (top 30 % minus bottom 30 %, US) sorted on
  book-to-market, earnings-to-price, cash flow-to-price, dividend yield and negative five-year return, and report that an
  equal-weighted composite of the five has about the same average return as book-to-market, **20 % lower volatility** and a
  modestly higher Sharpe ratio, at a correlation of 0.9 with HML. They also say the ratio-based measures are more robust
  than dividend yield and past returns, and that a composite of just B/M, E/P and CF/P earned an average 4.5 %/yr with a
  Sharpe ratio of 0.48 [FT; the exhibit itself is a graphic, the numbers are from the text]. Their argument for
  composites is **noise and selection**: each measure has accounting error, and picking whichever worked best in sample
  is data mining; they claim no single measure is demonstrably better and that a composite is usually the most robust
  choice. They cite Frazzini et al. (2013) and Israel and Moskowitz (2013) for the same result [not read]. Credibility:
  **moderate** (a peer-reviewed practitioner journal, authors from a firm that sells value products; the composite's
  construction and the sample, 1951 to 2014, are in the paper's exhibit and not fully reproduced in the text).
- **Single measures are largely the same bet.** The same exhibit calls the portfolios "highly correlated" [FT]. Hou et al.
  find book-to-market, earnings-to-price, cash flow-to-price, sales-to-price and enterprise book-to-price all significant
  at 0.47 to 0.77 %/month in the same sample (3.2) [FT]; they do not test them against each other. International: Fama
  and French (1998) classify by book-to-market, earnings-to-price and cash flow-to-price and find the premium across
  markets [ABS]; Walkshaeusl and Lobe find the enterprise multiple works in 40 non-US markets and is not just a repackaged
  book-to-market effect [SEC from search summary].
- **Measures that condition one another.** Piotroski and So (2012, RFS 25(9)) classify value and glamour firms by whether
  the multiple (book-to-market) agrees with fundamental strength (an accounting score) and find that the value/glamour
  return and later earnings-expectation revisions are concentrated among firms where the **multiple and the fundamentals
  disagree** (cheap with strong fundamentals, or expensive with weak) and absent where they agree [ABS]. The profitability
  side is now read in full: **Novy-Marx (2013)** [FT] double-sorts US stocks (July 1963 to December 2010, NYSE breakpoints) on
  book-to-market and gross profits-to-assets; the average value spread across profitability quintiles is 0.68 %/month and
  exceeds the unconditional 0.41 in every book-to-market quintile, and an HML conditioned on profitability (HML9GP) earns
  0.54 %/month (t 5.01) against 0.40 (t 3.25) for HML, with a large information ratio relative to the Fama-French factors; a
  large-cap rank-sum strategy (the 150 stocks with the best combined ranks among the 500 largest) earns 0.62 %/month at a
  Sharpe ratio of 0.74 with about one third turnover a year. **Asness, Frazzini and Pedersen (2019)** [FT] build "quality at a
  reasonable price" (QARP) by combining quality and value signals and find the Sharpe-maximising combination of QMJ and HML puts
  about 63 % (US) and 62 % (global) on QMJ, with a Sharpe ratio of about 0.7 (US) and 0.9 (global) (stated in the text of the QARP section, not a table cell), "naturally higher than
  either quality or value alone", because quality helps avoid "value traps". **Novy-Marx and Velikov (2016)** [FT] test the
  combination net of estimated costs (US, from 1963): value alone gross 0.47 %/month (t 2.68), net 0.42 (t 2.39); the
  value-profitability rank sum (ValProf) gross 0.82 (t 5.18), net 0.77 (t 4.82), net four-factor alpha 0.49 (t 3.93); Piotroski's
  F-score on its own is not significant (net 0.09, t 0.45); adding profitability to value-plus-momentum nearly doubles the
  net spread (from 51 to 99 bp/month). They caution that inference on combination strategies from standard tests is biased
  (footnote 5, citing Novy-Marx 2015). International: Novy-Marx finds profitability's spread larger than value's in developed
  markets outside North America (0.76 against 0.51 %/month, 1990-2009, including GB, DE, NL, AT); Walkshaeusl (2020) on
  Piotroski's score and Tikkanen and Aijo for Europe stay [SEC]. This is a **value-and-quality** interaction rather than a
  disagreement between two value measures; section 3.3 covers the correlations. Credibility: **high** for the existence of the
  gain (three peer-reviewed full texts, one of them with costs), **moderate** for its size for us (US, long-short or large
  rank-sum, 1963-2013 data, gross profitability not return on capital, no post-2007 split in the tables read).
- **What a disagreement between value measures could tell you.** The literature supports three readings, each with a
  caveat; none is tested for the markets and sizes here.
  1. *Accounting quality.* A stock cheap on cash flow-to-price but expensive on earnings-to-price (or the reverse) has a
     large accruals component. Sloan (1996, The Accounting Review 71(3)) finds that prices fixate on the earnings total and
     that persistence depends on the cash and accrual split [ABS]. The modern replication is mixed: in Hou et al. total
     accruals `Ta` is insignificant (-0.23 %/month, t -1.63), while operating accruals `Oa` (-0.27, t -2.13), percent
     total accruals `Pta` (-0.42, t -3.00) and discretionary accruals `Dac` (-0.36, t -2.73) are significant [FT].
  2. *Leverage.* An equity yield and an enterprise yield differ for a levered firm. Debt-to-market `Dm` and net debt-to-price
     `Ndp` are insignificant as stand-alone sorts [FT]; the enterprise multiple `Em` is significant (t -3.12) [FT]. No
     source read tests the gap between the two measures as a signal (our reasoning, not a finding).
  3. *Intangibles.* A stock expensive on book-to-market but cheap on earnings or cash flow is the pattern Arnott et al. and
     Lev and Srivastava describe for intangible-heavy firms whose book value is understated [FT for Arnott et al.; SEC for Lev and Srivastava]; capitalising intangibles
     is the proposed cure, not a comparison of the ratios.
- **Does combining add predictive information after costs?** For **averaging several value ratios**, evidence for a
  stock-level composite beating the best single measure out of sample is **thin**: AQR's claim is about stability and
  volatility, not a higher mean, and Arnott et al.'s own B/P-E/P-S/P composite did worse than E/P or S/P alone after 2007
  (-3.6 against -2.2 and -1.0 %/yr, driven by B/P) [FT]. For **conditioning value on profitability or quality**, the evidence
  is stronger and survives costs in the US (net 0.77 against 0.42 %/month, Novy-Marx and Velikov [FT]). Costs: both change
  slowly (annual accounts and monthly prices), turnover is low, and none of the sources prices a combination for a retail
  long-only book with stamp duty and FX.
  **Use case:** at about 20 names the composite's noise reduction is visible only if the measures are different
  (different numerators); the next quick check shows the factor-level returns of the ratio-based measures are highly correlated, but cannot show the stock-level overlap.

**Quick check [OURS]** (French US portfolios formed on B/M, E/P, CF/P and D/P, value-weighted, NYSE breakpoints, monthly
1951-07 to 2026-10; code below; US only: French publishes no equivalent file for Europe or the UK). Spread = top 30 % minus
bottom 30 % of the measure; composite = equal-weighted average of the three spreads' returns (B/M, E/P, CF/P), a
**portfolio-level proxy** for a stock-level composite score, which this data cannot build.

| Spread (mean %/yr, Sharpe) | 1951-07 to 1990-06 | 1990-07 to 2007-06 | 2007-07 to 2026-10 | Full (NW t) | Full vol %/yr |
|---|---|---|---|---|---|
| B/M | 4.85, 0.51 | 4.68, 0.48 | -1.58, -0.11 | 3.16 % (2.19) | 10.9 |
| E/P | 6.63, 0.67 | 5.72, 0.58 | -2.04, -0.17 | 4.20 % (3.01) | 10.5 |
| CF/P | 5.70, 0.58 | 3.65, 0.35 | -2.49, -0.21 | 3.14 % (2.37) | 10.6 |
| D/P | 1.97, 0.17 | 1.38, 0.12 | -1.51, -0.11 | 0.94 % (0.64) | 12.1 |
| Composite of B/M, E/P, CF/P | 5.73, 0.62 | 4.68, 0.51 | -2.04, -0.17 | 3.50 % (2.65) | 10.0 |
| Long-only leg, top 30 % minus market: B/M | 4.05, 0.60 | 3.99, 0.52 | 0.13, 0.01 | 3.03 % (2.80) | 8.1 |
| Long-only leg: E/P | 4.93, 0.77 | 4.80, 0.60 | -0.75, -0.09 | 3.44 % (3.46) | 7.3 |
| Long-only leg: CF/P | 4.07, 0.67 | 3.18, 0.38 | -0.85, -0.10 | 2.61 % (2.91) | 7.3 |
| Long-only leg: composite | 4.35, 0.75 | 3.99, 0.55 | -0.49, -0.06 | 3.03 % (3.27) | 6.9 |

Newey-West t-statistics, 2007-07 to 2026-10: spreads B/M -0.45, E/P -0.74, CF/P -0.94, D/P -0.47, composite -0.73; long-only
legs B/M 0.05, E/P -0.42, CF/P -0.48, composite -0.26. Spread volatility in the same period: B/M 13.9, E/P 12.1, CF/P 11.9,
composite 11.8 %/yr; before 1990: B/M 9.5, E/P 9.9, CF/P 9.9, composite 9.2.

Correlations of the four spreads (monthly): full sample B/M-E/P 0.80, B/M-CF/P 0.77, E/P-CF/P 0.89, D/P with the others
0.62 to 0.69; 1990-07 to 2007-06 0.75 to 0.82 for the three ratios; **2007-07 to 2026-10 0.73 to 0.92** (B/M-E/P 0.82,
E/P-CF/P 0.92), D/P 0.48 to 0.67.

Reading: (a) the three ratio-based value factors are **one bet** (correlation 0.73 to 0.92 in every sub-period), so averaging
them cannot diversify much; (b) the composite is never the best measure and rarely the worst, and its volatility gain is small (full sample 10.0 against 10.9 for B/M, 8 % lower, and 10.5 for E/P): before 1990 its Sharpe
(0.62) is above B/M (0.51) and CF/P (0.58) and below E/P (0.67), and in 1990 to 2007 (0.51) above B/M (0.48) and CF/P (0.35) and below E/P (0.58); (c) **after
2007 every spread, including the composite, is negative** (-1.5 to -2.5 %/yr, t -0.45 to -0.94), so these US
value-weighted sorts give no support to *any* value measure or composite since then (for the long-only leg the composite is
-0.49 %/yr against the market, versus +0.13 for B/M alone and -0.75 for E/P, all with |t| below 0.5, so the composite neither
helped nor hurt the long leg beyond noise);
(d) D/P is weaker throughout (0.94 %/yr, t 0.64), consistent with AQR's remark that dividend yield is a weaker measure.
This agrees with section 3.5 (value-weighted French 2x3 "big" legs) and does not depend on which of these measures is used.
**Limits of the claim.** (i) AQR's composite includes five-year reversal, which is less correlated with the three ratios than
they are with each other; with the ratios at 0.73 to 0.92, a three-ratio composite can gain little from diversification, so
**AQR's 20 % volatility reduction probably comes mostly from the reversal measure**, which this check does not test (French's
D/P sort is included in the table but not in the composite, and there is no reversal sort). (ii) Averaging spread returns at
portfolio level cannot show what a stock-level composite would do: stocks that look cheap on one ratio and not another
average out in a stock-level score, which is where the hoped-for gain lives, so the high factor-level correlations limit,
but do not prove, the claim that our measures are mostly not different.
**Couldn't check:** (i) a stock-level composite or two-way (B/M by E/P, value by accruals) sorts, which need stock-level
data (CRSP/Compustat or our own panel); (ii) Europe or UK by measure (no free files); (iii) the signal-lab IC of a composite
against single measures with our sector-relative ranking.

**Trust for Question 7: moderate** that a composite of independent measures is the more robust way to measure value (one
tier-2 source read in full, the logic is sound, our check does not contradict it before 1990); **low** that it adds return after costs
for this book; **moderate-high** that conditioning value on profitability or quality adds return after costs in the US (three full texts, one with a cost model) and **moderate** that it carries over to Europe (profitability is the larger spread outside North America in Novy-Marx's 1990-2009 sample, and Europe's RMW is reliable in Fama and French) ; **low** on the accounting-quality, leverage and intangibles disagreement readings (abstracts, a mixed
replication, no direct test).

Code used (the `S` variable and `/tmp/vr/out` as in 3.5; the four CSVs come from `french_data.py fetch
Portfolios_Formed_on_BE-ME / Portfolios_Formed_on_E-P / Portfolios_Formed_on_CF-P / Portfolios_Formed_on_D-P --table 0`; the
mean, Sharpe and NW t come from `factor_stats.py --split 1990-07-01 --split 2007-07-01` on each column of `spread.csv`):

```python
"""Value measures against each other (note section 3.7): French US portfolios sorted on B/M, E/P, CF/P, D/P (value-weighted)."""
import pandas as pd, subprocess, io, os
o = "/tmp/vr/out/"
names = {"BM": "Portfolios_Formed_on_BE-ME", "EP": "Portfolios_Formed_on_E-P", "CFP": "Portfolios_Formed_on_CF-P", "DP": "Portfolios_Formed_on_D-P"}
raw = {k: pd.read_csv(o + v + ".csv", index_col=0, parse_dates=True) for k, v in names.items()}
ff3 = pd.read_csv(io.StringIO(subprocess.run(["uv", "run", os.environ["S"] + "/french_data.py", "fetch", "ff3"], capture_output=True, text=True).stdout), index_col=0, parse_dates=True)
def me(df): df = df.copy(); df.index = df.index.to_period("M").to_timestamp("M"); return df
raw = {k: me(v) for k, v in raw.items()}; ff3 = me(ff3)
mkt = ff3["Mkt-RF"] + ff3["RF"]
spread = pd.DataFrame({k: v["Hi 30"] - v["Lo 30"] for k, v in raw.items()})   # HML-style: top 30 % minus bottom 30 % of the measure
spread["COMP3"] = spread[["BM", "EP", "CFP"]].mean(axis=1)                    # equal-weight average of the three spreads' returns
spread["COMP4"] = spread[["BM", "EP", "CFP", "DP"]].mean(axis=1)
long = pd.DataFrame({k: v["Hi 30"] - mkt for k, v in raw.items()})           # long-only leg minus the market
long["COMP3"] = long[["BM", "EP", "CFP"]].mean(axis=1)
spread = spread.loc["1951-07":].dropna(); long = long.loc["1951-07":].dropna()
spread.to_csv(o + "spread.csv"); long.to_csv(o + "long.csv")
for lab, d in [("spread", spread), ("long-minus-market", long)]:
    for a, b in [("1951-07", "1990-06"), ("1990-07", "2007-06"), ("2007-07", "2026-10")]:
        x = d.loc[a:b]; print(lab, a, b, len(x), "mean/yr", (x.mean() * 12 * 100).round(2).to_dict(), "sharpe", (x.mean() / x.std() * 12 ** .5).round(2).to_dict())
for a, b in [("1951-07", "2026-10"), ("1990-07", "2007-06"), ("2007-07", "2026-10")]:
    print("corr", a, b); print(spread.loc[a:b, ["BM", "EP", "CFP", "DP"]].corr().round(2))
```

## 4. Practical caveats (general)

- Hou et al. show that microcaps inflate many anomaly results in general [FT]. That is one possible reading of the weak
  post-2007 "big" numbers in 3.5, but not a demonstrated one: the French "big" legs are not our screen (they are the
  above-median half of the market), and a decay of the premium since 2007 explains the same numbers equally well. This
  note cannot separate the two.
- Value crashes when growth leads (March 2020: -13.9 % in one month for US HML and -11.3 % for Europe HML; maximum drawdowns in the 3.5 table, [OURS]); it is a **regime-dependent** premium
  with multi-decade underperformance spells.
- An earnings measure on low-quality statements (negative revenue, per-row scale errors) is a known failure of this data
  ([quality-value-claims-audit.md](quality-value-claims-audit.md)); `Ep` inherits it.

## 5. Credibility of the sources

| Source | Status | Read | Trust and why |
|---|---|---|---|
| Hou, Xue, Zhang (2020), Replicating anomalies, RFS 33(5), 2019-2133 | Peer-reviewed, tier 1 | Full text (SSRN manuscript: sections 3.2.2 and 5, Tables 3 and 4 rows for the value ratios, Appendix A.2.9, A.2.12, A.2.20, A.2.24) | **High** on replication method; single US sample, excludes microcaps by design |
| Asness, Moskowitz, Pedersen (2013), Value and Momentum Everywhere, JF 68(3) | Peer-reviewed, tier 1 | Full text (SSRN WP 12-53 version, Tables I and VII, sample text) | **High** on cross-market sign and negative correlation; sample ends 2011; authors' firm sells these factors |
| Jacobs, Mueller (2020), Anomalies across the globe, JFE | Peer-reviewed, tier 1 | Full text (accepted manuscript; abstract, method, tables only skimmed) | **Moderate-high**: 39 markets; value rows by country not extracted |
| Novy-Marx, Velikov (2016), A taxonomy of anomalies and their trading costs, RFS | Peer-reviewed, tier 1 | **Full text [FT]** (RFS published and NBER versions; Table 3 and abstract numbers) | **High** for US long-short, effective-spread costs; no commission, stamp duty or FX; Europe not covered |
| Fama, French (1998), Value versus growth, JF 53(6) | Peer-reviewed, tier 1 | Abstract and secondary summaries | **Moderate** (old sample 1975-95) |
| Arnott, Harvey, Kalesnik, Linnainmaa (2021), FAJ 77(1) | Practitioner-academic, tier 2 | **Full text [FT]** (Tables 3 and 4) | **Moderate-high**; US only; authors from a smart-beta manager |
| Lev, Srivastava (2022), Critical Finance Review 11(2) | Peer-reviewed, tier 2 | Secondary summary | **Moderate**, same direction as Arnott et al. |
| Loughran, Wellman (2011), JFQA 46(6) | Peer-reviewed, tier 1 | **Full text [FT]** (US non-financials 1963-2009; Tables 7, 9, 10) | **Moderate-high**; US only, the international extension is not in the paper |
| Novy-Marx (2013), The other side of value, JFE 108(1) | Peer-reviewed, tier 1 | **Full text [FT]** (US 1963-2010; Table 5 developed ex-North America 1990-2009) | **High** (widely replicated); Europe only inside a pooled ex-North America sample |
| Asness, Frazzini, Pedersen (2019), Quality minus junk, RAS 24(1) | Peer-reviewed, tier 1 | **Full text [FT]** (RAS published and SSRN 2017 draft) | **Moderate-high** (authors' firm; 24 countries, no Europe-only cut) |
| Fama, French (2017), International tests of a five-factor asset pricing model, JFE 123(3) | Peer-reviewed, tier 1 | **Full text [FT]** (SSRN 2015 draft; Table 1) | **High** on regional facts; Europe incl. UK, DE; sample ends October 2015 |
| Lopez-Lira, Tang, Zhu (2025), The Memorization Problem | Working paper, tier 3 | Abstract | **Moderate** for the claim that recall is not blocked by instruction |
| Glasserman, Lin (2023), look-ahead bias in GPT sentiment | arXiv, tier 3 | Abstract | **Moderate** |
| Asness, Frazzini, Israel, Moskowitz (2015), Fact, Fiction and Value Investing, JPM 42(1) | Peer-reviewed practitioner journal, tier 2 | Full text (AQR-hosted PDF, text; exhibit graphics not extractable) | **Moderate**: sound logic on composites; authors' firm; US sample; composite construction only partly described |
| Piotroski, So (2012), Identifying expectation errors in value/glamour strategies, RFS 25(9), 2841-2875 | Peer-reviewed, tier 1 | Abstract and search summary | **Moderate-high** (a standard reference), unread |
| Sloan (1996), accruals and cash flows, The Accounting Review 71(3), 289-315 | Peer-reviewed, tier 1 | Abstract | **Moderate** (decayed in later replications; see Hou's accrual rows) |
| Walkshaeusl (2020) and Tikkanen-Aijo, Piotroski FSCORE internationally | Peer-reviewed, tier 2 | Search summary only | **Low** until read |
| Ken French Data Library | Reference data | Fetched | Reference-grade; the analysis is ours and one-factor |
| AQR country factors (GBR `HML FF`, `HML Devil`, `UMD`) | Data from an author's firm, tier 3 | Fetched; data-source tab not read in detail | Usable for a check; construction differs from French's; no explicit research licence |
| Northumbria UK factors (Tharyan, Gregory, Chen) | University data set, tier 3 | Fetched; documentation not found | Usable for a check; terms unclear; RMW sign anomalous (3.5) |

## 6. Spec as implemented (read after the evidence)

- **`earnings_yield`:** latest complete annual `net_income` over `market_cap` (`close × shares × fx`) on the price date
  (`alpha_nodes/valuation.py:127`, market cap at `:122`). Null after 15 months (`valuation.py:32`, staleness test at `:100`);
  negative when income is negative (not excluded, unlike Hou's `Ep`). **Single-year, not normalised.**
- **`pe`:** `market_cap / net_income`, null for income that is non-positive or under 1 % of revenue
  (`valuation.py:128`, `kernels/fundamentals.py:34`).
- **`owner_earnings_yield`:** median over the last 3 consecutive complete years (`statements.py:218-251`) of
  `net_income + D&A - max(capex, D&A)` (`kernels/fundamentals.py:97`), over market cap (`valuation.py:131`).
- **`value_low`/`value_high`/`price_to_value`:** `OE / 10 %` and `OE / 6 %` (`valuation.py:30-31`, `:123-124`);
  `price_to_value = market_cap / midpoint` (`valuation.py:134`). No growth term.
- **Sector ranks (M15):** `earnings_yield` and `owner_earnings_yield` are placed among peers in the sector within the UN
  region (min 30, then sector across the screen) (`nodes/fundamental_rank.py:90-91`, design/finance/lenses.md,
  Fundamental peer ranking).
- **Scoring use:** `signal_scores` ranks `earnings_yield` within the sector-region group as a cross-section (percentile
  with the member included, `nodes/signal_scores.py:73-74`), blended with momentum and `roic_pretax_mean` by IC weights with
  `shrink_to_equal: 0.25`, `max_prior_weight: 0.4`, `pool_markets: 0.5` (`runs/mvp_live.yaml:37-43`). Evidence rows:
  `earnings_yield` is `status: prior` in all five markets at `ic_mean` 0.0125, 0.0135, 0.0035, 0.0135, 0.0135, horizon 1
  month (`runs/mvp_live.yaml:56-60`) and equals the `roic_pretax_mean` priors (`:51-55`).
- **Lens use:** `quality_value` reads valuation as context only; no stance step from valuation (design/finance/lenses.md,
  `quality_value` stance rule, line 53); `price_to_value` above 2 as a flag was dropped (line 56).
- **Not implemented:** book value, enterprise value or EBIT/EBITDA yield, intangible capitalisation, multi-year earnings
  smoothing for the earnings yield, financials handling for the yield, a value-quality interaction.

### 6.1 How our value measures relate to each other (Question 7, implementation side)

All four money fields share one denominator, `market_cap = close × shares × fx` on the price date
(`valuation.py:122`), so any difference between them comes from the numerator only.

| Pair | Relation as built | Independent? |
|---|---|---|
| `pe` and `earnings_yield` | `pe = market_cap / net_income`, `earnings_yield = net_income / market_cap` (`valuation.py:127-130`); exact reciprocals when net income is positive and at least 1 % of revenue, otherwise `pe` is null and the yield is negative | **No**: the same information. Neither field has a rank node (`FUNDAMENTAL_PEER_FIELDS`, `peers.py:30-33`, ranks `earnings_yield` and `owner_earnings_yield` only), so `pe` is not ranked; were it ranked it would not mirror the yield, since `pe` is null for loss-makers while the yield stays negative |
| `price_to_value` and `owner_earnings_yield` | `price_to_value = market_cap / midpoint(OE/10 %, OE/6 %) = 0.075 / owner_earnings_yield` for positive owner earnings (`valuation.py:123-134`); null when the band is null | **No**: a monotone transform of the yield for positive owner earnings. `price_to_value` is not ranked either (no rank node) |
| `owner_earnings_yield` and `earnings_yield` | owner earnings per year = net income + D&A - max(capex, D&A), so equal to net income in a year with capex at or below D&A and lower by the excess otherwise (`kernels/fundamentals.py:97`); the field uses the median of the last three complete years (`statements.py:223-251`), the earnings yield the latest year | **Partly**: same earnings base, the gap is (a) capex above depreciation and (b) the three-year median against the latest year; no leverage, book or cash-flow-statement information |
| sector ranks of the two yields (`nodes/fundamental_rank.py:90-91`) | percentile within sector@region (then sector@screen) for `earnings_yield` and `owner_earnings_yield` only | **only two of the four fields are ranked**; `pe` and `price_to_value` are not; only `earnings_yield` feeds `signal_scores` (`runs/mvp_live.yaml:41-42`) |

Consequences: (a) there is no composite to build from the present fields because they are one measure and a variant of
it; the literature's composites combine **different numerators and denominators** (book, earnings, cash flow, sales,
enterprise value; 3.7), none of which we have except the two earnings variants; (b) the gap between the two yields is a
narrow signal (it says "growth capex" or "lumpy earnings"), not the leverage, intangibles or accruals reading of 3.7; (c)
`quality_value` already sees both yields and `price_to_value` as context; a model asked to "compare them" would mostly
rediscover the algebra.

**Where a cross-measure comparison could live** (no change made here):

1. **Deterministic composite in `signal_scores`.** A new signal whose field is an equal-weighted average of the sector-
   relative percentiles of independent measures (earnings yield, an EV/EBIT yield, a cash-flow yield, book-to-price when
   available), blended by evidence like any other signal (`nodes/signal_scores.py`, blend per design/finance/evaluation.md).
   It needs the new fields (task 3) and a measured IC (task 2) first; until then it would carry no evidence. This is the
   only place where a cross-measure number may feed scoring.
2. **Lab arm.** The value lab run (task 2) adds a composite arm against each single measure and a pre-registered
   disagreement arm (for example the signed gap between the earnings-yield and cash-flow-yield percentiles, conditioned on
   quality), so the question "does comparison add information" is answered on our panel with Holm control before any
   production use.
3. **Computed context flag for the lens.** A fixed-threshold, in-code flag in the `quality_value` lens (the existing
   computed-flag mechanism, design/core/ai-nodes.md, Computed flags), for example a large gap between the earnings-yield
   and owner-earnings-yield ranks (growth capex), or between an equity and an enterprise yield once the latter exists. The
   model then **reads** the flag against the business (is the capex growth or maintenance, is the leverage structural).
   Per the hard rule the flag is context only: AI output never feeds a number into scoring, and the flag does not
   change the stance until a lab arm validates it.
4. **AI judgement alone** (the lens inventing a comparison from the raw numbers) cannot enter scoring (3.6) and cannot be
   replayed over history, so it cannot be validated. **Only the lab arm (2) and the computed flag (3) are places where the
   comparison can be validated**: the arm measures it on history, the flag makes it deterministic and testable before the
   lens reads it. It would also mostly rediscover the algebra above.

## 7. Ours vs evidence

| Aspect | Ours | Evidence | Gap | Severity |
|---|---|---|---|---|
| Earnings yield definition | annual net income / market cap on price date | Hou `Ep`: annual earnings before extraordinary items / end-of-year market equity, non-positive excluded | same family, three convention differences (table in 10); negative yields kept in the rank (a loss-making firm ranks as most expensive) | weak (not shown to matter) |
| Numerator horizon | latest single year | cyclical peaks distort; Arnott et al. [FT] use five-year averaged earnings and sales for E/P and S/P (E/P -2.2 %/yr post-2007, t -0.93, against -5.4 for book) | no smoothing for the equity yield, while OE gets a 3-year median; averaging is the evidenced form, untested by us | weak |
| Leverage | equity yield, no enterprise form | `Em` significant at t -3.12 in Hou [FT], EM factor 5.28 %/yr in Loughran-Wellman [FT]; their value-weighted decile spreads: EM and B/M alike, E/P about half (0.27 against 0.51 %/month, Table 9B), so the enterprise form is no better than B/M, better placed than E/P in the US | cheapness of a levered firm is overstated | weak |
| Intangibles | none; no book value at all | capitalising intangibles lifts book-to-price value by 2.2 %/yr post-2007 (Arnott et al. [FT], Table 3); the fix concerns book value; all definitions underperformed, E/P was negative too and only hurt less (-2.2 against -5.4 %/yr for B/P, Table 4), for five-year averaged earnings and with t -0.93, i.e. not distinguishable from zero | intangible-heavy sectors read as expensive on book; whether our single-year `earnings_yield` is less exposed is not shown (the stance rule flags the same pathology for `price_to_value`) | weak |
| Sector handling | sector-within-region percentile (min 30) | within-sector ranking is conventional; no free value-specific test | untested; rank is a reasonable control | ok |
| Value-quality interaction | independent signals blended by IC | value and profitability are negatively related in Europe (-0.59 [OURS]) and quality improves value: Novy-Marx 2013 [FT] value spread 0.68 %/month across profitability quintiles against 0.41 unconditional; ValProf net 0.77 %/month after costs (Novy-Marx and Velikov Table 3); QMJ QARP Sharpe above either alone [FT]; evidence is gross profits to assets, mainly US; our `roic_pretax_mean` differs, and the only Europe evidence is a pooled ex-North America sample | blend may cancel; no conditional reading; best-evidenced addition | weak (supported in the US, moderate in Europe) |
| Momentum pairing | both in the blend | value-momentum correlation -0.4 to -0.65 in the paper (current price), -0.2 to -0.46 with lagged-price French HML [FT, OURS] gives diversification | **ok** as a design; the combination is untested on our panel | ok |
| Prior IC for `earnings_yield` | 0.0125 / 0.0135 / 0.0035 / 0.0135 / 0.0135, one-month, copied from ROIC | no source for an IC of that size; post-2007 value factors are about zero [OURS]; the horizon is wrong (value is multi-month) | unsupported weight in `mu`, up to 0.4 | **wrong** |
| IC horizon | 1 month | annual formation, 6 to 12-month holding in the literature [FT] | the one-month IC understates a slow signal and is the wrong check | weak |
| `owner_earnings_yield` | median of 3 years, capex floored at D&A | no source for this proxy; the buy-side "owner earnings" idea is not tested | untested | weak |
| `price_to_value` band | OE / 6 to 10 % | none | arbitrary hurdle, no growth, rejected by our own stance rule | **wrong** if used as a signal; ok as context |
| Number of independent value measures | one equity yield and a variant of it (6.1); no book, cash flow, sales or enterprise measure | composites of several different measures are the robust way to measure value (Asness et al. [FT, tier 2]); the gain is stability, not return | single-measure exposure to accounting error and selection; no composite possible yet | weak |
| Disagreement between measures | `earnings_yield` against `owner_earnings_yield` rank gap is not used; no leverage, intangibles or accruals comparison | accruals and fundamentals-conditioned value have support (Sloan, Piotroski-So [ABS]; Hou accrual rows mixed [FT]) | an untested possible signal and a lens context; reading it needs measures we lack | weak (unvalidated) |
| Point-in-time | yfinance, restated outside the US | restatement look-ahead inflates European value results | any non-US lab IC is optimistic | **use case:** unguarded |
| Cost of the tilt | band exists for momentum; none for value | value has low turnover; filings change annually; net ValProf 0.77 against gross 0.82 %/month, Value net 0.42 against 0.47 (Novy-Marx and Velikov Table 3 [FT], US effective spreads only) | none beyond momentum's; stamp duty (UK, FR, IT) and FX are outside the paper's costs | **use case:** ok |
| Long-only capture | long leg only | big-value-minus-market is statistically zero since 2007 [OURS] | expected capture is small | **use case:** weak |

## 8. Proposed tasks (M18; the coordinator creates them after user approval)

1. **Replace the `earnings_yield` prior IC (`runs/mvp_live.yaml`).** Either set `status: unmeasured` (weight 0) until the
   lab has measured it, or take a lab-measured post-2009 IC from task 2. Files: `runs/mvp_live.yaml`, `runs/mvp.yaml`.
   Priority: high, since the prior currently moves `mu`.
2. **Lab run of value signals, pre-registered.** `earnings_yield`, `owner_earnings_yield`, plus new
   candidates `ebit_ev_yield` and `book_to_market` (if feasible), in GB, DE, US_broad with sector-within-region ranking
   at 1, 3, 6, 12-month horizons, pre and post 2009, Holm over the family, with the US on EDGAR point-in-time (TASK-180) and
   Europe flagged as restatement-biased. Files: `packages/alpha_nodes/src/alpha_nodes/evaluation/signals.py`, a new
   `runs/lab_value.yaml`, a results note in `documentation/research/`.
3. **Enterprise-value and leverage-neutral yield.** Loughran-Wellman [FT] put EBITDA/EV on par with book-to-market and above E/P in US value-weighted sorts (not better than B/M). Add an EBIT (or EBITDA) over enterprise value field to `Valuation` and a
   peer rank, with net debt from the balance sheet. Files: `valuation.py`, `kernels/fundamentals.py`,
   `nodes/valuation_calcs.py`, `nodes/fundamental_rank.py`, the `peers.py` field list, glossary, design/finance/fundamentals.md.
   Gate on task 2. These are also the extra independent measures a composite needs (task 10).
4. **Value within quality (best-evidenced addition).** A lab arm in the Novy-Marx and Velikov ValProf form: rank sum of the
   value percentile and a gross-profitability percentile (gross profits to assets, with `roic_pretax_mean` as a second arm),
   versus value alone, plus a within-quality sort; report Europe and US apart and large caps apart. Files:
   `evaluation/signals.py`, `runs/lab_value.yaml`. Run even if task 2 finds a null value IC, since profitability carries it.
5. **Intangible-adjusted book-to-market (lower priority).** The Arnott et al. [FT] fix concerns book-to-price, which we do not use; E/P was also negative after 2007 (five-year averaged, t -0.93), only hurt less. Capitalise R&D (and SG&A optionally) for the book measure; check data
   availability on yfinance first (R&D is often missing in Europe). Files: `statements.py`, `valuation.py`, glossary.
   Likely to fail on free data; run only to record the finding.
6. **Demote `price_to_value` and the band to context in the app and prompts, or remove them.** No change to behaviour since
   the lens already treats them as context; this makes the ids unreachable by `signal_scores`. Files:
   `nodes/valuation_calcs.py`, `nodes/signal_scores.py` validation, design/finance/lenses.md.
7. **Weighting a value signal at the monthly rebalance.** If task 2 finds a 6 to 12-month IC, make the blend's evidence use
   that horizon for value (the blend currently takes one horizon). Files: `nodes/signal_scores.py`,
   `kernels/portfolio.py`, design/finance/evaluation.md.
8. **Reconcile the UK value series inside task 2.** The UK check in 3.5 is done (AQR GBR and Northumbria), but the two
   disagree on the sign after 2007 (AQR `HML FF` +4.6 %/yr, Northumbria -2.1 %). The lab run reports its GB value IC beside
   both series and, if possible, rebuilds a sector- and size-comparable UK value spread on the lab panel to see which one
   our screen resembles. Files: `runs/lab_value.yaml`, the lab results note.
9. **Decide the `Ep` conventions.** Either align `earnings_yield` with the literature definition (exclude or floor
   non-positive earnings, use a quarterly or trailing figure; Hou's `Epq 1` row suggests fresher earnings help) or find a
   source that supports the current ones; then upgrade the glossary entries. Files: `valuation.py`,
   `nodes/valuation_calcs.py`, glossary `earnings-yield.md` and `pe.md`. Gate on task 2.
10. **Composite and disagreement arms in the value lab run** (add a five-year averaged earnings yield as an arm, following Arnott et al. [FT]; the lab needs five years of statements, so Europe availability on yfinance must be checked first). Pre-register in task 2: (a) an equal-weighted composite of the
   sector-relative percentiles of independent measures (earnings yield, EV/EBIT yield from task 3, a cash-flow yield, book-to-
   price if feasible) against each single measure, pre and post 2009, Holm over the family; (b) a disagreement arm (signed gap
   between two measures' percentiles, alone and conditioned on profitability). The US part rests on EDGAR point-in-time, the
   rest is flagged restatement-biased. The French check in 3.7 shows no composite gain after 2007 in US value-weighted
   sorts, so the expectation is a null result, which the run should be able to report. Files:
   `packages/alpha_nodes/src/alpha_nodes/evaluation/signals.py`, `runs/lab_value.yaml`, a results note. Gate on tasks 2 and 3.
11. **Computed value-disagreement context for `quality_value`.** In code, a deterministic field (and optionally a computed flag
   at a fixed threshold) for the gap between the earnings-yield and owner-earnings-yield sector ranks, and later between
   equity and enterprise yields, shown to the lens as context with no stance effect and no scoring use. Files:
   `nodes/fundamental_rank.py`, `lenses/` (`quality_value`), `prompts/quality_value.md.j2`, design/finance/lenses.md. Gate on
   task 10 showing the gap carries information; otherwise drop.

## 9. Papers wanted (still unread, would move the verdict)

- Walkshaeusl and Lobe (enterprise multiple, international): Loughran-Wellman is US only, so the non-US EM claim is still
  second-hand.
- Fama and French (1998, JF): the old international value result; the regional numbers used here now come from the
  2017 paper and the French library.
- AQR's construction notes for the GBR value factors (Asness and Frazzini, "The Devil in HML's Details", 2013) and the
  Northumbria factor documentation: to explain why the two UK value series disagree after 2007.
- Piotroski and So (2012, RFS), Sloan (1996), Walkshaeusl (2020) and Tikkanen and Aijo: the fundamentals-conditioned and
  accrual results the 3.7 conclusions cite from abstracts; Frazzini, Israel and Moskowitz (2013) / Israel and Moskowitz
  (2013) for after-cost size and value evidence; the full Exhibit 3 of Asness et al. (2015) is a graphic.
- Lev and Srivastava (2022): the intangible-adjustment evidence beyond Arnott et al. (US, book value only).
- Hou et al. rows for 2007 to 2014 only (Table 4 is the full 1967-2014 sample), and Jacobs-Mueller per-country value rows.
- A Europe-only after-cost value or value-profitability test: none of the six papers reports one (Novy-Marx and Velikov
  is US, Novy-Marx 2013 and QMJ pool countries); task 2 and 10 would have to supply it.

## 10. Glossary changes

- `earnings-yield`, `pe`: **left `draft`.** The one source read that defines earnings-to-price, Hou, Xue and Zhang (Appendix A.2.9 [FT]), differs from
  our conventions on three points, and no source read supports ours:

  | | Hou et al. `Ep` | Ours |
  |---|---|---|
  | Numerator | income before extraordinary items (Compustat IB) | `net_income` as the provider reports it |
  | Non-positive earnings | excluded from the sort | kept as a negative yield (P/E is null for them) |
  | Price | end of December, earnings for the fiscal year ending that year (formation each June) | close on the price date (monthly), latest complete annual period up to 15 months old |

  The entries stay draft until a source supports these conventions or the definition is aligned (proposed task 9, under 8).
  This is also why the entry text about "the literature sorts on E/P" was not kept: no passage read states why.
- `owner-earnings-yield`, `price-to-value`: **left `draft`.** No tier 1 to 3 source supports our owner-earnings proxy or
  the hurdle-based band (sections 3.2, 7), so there is nothing to verify the definition against.

## 11. Sources

- Hou, K., Xue, C. and Zhang, L. (2020), Replicating Anomalies, Review of Financial Studies 33(5), 2019-2133,
  https://doi.org/10.1093/rfs/hhy131 (SSRN 2961979 manuscript read).
- Asness, C., Moskowitz, T. and Pedersen, L. (2013), Value and Momentum Everywhere, Journal of Finance 68(3), 929-985,
  https://doi.org/10.1111/jofi.12021 (SSRN 2174501 working paper read).
- Jacobs, H. and Mueller, S. (2020), Anomalies across the globe: Once public, no longer existent?, Journal of Financial
  Economics 135(1), 213-230, https://doi.org/10.1016/j.jfineco.2019.06.004 (accepted manuscript).
- Fama, E. and French, K. (1998), Value versus Growth: The International Evidence, Journal of Finance 53(6), 1975-1999,
  https://doi.org/10.1111/0022-1082.00080.
- Arnott, R., Harvey, C., Kalesnik, V. and Linnainmaa, J. (2021), Reports of Value's Death May Be Greatly Exaggerated,
  Financial Analysts Journal 77(1), 44-67, https://doi.org/10.1080/0015198X.2020.1842704 (read in full).
- Lev, B. and Srivastava, A. (2022), Explaining the Recent Failure of Value Investing, Critical Finance Review 11(2),
  https://econpapers.repec.org/RePEc:now:jnlcfr:104.00000115.
- Loughran, T. and Wellman, J. (2011), New Evidence on the Relation between the Enterprise Multiple and Average Stock
  Returns, Journal of Financial and Quantitative Analysis 46(6), 1629-1650,
  https://ideas.repec.org/a/cup/jfinqa/v46y2012i06p1629-1650_00.html (read in full).
- Novy-Marx, R. (2013), The other side of value: The gross profitability premium, Journal of Financial Economics 108(1),
  1-28, https://doi.org/10.1016/j.jfineco.2013.01.003 (read in full).
- Novy-Marx, R. and Velikov, M. (2016), A Taxonomy of Anomalies and Their Trading Costs, Review of Financial Studies 29(1),
  104-147, https://doi.org/10.1093/rfs/hhv063 (published and NBER versions read in full).
- Asness, C., Frazzini, A. and Pedersen, L. (2019), Quality minus junk, Review of Accounting Studies 24(1), 34-112,
  https://doi.org/10.1007/s11142-018-9470-2 (published version and SSRN 2017 draft read in full).
- Fama, E. and French, K. (2017), International tests of a five-factor asset pricing model, Journal of Financial Economics
  123(3), 441-463 (SSRN 2015 draft read in full).
- Asness, C., Frazzini, A., Israel, R. and Moskowitz, T. (2015), Fact, Fiction and Value Investing, Journal of Portfolio
  Management 42(1), https://www.aqr.com/-/media/AQR/Documents/Journal-Articles/JPM-Fact-Fiction-and-Value-Investing.pdf (full text
  read; replaces the "not read" mention above).
- Piotroski, J. and So, E. (2012), Identifying Expectation Errors in Value/Glamour Strategies: A Fundamental Analysis
  Approach, Review of Financial Studies 25(9), 2841-2875, https://doi.org/10.1093/rfs/hhs061 (abstract only).
- Sloan, R. (1996), Do Stock Prices Fully Reflect Information in Accruals and Cash Flows About Future Earnings?, The
  Accounting Review 71(3), 289-315 (abstract only).
- Walkshaeusl, C. (2020), Piotroski's FSCORE: international evidence, and Walkshaeusl, C. and Lobe, S., enterprise multiple
  investment strategy: international evidence, Journal of Financial and Quantitative Analysis (search summaries only, not read).
- Lopez-Lira, A., Tang, Y. and Zhu, M. (2025), The Memorization Problem: Can We Trust LLMs' Economic Forecasts?,
  https://arxiv.org/abs/2504.14765.
- Glasserman, P. and Lin, C. (2023), Assessing Look-Ahead Bias in Stock Return Predictions Generated By GPT Sentiment
  Analysis, https://arxiv.org/abs/2309.17322.
- AQR, Betting Against Beta: Equity Factors, Monthly (GBR, `HML FF`, `HML Devil`, `UMD`), https://www.aqr.com/Insights/Datasets, fetched 2026-12-19.
- Northumbria University, Risk factors for the UK (Tharyan, Gregory, Chen), `monthlyfactors_062025.zip`, fetched 2026-12-19.
- Ken French Data Library, https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html (US 2x3 and Europe
  2x3 size-BE/ME portfolios, Europe and US factors, momentum; fetched 2026-12-19).
