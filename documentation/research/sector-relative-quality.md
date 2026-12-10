# Sector-relative quality and value fields: peer ranks vs absolute levels

- **Date:** 2026-12-10 (TASK-178).
- **Method:** how `quality_value` reads its calc fields: every field absolute, against the
  company's own history, with fixed flag thresholds; no comparison with other companies.
- **Covers:** the `profitability`, `capital_returns`, `balance_sheet`, `cash_generation`,
  `fundamental_trend` and `valuation` calc nodes as `quality_value` reads them; the lens's flag
  triggers; peer-set design for a later fundamentals peer rank (feeds TASK-179). Glossary ids:
  `return-on-equity`, `operating-margin`, `op-margin-floor`, `roic-pretax`, `incremental-roic`,
  `capex-intensity`, `debt-to-equity`, `interest-cover`, `net-debt`, `fcf-conversion`,
  `owner-earnings`, `owner-earnings-yield`, `earnings-yield`, `pe`, `price-to-value`,
  `net-income-cv`, `loss-years`, `share-count-cagr`, `revenue-growth-1y`, `revenue-cagr-3y`.
- **Use case:** the default. A long-only personal account (UK share dealing) in liquid listed
  equities across the broker's ~24 countries; retail costs; no shorting or leverage. The fields
  are context for an AI assessor (one lens in a panel), not a trading signal.
- **How it was researched:** two `quant-research` passes run by subagents: an open question
  (which ratios are better read relative to peers, how to build the peer set, fiscal-year
  alignment, financials, what a US test can show) with no spec, then our spec field by field.
  Each source below is marked read, abstract, or secondary. Several tier 1 papers were seen as
  abstracts only; the verdicts that rest on them say so.

## Spec as implemented

- **Inputs.** `QualityValue.inputs` (`packages/alpha_nodes/src/alpha_nodes/lenses/quality_value.py:92`):
  annual fundamentals plus five calc nodes. Depth: 8 annual periods desired, 3 minimum
  (`quality_value.py:101`). Each period counts as known on its filing date, else period end +
  `FILING_LAG_DAYS` = 90 (`conventions.py:10`).
- **Fields** (`metrics.py:150-219`), all from the company's own statements:
  - `profitability`: `roe_mean/min/std`, `op_margin_mean/std`, `net_income_cv`, `loss_years`
    (`nodes/fundamental_calcs.py:187`). `net_income_cv` is `std/mean` (ddof 1), NaN when the
    mean is not positive or fewer than 3 periods (`kernels/fundamentals.py:89`).
  - `capital_returns`: `roic_pretax_mean/min/std` (operating income / invested capital),
    `incremental_roic_pretax` (None unless capital grew by `MIN_INCREMENTAL_CAPITAL_SHARE` = 0.1,
    `conventions.py:15`), `op_margin_min`, `capex_to_revenue_mean`, `capex_to_da_mean`
    (`fundamental_calcs.py:456`).
  - `balance_sheet` (latest period): `debt_to_equity` (total debt / common equity),
    `interest_cover` (operating income / interest expense, an EBIT basis), `net_debt` in reporting
    currency (`fundamental_calcs.py:252`, `:282-288`).
  - `cash_generation`: `owner_earnings` and `fcf` (currency), `fcf_conversion` (None when summed
    net income is non-positive or below 1% of revenue, `:367`), `share_count_cagr` (`:310`).
  - `fundamental_trend`: 1y and 3y growth, margin change (`:395`).
  - `valuation`: `earnings_yield`, `pe`, `owner_earnings_yield`, `value_low/high`,
    `price_to_value`, at the effective date's price.
- **Scoring.** The LLM weighs the fields against a seven-principle rubric
  (design/finance/lenses.md, `quality_value`). Flag triggers in the prompt
  (`prompts/quality_value.md.j2:25-29`): `high_leverage` D/E > 2 or interest cover < 3;
  `dilution` share-count CAGR > 3%/yr; `inconsistent_earnings` loss years >= 1 or
  `net_income_cv` > 0.5; `stretched_valuation` price/value > 2; `accounting_concern` FCF
  conversion < 0.5 with positive earnings. Stance: quality sets it, price/value moves it one step
  (< 0.7 up, > 2 down).
