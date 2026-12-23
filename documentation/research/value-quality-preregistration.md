# Value within quality: pre-registration (TASK-289)

## 1. Header

- **Date:** 2026-12-23. **Task:** TASK-289 (milestone m-18; plan: backlog doc-2), from `value-signals.md` (section 3.3 and section 8 task 4). Panel and its limits: `value-lab-run.md` (TASK-286). Signals and arms: TASK-297 (`gross_profitability`, `roic_pretax_mean`) and TASK-298 (arms and paired differences; design/finance/evaluation.md, Signal lab).
- **Written and committed before the run.** What was read before this note: the fundamentals coverage of the 791-name panel (counts of names and sectors holding each signal per formation date, section 4) and TASK-286's *published* results note (its realised standard errors, used for power in section 6, a fact already seen). **No forward return, IC, spread, top excess or any metric of this run's arms was computed or seen.** The one data-dependent choice, `formation_start`, comes from coverage alone. This note fixes everything else; the results note (`value-quality-run.md`) must follow it, and a departure is stated there as a departure.
- **Run:** `uv run alpha-nodes lab runs/lab_value_quality.yaml --store /Users/guy/projects/alpha-nodes/.lensgraph`, then the same with `--offline`, to confirm the report is the same. Config, arms, differences and the family below are not changed after the first run.
- **Question:** does profitability change how value should enter the blend: is value among profitable firms (conditional), or a value-plus-profitability rank sum, better than value on the same names? **This task changes no config** (no production field, blend weight or evidence row). A positive verdict only names the evidence for a follow-up task.

## 2. Signals and arms

Signals (definitions: design/finance/evaluation.md, *Fundamental signals*; value signals frozen in TASK-292, profitability signals in TASK-297): `earnings_yield`, `book_to_market`, `ebit_ev_yield` (value) and `gross_profitability` (latest complete `gross_profit / total_assets`), `roic_pretax_mean` (the production `CapitalReturns` field). Known-on-date statements, a numerator older than 15 months absent. Expected sign of every value signal and profitability signal: **positive**.

Arms: for each value signal x profitability measure, three kinds (18 arms, named `<ey|btm|ebitev>_<gpa|roic>_<kind>`, `gpa` = `gross_profitability`, `roic` = `roic_pretax_mean`). Every arm is built per ranking, within that ranking's peers (the sector under `sector` ranking, the market under `market` ranking):

- `restricted`: the value signal over the names that also hold the profitability signal. **This is the baseline** ("value alone" on the same names); the plain value signal is a different universe (it keeps the names without a profitability value, Financials among them), so an arm minus the plain signal would mix the filter with the universe change.
- `conditional`: the value over the names whose profitability peer percentile is `>= 0.5`: value among the more profitable half of the peers.
- `rank_sum`: the mean of the value's and the profitability's peer percentiles.

Differences (paired per date, a minus b, EWC t from the per-date difference series): per value x profitability pair, `conditional - restricted`, `rank_sum - restricted` and `rank_sum - <the profitability signal alone>` (18 differences). The lab's row of each arm and signal gives the arm against each of its signals alone (value alone and profitability alone) in IC, spread and top excess, gross and net of costs.

## 3. Markets and panel rules

TASK-286's panel and costs, unchanged (`value-lab-preregistration.md`, section 3; `value-lab-run.md`, section 2):

- **US_broad (confirmatory).** The 791 names of the screened top 1,000 US listings that hold EDGAR point-in-time statements, pinned as `symbols`; the 207 that fell back to yfinance fundamentals are out. Costs 10/10 bps. The tilt toward 10-K filers, the largest-filer start of the early dates and the survivorship of today's top 1,000 (sign unknown: `value-lab-run.md`, section 2) are stated, not corrected.
- **GB and DE (exploratory appendix).** The screens of `runs/lab_candidates.yaml` on yfinance fundamentals only (FY2021+, `filed_at` null, restated figures, about 3 to 4 years of dates). **No verdict, no tier, no Holm.** Gross profit from yfinance's "Gross Profit" row; a name without it has no `gross_profitability`. Costs GB 60/10, DE 15/15.
- Fixed lab rules (design/finance/evaluation.md): month-end formation, `min_names` 20, `min_group` 5, rank IC with EWC t, forward return over `h` months on the total-return index. Quartiles; **no `periods`** (whole window). Horizons 1, 3, 6, 12; market and sector ranking.

## 4. Formation start (chosen from coverage, no return read)