- **Cross-sectional reading:** none. Nothing compares a company with other companies.
- **Not applicable:** banks, insurers, investment funds abstain (`quality_value.py:112`).
- **Peer infrastructure available** (M10, design/finance/lenses.md, Peer ranking): percentile
  `(r-1)/(n-1)`, quartiles, `MIN_PEERS_DEFAULT` 30, pool fallback; the 11 canonical sectors
  (`sectors.py:8`); industries are Yahoo labels, canonical only for the financial ones.
- **Not specified:** the ratio basis of interest cover in the glossary text versus rating-agency
  practice (EBITDA); any rule for peers' differing fiscal periods.

## Evidence

### 1. Which ratios read better against peers

- **Valuation yields.** The best-supported case. Industry-relative book-to-market and
  cash-flow-to-price predict US returns better than the raw ratios, and the value premium sits
  mostly within industries, not across them (Asness-Porter-Stevens 2000, abstract; Novy-Marx 2009
  draft, read: industry-relative B/M subsumes raw B/M, and only 53.5% of stocks land in the same
  quintile under the two sorts). MSCI Enhanced Value standardises its value composite within
  sector (read, 2017 edition).
- **Profitability.** Industry-demeaned gross profitability has a Fama-MacBeth t more than 1.5x
  that of book-to-market, stronger than the raw version (Novy-Marx 2013, JFE, read; US 1963-2010,
  ex-financials, Fama-French 49 industries). Industry effects explain about 19% of business-unit
  profitability variance, firm effects about 32% (McGahan-Porter 1997, secondary): peers matter
  but are not most of the story. Industry-specific models do not forecast profitability better
  than economy-wide ones (Fairfield-Ramnath-Yohn 2009, secondary).
- **Leverage.** Industry median leverage is among the most reliable determinants of a firm's
  leverage (Frank-Goyal 2009, abstract); country institutions explain about as much as industry
  (Fan-Titman-Twite 2012, secondary). FTSE normalises its leverage measure to the regional
  industry median (Global Factor Ground Rules v8.8, read). No return test of relative vs raw
  leverage was found.
- **Margins, capital intensity.** Structurally industry-specific; no relative-vs-raw test found.
- **Losses, dilution, accruals.** Tested market-wide, not industry-relative (Fama-French 2008,
  abstract). Net issuance predicts lower returns in the US and in 41 countries, for large and
  small firms (Pontiff-Woodgate 2008; McLean-Pontiff-Watanabe 2009; abstracts). It is a rate and
  needs no peer scaling.
- **Index practice.** MSCI's standard Quality index z-scores ROE, D/E and earnings variability
  against the whole country or regional parent index; only the Sector Neutral variant
  standardises within GICS sector (MSCI Quality methodology 2025, read). The sector-neutral
  design is risk control (no sector bets), not a claim of better returns.
- **Counterpoint.** Industry-relative is not uniformly better: the industry component carries
  information of its own (Moskowitz-Grinblatt 1999 for momentum, abstract; Dong-Hou-Xu-Zhang 2024
  for industry-level B/M, read in part). Stripping it out is a choice about what is measured.

### 2. Peer set

- **Granularity.** GICS is the best of the common schemes for return co-movement and ratios
  (Bhojraj-Lee-Oler 2003, abstract/secondary). Gains from finer classes tail off (Chan-Lakonishok-
  Swaminathan 2007, abstract). Return research uses Fama-French 49 industries (Novy-Marx 2013);
  MSCI's sector-neutral variant uses GICS sector.
- **Geography.** MSCI standardises within the country or regional parent. FTSE uses the regional
  median, and the regional industry median for leverage. Fama-French 2012 use regional breakpoints
  "to mitigate any effects of differences in accounting rules" (read in part).
- **Minimum count and fallback.** The only documented floor: FTSE skips the industry median with
  fewer than 3 securities in the region and industry (read). No source tests a minimum for a
  percentile, and none documents an industry-to-sector fallback chain.

### 3. Fiscal-year alignment

- Academic convention matches fiscal years ending in year t-1 to returns from July of t, so data
  is 6 to 18 months old at any date (Fama-French 2012, read; Asness-Frazzini-Pedersen 2019, read in
  part). Jensen-Kelly-Pedersen 2023 (read) treat accounts as public 4 months after period end and
  always use the latest price for valuation ratios (after Asness-Frazzini 2013, secondary).
- No source addresses aligning peers with different year ends beyond these two conventions:
  an as-of cross-section of each firm's latest available period, and trailing-twelve-month items
  where quarterly data exist. A ~15-month spread is inside the academic precedent.

### 4. Return prediction vs descriptive use

- US evidence supports industry-relative value and profitability as return predictors (moderate,
  in-sample, long-short, includes small stocks). No non-US evidence on relative vs raw was found.
  Published anomalies decay out of sample (McLean-Pontiff 2016, not re-read) and many fail with
  microcaps mitigated (Hou-Xue-Zhang 2020, abstract), though Jensen-Kelly-Pedersen 2023 find most
  replicate across 93 countries.
- For a descriptive lens the case is simpler: a peer percentile answers "is this good for its
  kind of business?", which an absolute level cannot. The return evidence supports it but is not
  the reason.

### 5. Financials

- Treated separately everywhere: excluded (Novy-Marx 2013, read; Fama-French convention, not
  re-read), ROA only with no leverage measure (FTSE, read), no accruals for Financials and Real
  Estate (S&P Quality, secondary), EV/CFO dropped for them (MSCI Enhanced Value, read). Bank
  resilience depends on capital and funding structure, not book D/E (Beltratti-Stulz 2012,
  abstract). Our abstain rule is supported; ranking them would need fields we don't have.

### 6. What a US-only point-in-time test can show

- **Can:** point-in-time mechanics and lag sensitivity; peer counts and how often fallback fires;
  how far peer ranks differ from raw (rank correlation, quintile overlap, sector concentration of
  the top quintile); whether peer-relative scores predict *future fundamentals* (next-year
  margins, ROIC, losses), which is far less noisy than returns.
- **Cannot:** settle "relative beats raw" for returns. At a long-short Sharpe of 0.5 over 12-15
  years the t is about 1.7-1.9, and the difference between two highly correlated signals is
  weaker still; 2010-2025 is also a value-adverse period. It says nothing about non-US data or
  thin peer groups (US large-cap sectors are well populated).

### 7. The absolute thresholds

| Trigger | Evidence |
|---|---|
| interest cover < 3 | Partly backed. S&P's corporate methodology (Jan 2024, read via a republished copy) bands EBITDA/interest for a standard-volatility business: 3-6 significant, 2-3 aggressive, < 2 highly leveraged; it is a supplementary ratio there. Ours is EBIT-based, so < 3 is stricter than S&P's EBITDA cut. |
| D/E > 2 | Not backed. Rating agencies anchor on debt/EBITDA and FFO/debt by business risk, not book D/E. Buybacks shrink book equity. A universal cut flags utilities and real estate by construction. |
| share-count CAGR > 3%/yr | Direction backed (issuance studies above); the 3% cut has no source. |
| `net_income_cv` > 0.5 | Not backed. Providers rank earnings variability, they don't cut it. CV explodes as a positive mean nears zero. |
| FCF conversion < 0.5 as `accounting_concern` | Not backed. The accruals evidence is accruals scaled by assets (Sloan 1996, abstract), and that anomaly has largely faded (Green-Hand-Soliman 2011, abstract). Low FCF/NI is routine for growing, capex-heavy firms; the label overstates what it shows. |
| price/value > 2, < 0.7 | Not backed: our own no-growth model output. A no-growth value sits far below price for any durably growing sector, so > 2 flags whole sectors. |

## Ours vs evidence