`formation_start` = the first month-end at which, over the 791 EDGAR names, at least `min_names` (20) names hold **both** `earnings_yield` and `gross_profitability` and at least 8 sectors have `min_group` (5) or more of them (TASK-286's rule plus "and holding `gross_profitability`").

Measured month by month from 2009-06 (store upgraded and renormalised 2026-12-23; EDGAR rows from stored raw responses, no new download). Number of sectors with at least 5 names holding both, by first date:

| Formation date | names with `earnings_yield` | with `gross_profitability` | with both | sectors with >= 5 holding both |
|---|---|---|---|---|
| 2010-02-26 (TASK-286's start) | 170 | 93 | 82 | 6 |
| 2011-02-28 | 348 | 216 | 186 | 6 |
| 2012-01-31 | 404 | 263 | 225 | 7 |
| **2012-02-29** | 454 | 287 | 253 | **10** |

So `formation_start` is **2012-02-01** (first formation date 2012-02-29), two years later than TASK-286's. The gross-profit tag is thinner than earnings: the sector rule was the binding one, as fewer sectors have 5 holders of gross profit in the early panel (EDGAR `GrossProfit` is tagged or derivable for only a part of the filers).

**Coverage of the profitability measures (over the 791 names; data fact, no return read).** `gross_profit` in the stored EDGAR rows is present for 576 of the 791 names (**300 tagged only, 276 with at least one period derived as revenue less cost of revenue**) and absent for **215**. Names that hold a signal at some formation date: `gross_profitability` 556, `roic_pretax_mean` 571, against `earnings_yield` 712, `book_to_market` 693 and `ebit_ev_yield` 502; at the last formation date 466, 484, 681, 646 and 420. Of the 215, **93 are Financials, 23 Real Estate and 22 Utilities** (of the panel's 112, 47 and 34), and 77 are spread over the other sectors (19 Health Care, 16 Industrials, 13 Energy, 13 Consumer Discretionary, 8 Communication Services, 5 Information Technology, 3 Materials); they are out of every `_gpa_` arm. The `_gpa_` arms therefore describe mostly the non-financial part of the panel, as the literature does (Novy-Marx's samples exclude financial firms, SIC one-digit 6). The sector-ranked cells keep only sectors with enough holders after filtering, so the Financials sector is largely absent from them.

## 5. The confirmatory family (Holm over 4)

IC differences `ey_gpa_conditional - ey_gpa_restricted` and `ey_gpa_rank_sum - ey_gpa_restricted`; **sector ranking, US_broad, period `all`, horizons h = 1 and h = 12, expected sign positive** (conditioning improves the IC). Test: the EWC two-sided p (`p_ewc`) of the difference's IC row, Holm step-down at 5 % over these 4, computed from the report JSON. The lab's own Holm marker covers the arms' rows and is not the test; the differences are outside the lab's multiple-testing family (design/finance/evaluation.md, *Paired differences*).

**Everything else is exploratory, and reported as such:** the other eight value x profitability pairs (`btm`, `ebitev`, and every `_roic_` arm), market ranking, h = 3 and 6, spread and top excess (gross and net), the horizon profile, GB and DE, and the `rank_sum - profitability alone` differences.

## 6. Expected ranges and power

**The evidence** (`value-signals.md`, section 3.3; both papers read in full, US):

- Novy-Marx (2013), *The other side of value*, JFE (Table 6 and its text, with Table 2): book-to-market x gross profits-to-assets double sort, US, July 1963 to December 2010, NYSE breakpoints. **The average value spread across gross-profitability quintiles is 0.68 %/month and exceeds the unconditional value spread (0.41 %/month, Table 2) in every book-to-market quintile.** The sketch's "0.68 against 0.41" is confirmed. The conditioned HML (HML9GP) earns 0.54 %/month (t 5.01) against 0.40 (t 3.25) for HML.
- Novy-Marx and Velikov (2016), *A Taxonomy of Anomalies and Their Trading Costs*, RFS, Table 3 (value-weighted, decile sorts, NYSE breakpoints, US from 1963): **ValProf, the sum of firms' ranks in value and profitability, earns a gross excess return of 0.82 %/month (t 5.18) and a net spread of 0.77 %/month (t 4.82) after estimated trading costs, against 0.47 gross and 0.42 net (t 2.39) for value alone.**

**Expectation on this panel.** Those are return spreads of long-short deciles over 47 years of the US cross-section, among stocks of all sizes; our test is a rank IC difference on a large-cap, 14-year, post-2007 panel. The registered sign is positive; the **registered magnitude** of the IC difference is small: a gain of about 0.14 %/month on 0.40 (HML9GP against HML) is about a third of the value spread, and on our value ICs (0.007 to 0.019 at h = 1, TASK-286) a third of the IC is +0.002 to +0.006 at h = 1 and about +0.005 to +0.015 at h = 12, a registered range of **-0.005 to +0.012 (h = 1) and -0.02 to +0.04 (h = 12)**, the centre at the lower third of that. The value premium itself was statistically zero since 2007 in every free series tested (`value-signals.md`, section 3), and our panel found no value IC with p < 0.05 after adjustment. **The registered point expectation is a null on the confirmatory family**, though one that may shrink the loss-maker tail (see `value-lab-run.md`, section 5: the most expensive names, many of them loss-makers, did best), which `conditional` and `rank_sum` remove or damp; a positive difference from that mechanism is possible and is the case this run can show. The wrong sign is not a finding to explain away.

**Power (a fact already seen, not these arms' results).** TASK-286's confirmatory ICs had EWC standard errors of 0.0071 (`earnings_yield`, h = 1) and 0.0226 (h = 12), 0.0098 and 0.0241 for `owner_earnings_yield`, with nu = 13 degrees of freedom at h = 12 and h = 1 alike (`value-lab-run.md`, section 2). A difference of two highly overlapping arms has a standard deviation not above that of one IC series when the two are correlated at 0.5 or more per date, which `restricted` against `conditional` or `rank_sum` (the same names, the same value signal) should clear; so the planning standard error of a confirmatory difference is **at most 0.007 to 0.010 at h = 1 and 0.023 to 0.030 at h = 12**. This window is 2012-02 to 2026-10: about 176 formation dates at h = 1 and 165 at h = 12 (TASK-286's 200 and 189 less 24), and the EWC test keeps nu about 13, as the dependence is the same. At the Holm first-step bar (p = 0.0125, two-sided `t` critical value 2.90 at nu = 13, so 2.90 + 0.84 = **3.74 standard errors** for 80 % power):

| Test | Planning s.e. of the mean IC difference | Minimum detectable IC difference (80 % power, first Holm step) |
|---|---|---|
| h = 1 | at most 0.007 to 0.010 | **about 0.026 to 0.037** |
| h = 12 | at most 0.023 to 0.030 | **about 0.086 to 0.112** |

The registered expected differences (+0.002 to +0.006 at h = 1) are **an order of magnitude below those**: this test could only see a difference that is several times larger than the literature suggests. **A null is "not shown at this power", never absence.** These are planning figures; the realised standard errors go in the results note and decide nothing in this registration.

## 7. Verdict rule

- **"Conditioning improves value (measured)":** a cell of the confirmatory family **passes Holm at 5 % over the 4 with the expected (positive) sign**. The verdict is given per cell. A pass names the evidence row (market, ranking, horizon, the arm pair, the IC difference) for a follow-up task to act on; this task edits no run config, and a measured effect from `gross_profitability` is not an effect of `roic_pretax_mean` (section 8). A pass is first checked against survivorship and against a loss-maker artefact (does the difference vanish when the plain `restricted` baseline is compared with `conditional` in spread and top excess?).
- **"Not shown at this power":** otherwise, for every other cell. A cell with the wrong sign is reported as such.
- Exploratory cells never produce a verdict, whatever their p, in the US or in GB and DE; they can motivate a follow-up task and are labelled as such.

## 8. Caveats (stated in the results note too)

- **Measure.** The papers' profitability is gross profits-to-assets; the confirmatory arms use it (`gross_profitability`: latest complete `gross_profit / total_assets`). The live blend uses `roic_pretax_mean` (pre-tax return on invested capital, a mean over several years); a `_roic_` arm is exploratory and says nothing for gross profitability, nor the reverse. EDGAR's `gross_profit` is a tagged or a derived (revenue less cost of revenue) value and is absent for about a quarter of the names.
- **Evidence region.** The papers are US, from 1963 (Novy-Marx to 2010), all-size or NYSE-breakpoint samples; **the only Europe evidence is a pooled ex-North America sample (1990-2009)**, the Novy-Marx 2013 international table. Our confirmatory panel is US large and mid caps, 2012 to 2026; GB and DE are 3 to 4 years of restatement-biased data.
- **Panel limits (TASK-286).** 791 EDGAR names, current listings (survivorship, sign unknown), the largest filers at the start, post-2007 only, and a window two years shorter than TASK-286's because of the gross-profit coverage rule.
- **Baseline.** The `restricted` arm is the baseline so that the confirmatory difference isolates the conditioning, not the universe. `conditional` also halves the count of names per peer group, which lowers the cross-sectional resolution of its IC (a smaller group, a noisier per-date IC); that is part of what is measured and is stated.
- **Peer group of the median.** Under sector ranking the conditional filter is the sector's own median; a sector below `min_group` names after filtering is absent from that date.

## 9. After the run

Results go in `value-quality-run.md` (TIERED: the 4 confirmatory cells with EWC t and Holm-adjusted p; EXPLORATORY: every arm against its value signal and its profitability signal alone with IC, spread and top excess, gross and net; the ROIC arms; GB and DE; the data limits, the verdict and a short pointer for TASK-293 on loss-makers, labelled exploratory). `value-signals.md`, section 3.3 gets a pointer ("Measured") and `value-lab-run.md`, section 9 a one-line pointer; neither's evidence is rewritten.