| Aspect | Ours | Evidence | Gap | Severity |
|---|---|---|---|---|
| Frame | Every field absolute, own history | Levels are read cross-sectionally (universe or sector); own history is used for stability and trend | No peer reference for levels | weak |
| Margins (`op_margin_mean`, `op_margin_min`), ROIC level and spread, ROE level | Absolute | Structurally industry-specific; industry-relative profitability predicts better in the US | Add a sector percentile beside the level | weak |
| Margin and ROIC stability (`*_std`, `*_min`), trend fields | Own history | Own history is the standard frame for stability and change | Keep; peer percentile of growth is optional context | ok |
| Capex intensity (`capex_to_revenue_mean`) | Absolute | An industry attribute; meaningless without a reference | Sector percentile | weak |
| FCF conversion | Absolute, `< 0.5` flag labelled `accounting_concern` | Accruals evidence is assets-scaled and has faded; low conversion is normal for growth capex | Rank within sector; rename or narrow the flag | weak (label arguably wrong) |
| Valuation yields (`earnings_yield`, `owner_earnings_yield`) | Absolute | Best-evidenced case for within-industry reading | Sector percentile beside the level | weak |
| `price_to_value` > 2 / < 0.7, stance step | Absolute model output | No validation; a no-growth band flags whole growth sectors | Calibrate the band or let the sector percentile of the yield inform the step | weak |
| D/E > 2 | Absolute flag | Not an agency anchor; distorted by buybacks; sector-structural | Sector percentile; consider net debt / EBITDA with agency bands | weak; wrong as a universal cut for utilities and real estate |
| Interest cover < 3 | Absolute flag, EBIT basis | S&P EBITDA bands put 2-3 at aggressive | Keep absolute; state the basis | ok |
| `loss_years`, `share_count_cagr` | Absolute flags | Distress and issuance effects are market-wide and scale-free | Keep absolute; cut values unsourced | ok (direction); weak (cut values) |
| `net_income_cv` > 0.5 | Absolute flag | Ranked, not cut, in practice; unstable near zero mean | Keep as context; drop or rank the cut | weak |
| Currency fields (`owner_earnings`, `fcf`, `net_debt`) | Raw currency | Cannot be ranked: rank would measure size and currency | Don't rank; rank the scaled versions (yields, net debt / EBITDA) | ok as context |
| Peer set | Not built for fundamentals | Sector or regional industry; regional, not country, for cross-country accounting differences | **use case:** sector within the screen's region; country x sector cells average ~2 names in a 600-name, 24-country screen | n/a (design input) |
| Minimum peers | `MIN_PEERS_DEFAULT` 30 for price ranks | No tested minimum; FTSE's floor of 3 is for a median only | **use case:** 30 reasonable for a percentile; below it widen the set, never shrink the bar | n/a |
| Fiscal alignment | Latest period known at the effective date, up to ~15 months apart | 6-18 months staleness is standard; latest price for valuation ratios | Inside precedent; drop peers older than ~18 months, surface the period spread | ok |
| Financials | Abstain | Excluded or treated with a separate ratio set everywhere | none | ok |
| **use case:** non-US fundamentals | yfinance, ~4 years, not point-in-time | No non-US relative-vs-raw evidence | Peer ranks outside the US are descriptive only and may carry restatement look-ahead | weak |

## Verdict

- **General.** Reading quality and value *levels* only in absolute terms is not how the
  literature or the index providers read them. The variables are well chosen; the frame lacks a
  peer reference. The evidence for peer-relative reading is strongest for valuation yields and
  profitability (US, moderate), conventional for leverage, margins and capital intensity
  (comparability, no return test), and absent for losses, dilution and coverage, which are better
  kept absolute. Own history stays right for stability and trend. Industry-relative is not
  uniformly better: the sector's own level carries information, so the absolute value should stay
  visible beside the rank.
- **use case.** With ~600 names over 24 countries, only sector within region gives usable peer
  counts; country x sector does not. Non-US fundamentals are short and not point-in-time, so peer
  ranks there are context, never a tested signal. A US EDGAR lab test can check mechanics and
  whether peer ranks predict future fundamentals; it cannot show that ranks predict returns
  better than levels.
- **As one lens input.** Peer percentiles beside the levels are better-founded evidence for the
  AI lens than levels alone, and cost nothing in stance logic. Of the flag cut values, only
  interest cover < 3 has an external anchor.

### Recommendation for TASK-179

1. **Rank** (sector percentile beside the level): `op_margin_mean`, `op_margin_min`,
   `roic_pretax_mean`, `roe_mean`, `capex_to_revenue_mean`, `fcf_conversion`,
   `revenue_cagr_3y`, `earnings_yield`, `owner_earnings_yield`, `debt_to_equity`.
   `incremental_roic_pretax` is too sparse and noisy to rank (often None by design); the 1y growth
   fields are left out because a single year is dominated by sector-wide shocks that the 3y CAGR
   already smooths. ROIC "spread" is not a stored field; `roic_pretax_mean` covers the level.
2. **Keep absolute:** `interest_cover` (state the EBIT basis), `loss_years`, `share_count_cagr`,
   `net_income_cv`, all stability fields (`*_std`, `roe_min`, `roic_pretax_min`) and the
   1y trend fields. **Not ranked:** currency fields (`owner_earnings`, `fcf`, `net_debt`).
3. **Peer set and fallback:** sector within the screen's region (the region's sector members
   from the campaign screen), then sector across the whole screen, then no rank with a note.
   Minimum 30 with a value (reuse `MIN_PEERS_DEFAULT`). Industry is not used: Yahoo labels are not
   a standard taxonomy and would leave most groups under 10.
4. **Fiscal alignment:** each peer's latest annual period known at the effective date; exclude a
   peer whose latest known period ended more than 18 months before the effective date; report the
   candidate's period end and the peer median period end. Valuation yields use each peer's price
   on the effective date.
5. **Financials** stay out (abstain); they are excluded from the peer sets too.
6. **Role:** ranks are evidence for the AI lens, cited like any field. The stance rule does not
   change.

## Glossary changes

None upgraded. This research was about how to read the fields (relative vs absolute), not about
their definitions, and most of the sources that define the ratios were seen as abstracts only.
The entries stay `draft`; `interest-cover` should state its EBIT basis when a task next touches
it (proposed task 3).

## Proposed tasks

Outcome (user, 2026-12-10) noted against each.

1. **Fundamental peer ranks for `quality_value`**: the fields, peer set, fallback and alignment
   above. Became the TASK-179 plan.
2. **Flag cut values review.** Done with TASK-178 (user rulings): `high_leverage` is interest
   cover < 3 only; `inconsistent_earnings` is loss years only; `accounting_concern` keeps only
   contradicting figures and a new `low_cash_conversion` takes FCF conversion < 0.5;
   `stretched_valuation` and the price/value stance step are dropped until the band or a
   sector-relative valuation reading is validated. design/finance/lenses.md records the rule.
3. **Interest cover basis** (state EBIT in the glossary entry and prompt note): folded into
   TASK-179.
4. **Peer-rank validation in the lab** (US only): TASK-180, deferred, no milestone.

## Sources

Reliability: T1 journal or established working paper; T2 unpublished working paper; T3 index
provider or rating agency (vendors with a product interest).

| Source | Seen as | Tier | Used for |
|---|---|---|---|
| Novy-Marx, R. (2013). The Other Side of Value: The Gross Profitability Premium. *JFE* 108(1), 1-28. https://www.nber.org/papers/w15940 ; construction: https://mysimon.rochester.edu/novy-marx/data_lib/OSoV/indus_adj_fact_details.html | read (working paper) | T1 | industry-adjusted profitability; financials excluded |
| Novy-Marx, R. (2009 draft). Competition, Productivity, Organization and the Cross Section of Expected Returns. https://mysimon.rochester.edu/novy-marx/research/ROCatXR.pdf | read | T2 | industry-relative B/M subsumes raw |
| Asness, C., Porter, R., Stevens, R. (2000). Predicting Stock Returns Using Industry-Relative Firm Characteristics. AQR / SSRN 213872. https://www.aqr.com/Insights/Research/Working-Paper/Predicting-Stock-Returns-Using-IndustryRelative-Firm-Characteristics | abstract | T2 | within-industry value and cash flow/price |
| Moskowitz, T., Grinblatt, M. (1999). Do Industries Explain Momentum? *JF* 54(4), 1249-1290. https://ideas.repec.org/a/bla/jfinan/v54y1999i4p1249-1290.html | abstract | T1 | industry component informative |
| Dong, Hou, Xu, Zhang (2024). Prospective book-to-market ratio and expected stock returns. https://business.ucr.edu/media/12014/download | introduction read | T2 | industry-level B/M predictability |
| MSCI (2025). MSCI Quality Indexes Methodology. https://www.msci.com/indexes/documents/methodology/2_MSCI_Quality_Indexes_Methodology_20250520.pdf | read | T3 | parent-index standardisation; sector-neutral variant |
| MSCI (2017). Enhanced Value Indexes Methodology. https://www.msci.com/eqb/methodology/meth_docs/MSCI_Enhanced_Value_Indexes_Methodology_Book_June2017.pdf | read | T3 | sector-relative value composite; financials |
| FTSE Russell (2026). Global Factor Index Series Ground Rules v8.8. https://www.lseg.com/content/dam/ftse-russell/en_us/documents/ground-rules/ftse-global-factor-index-series-ground-rules.pdf | read | T3 | regional industry median leverage, min 3; financials ROA only |
| S&P Global Ratings (2024). Corporate Methodology, tables 17-19, read via a republished exhibit: https://psc.ky.gov/pscecf/2025-00113/rick.lovekamp@lge-ku.com/05302025093159/25-Burgos_Direct_Testimony.pdf | read (republished) | T3 | interest cover and debt/EBITDA bands |
| S&P DJI. Quality Indices methodology. https://www.spglobal.com/spdji/en/documents/methodologies/methodology-sp-quality-indices.pdf | secondary (403) | T3 | inputs; financials without accruals |
| Fama, E., French, K. (2012). Size, value, and momentum in international stock returns. *JFE* 105(3), 457-472 | read in part | T1 | regional breakpoints; fiscal-year alignment |
| Asness, C., Frazzini, A., Pedersen, L. (2019). Quality Minus Junk. *Review of Accounting Studies* 24, 34-112. https://papers.ssrn.com/abstract=2312432 | read in part | T1 | quality definition; alignment |
| Jensen, T., Kelly, B., Pedersen, L. (2023). Is There a Replication Crisis in Finance? *JF* 78(5), 2465-2518. https://www.nber.org/papers/w28432 | read (data-lag section) | T1 | 4-month availability lag; latest price |
| Asness, C., Frazzini, A. (2013). The Devil in HML's Details. *JPM* 39(4) | secondary | T1 | timely price with lagged book |
| Fama, E., French, K. (2008). Dissecting Anomalies. *JF* 63(4), 1653-1678 | abstract | T1 | market-wide issuance, accruals, profitability |
| Hou, K., Xue, C., Zhang, L. (2020). Replicating Anomalies. *RFS* 33(5), 2019-2133. https://www.nber.org/papers/w23394 | abstract | T1 | decay with microcaps mitigated |
| Frank, M., Goyal, V. (2009). Capital Structure Decisions. *Financial Management* 38(1), 1-37 | abstract | T1 | industry median leverage |
| Fan, J., Titman, S., Twite, G. (2012). An International Comparison of Capital Structure and Debt Maturity Choices. *JFQA* 47(1). https://www.nber.org/papers/w16445 | secondary | T1 | country vs industry in leverage |
| McGahan, A., Porter, M. (1997). How Much Does Industry Matter, Really? *SMJ* 18(S1), 15-30 | secondary | T1 | industry share of profitability variance |
| Fairfield, P., Ramnath, S., Yohn, T. (2009). *JAR* 47(1) | secondary | T1 | industry models don't forecast better |
| Bhojraj, S., Lee, C., Oler, D. (2003). What's My Line? *JAR* 41(5), 745-774 | abstract | T1 | GICS best of common schemes |
| Chan, L., Lakonishok, J., Swaminathan, B. (2007). Industry Classifications and Return Comovement. *FAJ* 63(6). https://www.lsvasset.com/pdf/research-papers/industry_FAJ.pdf | abstract | T1 | granularity |
| Pontiff, J., Woodgate, A. (2008). Share Issuance and Cross-sectional Returns. *JF* 63(2), 921-945 | abstract | T1 | issuance |
| McLean, D., Pontiff, J., Watanabe, A. (2009). Share issuance and cross-sectional returns: international evidence. *JFE* 94(1), 1-17 | abstract | T1 | issuance in 41 countries |
| Sloan, R. (1996). *The Accounting Review* 71(3) | abstract | T1 | accruals |
| Green, J., Hand, J., Soliman, M. (2011). Going, Going, Gone? *Management Science* 57(5), 797-816 | abstract | T1 | accrual anomaly decline |
| Beltratti, A., Stulz, R. (2012). The credit crisis around the globe. *JFE* 105(1), 1-17 | abstract | T1 | bank resilience drivers |
| McLean, D., Pontiff, J. (2016). Does Academic Research Destroy Stock Return Predictability? *JF* 71(1) | not re-read | T1 | post-publication decay |
