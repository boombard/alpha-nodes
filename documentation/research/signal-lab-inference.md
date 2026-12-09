# Signal lab inference across horizons with overlapping returns (TASK-144)

## 1. Header

- **Date:** 2026-12-08; claims verified against full texts 2026-12-09.
- **Method:** how the signal lab (M9) judges a signal when forward returns over `h` = 1, 3, 6, 12
  months overlap on monthly formation dates: the t-statistic of the mean rank IC and of the quartile
  spread, the horizon comparison, and the evidence bar to call a result convincing.
- **Covers:** `kernels/inference.py` (`nw_lag`, `naive_t`, `newey_west_t`), `kernels/cross_section.py`
  (`forward_returns`, `rank_ic`), `evaluation/metrics.py` (`tstats`), design/finance/evaluation.md Signal lab (Conventions,
  Inference) and the M9 results in `signal-lab-momentum.md`. No glossary entry exists for rank IC,
  Newey-West or the lab's inference, so no glossary id is covered.
- **Use case:** the default (long-only personal account, UK share dealing, retail costs). The research
  questions are about statistics and apply to any use case; only the closing verdict is use-case specific.
- **Data:** about 25 to 30 years of monthly formation dates per market (GB, DE, US); cross-sections of 80 to
  350 names (about 1000 for a broad US screen); several signals x horizons x rankings x periods per run.
- **Method of work:** the evidence (section 3) was answered first, then our code was read (section 2).
  Hodrick (1992), Lazarus et al. (2018) and Hou, Xue and Zhang (2017 working paper) were read in full
  (verified 2026-12-09, section 8); Harvey, Liu and Zhu (2016) and the secondary sources were not.
  Two simulations were run locally (section 3, Quick checks). TASK-143 had not landed when this was written
  (`signal-lab-momentum.md` section 7 item 7 is still a proposal), so nothing here uses its findings.

## 2. Spec as implemented

| Aspect | What the code does | Where |
|---|---|---|
| Formation dates | Monthly (month-end), one cross-section per date | design/finance/evaluation.md, Signal lab conventions (Formation dates) |
| Forward return | `levels[t+h] / levels[t] - 1` on a total-return index, one per formation date, so consecutive `h`-month returns share `h - 1` months; last `h` rows NaN | `kernels/cross_section.py:55-68` |
| Rank IC | Per date, Pearson correlation of peer percentiles of signal and forward return (Spearman for market ranking, pooled within-sector for sector ranking); NaN under `min_n` = 20 names | `kernels/cross_section.py:96-115` |
| Spread | Top minus bottom quartile equal-weight mean forward return per date | `kernels/cross_section.py:126-141` |
| Significance | Mean of the per-date series; naive t and Newey-West t side by side; absent dates dropped, `n` = dates left | `evaluation/metrics.py:40-58` |
| Newey-West lag | `clamp(max(floor(4 (n/100)^(2/9)), h - 1), 1, n // 2)`: the rule-of-thumb lag, widened to at least the overlap | `kernels/inference.py:15-24` |
| Variance estimator | Bartlett kernel, `S/n`, times `n/(n-1)` small-sample factor; compared against nothing in code (the reader compares to 2) | `kernels/inference.py:36-58` |
| Horizon comparison | None built in: each `h` has its own row (mean IC, NW t); no scaling by `h`, no common basis | `evaluation/metrics.py:40` |
| Multiple testing | None: every row is reported with its own t, no count of how many rows were run, no adjusted threshold | not specified |
| Periods | Split by formation date (pre and post 2009), so an `h`-month return can end in the next period; `n` falls with each split | design/finance/evaluation.md, Signal lab conventions (Inference) |
| Thresholds for "convincing" | Not specified in the lab; the M9 note reads t >= 2 (e.g. "pass t 2") | `signal-lab-momentum.md:193` |

## 3. Evidence

Answered from the literature and a simulation before comparing with our code. **Trust: moderate.** The
direction of every finding is well supported, and the three central papers were read in full (Hodrick,
LLSW, Hou-Xue-Zhang; Harvey-Liu-Zhu was not), but I found no tier 1-3 source for IC-level thresholds (question 3).

### Q1. Testing significance with overlapping returns

- Overlapping multi-period returns make the per-date series strongly autocorrelated, so the naive t
  overstates significance. Hansen-Hodrick and Newey-West standard errors are the usual fix
  (Hansen and Hodrick 1980; Newey and West 1987, both known here only as cited in the sources below).
- Those corrections are not reliable in finite samples. Hodrick (1992, abstract, p. 357) reports by Monte
  Carlo that the Hansen-Hodrick procedure is biased at long horizons and that three alternatives perform
  better: an estimator derived under the null (Richardson and Smith 1991), a reformulation of the regression
  (Jegadeesh 1990) and a VAR. Table 3 (pp. 372-373, 708 monthly observations, dividend yield predicting
  1 to 48 month compound returns) gives the size: the 5 % critical value of the Hansen-Hodrick z-statistic
  (specification 1A) grows from 1.97 at 1 month to 3.83 at 48 months, against 1.92 to 1.99 for the
  null-imposed version (1B); the sum-of-covariance-matrices step is named as the main source of bias
  (p. 373). Hodrick tested Hansen-Hodrick errors, not Newey-West: the Newey-West variant he runs (12 lags,
  specification 11) has 5 % critical values of 2.07 to 2.10 (Table 3). Secondary sources cite Ang and
  Bekaert (2001) and Boudoukh, Richardson and Whitelaw (2008, secondary only) for the same finding: size
  distortions at long horizons, and no extra power from long horizons over short ones.
- Lazarus, Lewis, Stock and Watson (2018, "LLSW"; PDF page numbers below) study HAR
  (heteroskedasticity and autocorrelation robust) inference for the mean of a series and for time-series
  regressions (multi-period return regressions are named among the applications, p. 3). Read in full:
  - **Textbook rule.** `S = 0.75 T^(1/3)` (Stock-Watson), which comes from Andrews (1991) specialised to an
    AR(1) with coefficient 0.5; with normal critical values it is called "textbook NW" (p. 4). Wooldridge's
    `4 (T/100)^(2/9)`, which is our `nw_lag` base rule, is listed as the other common rule (footnote 1,
    p. 4); both give S = 4 at T = 100.
  - **Textbook size.** At T = 200 and AR(1) dependence 0.3 / 0.5 / 0.7, a nominal 5 % textbook NW test
    rejects 8.8 / 11.4 / 18.0 % under the null (Table 1, p. 36; p. 7).
  - **Recommended rule, NW.** `S = 1.3 T^(1/2)`, rounded **up** (`S = ceil(1.3 sqrt(T))`; footnote 3, p. 5; their example T = 200
    gives S = 19, against 5 for the textbook rule, p. 5) for the Newey-West (Bartlett) estimator with
    nonstandard fixed-b critical values (abstract; eq. 3, p. 5). It is the loss-minimising bandwidth
    `b = S/T = b0 T^(-1/2)` for a single restriction, with AR(1) coefficient 0.7 and loss weight
    kappa = 0.9 (Table 2, `b0` = 1.30, p. 37; text, p. 19). Rejection at T = 200 falls to
    6.7 / 7.9 / 10.8 % (Table 1 row 2).
  - **Recommended rule, EWC.** For a single restriction they favour the equal-weighted cosine (EWC) test:
    long-run variance from projections on `nu = floor(0.4 T^(2/3))` Type II cosines (rounded **down**, footnote 3), with an ordinary t
    distribution with `nu` degrees of freedom as the fixed-b reference (abstract; eq. 4; eq. 12 and the
    text after it, pp. 12-13). Rejection 6.2 / 7.1 / 9.7 % (Table 1 row 3), the finite-sample EWC tradeoff
    dominating NW (p. 9), and "for inference about a single parameter, EWC has a slight edge" (p. 7).
  - **Fixed-b critical values.** For EWC/EWP the t is exactly `t_nu` (`nu = 1/b`; eq. 12, pp. 12-13). For NW
    the distribution is a nonstandard Brownian-motion functional (Kiefer and Vogelsang 2002, 2005) and
    **the paper gives no table of NW critical values**; they depend on `b = S/T` only, not on the data
    dependence, so they can be simulated once per `(n, S)` (section 3, second quick check).
  - **Size versus power.** Small `b` biases the long-run variance and gives large size distortion; large `b`
    reduces size distortion but raises variance and lowers power (p. 4). The rules sit on a quadratic
    loss in size distortion and maximum size-adjusted power loss (p. 9). The paper's abstract: larger
    truncation with fixed-b critical values "can substantially reduce size distortions, at only a modest
    cost in (size-adjusted) power"; the textbook NW point has a power loss of 0.03 against a null rejection
    near 0.14, the Kiefer-Vogelsang-Bunzel `b = 1` test a power loss of 0.23 (p. 9). Not designed for
    highly persistent regressors (p. 5).
  - The rules are derived for the Gaussian location model (the mean of a series), which is our use (the mean
    of a per-date IC or spread series), with AR(1)-type dependence. Whether the constant is right for the
    MA(h - 1) dependence that overlap creates is not covered by the paper; section 3 (second quick check)
    tests it on the lab's own structure.
- **Verdict Q1:** do not read a t from overlapping returns against 1.96. Use a HAC estimator with a
  longer lag rule and fixed-b critical values, and cross-check with a non-overlapping subsample or
  non-overlapping return series. For the lab's mean-of-a-series case the simplest remedy that LLSW
  support, and the one that performs best in section 3, is the EWC test with `nu = floor(0.4 n^(2/3))` and a
  `t_nu` reference; NW with `S = ceil(1.3 sqrt(n))` and simulated fixed-b values is the alternative. Not checked:
  block bootstrap and the Hodrick reverse-regression form (no source read for the first; Hodrick's
  reformulation is a time-series regression device and does not map directly to a cross-sectional IC).

### Q2. Comparing horizons fairly

- The sources say long-horizon regressions have no more power than short-horizon ones
  (Boudoukh et al., secondary), and that overlap shrinks the information in a long-horizon t.
- **My judgement, not from a source read:** an IC over `h` months mixes `h` months of return, so IC and the
  mean spread scale with the horizon and a raw 12m IC cannot be compared with a 1m IC. Fair comparison
  needs a common basis (per month, or the signal's IC against each single future month) and the same
  number of independent observations. The cleanest way to avoid overlap altogether is to change what is
  measured: the IC of the signal at `t` against the one-month return of month `t + k` for `k = 1..12`.
  Each series has no overlap, every `k` is on the same per-month scale, and the horizon profile is their
  cumulative sum.

### Q3. IC, ICIR and t levels that count as convincing

- Harvey, Liu and Zhu (2016) argue a newly discovered factor needs t above 3.0, because the literature
  has tried hundreds of factors; t = 2 is the single-test bar and is not enough after many looks.
  Hou, Xue and Zhang (June 2017 working paper, read in full; the 2020 RFS version may differ)
  replicate 447 anomalies. **Corrected from the excerpt:** the 64 % is not a raw replication rate. It holds
  "with microcaps alleviated via NYSE breakpoints and value-weighted returns": 286 of 447 (64 %) are
  insignificant at 5 %, and the cutoff t = 3 (credited to Harvey, Liu and Zhu) raises that to 380 (85 %)
  (abstract, p. 2; p. 3). Among the 161 significant anomalies the magnitudes are "often much lower than
  originally reported" (abstract). Microcaps are the paper's stated key reason for the gap to the original
  studies: 3 % of market capitalisation but about 60 % of stocks, over-weighted by equal weighting
  (pp. 4, 13-15). In their larger sample the t = 3 count is 387 (86.6 %; p. 5).
- **Not found at tier 1-3:** IC or ICIR levels (such as "IC above 0.03") that the literature treats as
  convincing. Those numbers circulate in practitioner material (tier 4, not cited as evidence). IC is a
  scale-free correlation, so its level means little without its t, the horizon and the number of names.
- **My judgement:** run-level counts matter. This lab produces up to 7 signals x 4 horizons x 2 rankings
  x 2 periods x 3 markets = 336 cells per run. Treating them as independent, a 5 % family-wise bar is
  two-sided t of about 3.8; they are strongly dependent, so that is an upper bound, and 3.0 (the
  Harvey-Liu-Zhu bar) is a sensible lower one. A pre-registered, economically motivated signal such as
  12-1 momentum (tested for one hypothesis, one horizon set) can use a lower bar than a signal found by
  scanning.

### Q4. Small-sample issues

- Hansen-Hodrick t over-rejects with 708 monthly observations at horizons from 12 to 48 months (Hodrick
  1992, Table 3), and textbook Newey-West (`0.75 T^(1/3)`, normal critical values) over-rejects 9 to 18 %
  at T = 200 (Lazarus et al. 2018, Table 1); the null simulation below shows the lab's rule over-rejecting
  about 8 to 13 % at 3 to 12 month overlap with 144 to 288 dates. Hodrick's evidence is for Hansen-Hodrick
  errors, not Newey-West.
- Splitting into periods (pre and post 2009: 14 and 16 years) cuts `n` to 150 to 200, which makes the
  effective sample for a 12m horizon about 12 to 17 non-overlapping years. Estimated autocovariances at
  lag 11 from that few observations are noisy.
- Per-date IC is noisy with 80 names (standard error about `1/sqrt(N)` = 0.11), which is why the mean over
  dates, not any single date, carries the inference. **My judgement, not checked:** cross-sectional
  dependence among names does not bias the time-series t of the IC.
- Persistent signals (like momentum or moving-average slope) make the IC series autocorrelated beyond the
  overlap, so a lag set only to `h - 1` can be too short (the simulation below uses a persistent signal).
- Survivorship, late starts and the market regime are separate threats the lab already reports; they are
  not inference issues.

### Quick checks (run, not from a paper)

**Check 1: the lab's current test.**

Null simulation, no real data: 150 names, normal monthly returns (6 % monthly volatility, independent of
the signal), an AR(1) signal (phi = 0.9) with zero true predictive power, the lab's `forward_returns`,
`rank_ic`, `nw_lag` and `newey_west_t` unchanged, 400 replications per row, 5 % two-sided test at 1.96.
Script and numbers are reproducible with the kernels as they are (scratch script, not committed).
Standard error of each rate is about 1 percentage point.

| T (dates) | h | naive t | lab NW t | NW lag 2h | NW lag 1.3 sqrt(n) | non-overlapping (every h-th date) |
|---|---|---|---|---|---|---|
| 156 | 1 | 0.068 | 0.070 | 0.068 | 0.092 | 0.068 |
| 156 | 3 | 0.223 | 0.080 | 0.080 | 0.095 | 0.048 |
| 156 | 6 | 0.365 | 0.122 | 0.105 | 0.105 | 0.060 |
| 156 | 12 | 0.475 | 0.135 | 0.145 | 0.133 | 0.048 |
| 300 | 1 | 0.050 | 0.058 | 0.052 | 0.077 | 0.050 |
| 300 | 3 | 0.255 | 0.080 | 0.085 | 0.102 | 0.062 |
| 300 | 6 | 0.390 | 0.130 | 0.113 | 0.110 | 0.070 |
| 300 | 12 | 0.500 | 0.133 | 0.113 | 0.115 | 0.077 |

Read: the naive t rejects a true null 22 to 50 % of the time at h >= 3, so it must never be used for
overlapping horizons (the lab already prints it as a comparison only). The lab's NW t rejects 8 % at 3m
and about 12 to 13 % at 6m and 12m, even with 300 dates: about 2.5 times the nominal rate, and longer
lags do not repair it. Taking every `h`-th date gives about the right size, at the price of using `1/h` of
the dates. Caveats: one data-generating process (independent names, normal returns, one persistence), no
fat tails, no real autocorrelation in returns; the over-rejection in real data could be smaller or larger.

**Check 2: do the LLSW rules fix it?** Same null design (150 names, AR(1) signal, zero true IC, 500
replications per row, 5 % two-sided; standard error about 1 percentage point; `n` = dates after dropping the
last 12). The NW fixed-b critical value is simulated: the 95th percentile of `|t|` for a Newey-West (Bartlett,
`S` terms, no small-sample factor) t of the mean of 20,000 iid normal series of the same `n`, which is valid
because the fixed-b distribution depends on `b = S/n` only. EWC is the LLSW equal-weighted cosine test,
`nu = floor(0.4 n^(2/3))` cosines of `cos(pi j (t - 1/2) / n)`, referred to `t_nu`.

| n | h | lab NW t (normal) | NW `S = 1.3 sqrt(n)`, normal | NW `S = 1.3 sqrt(n)`, fixed-b | EWC `t_nu` |
|---|---|---|---|---|---|
| 144 | 1 | 0.076 | 0.100 | 0.068 | 0.064 |
| 144 | 3 | 0.078 | 0.092 | 0.060 | 0.048 |
| 144 | 6 | 0.122 | 0.108 | 0.070 | 0.050 |
| 144 | 12 | 0.128 | 0.116 | 0.080 | 0.056 |
| 288 | 1 | 0.050 | 0.078 | 0.048 | 0.058 |
| 288 | 3 | 0.088 | 0.082 | 0.062 | 0.058 |
| 288 | 6 | 0.108 | 0.090 | 0.066 | 0.058 |
| 288 | 12 | 0.120 | 0.112 | 0.078 | 0.066 |

Simulated NW fixed-b 5 % critical values: 2.26 at `n` = 144 (`S` = 16) and 2.19 at `n` = 288 (`S` = 23),
against 1.96. EWC: `nu` = 10 (`t` critical 2.23) at `n` = 144 and `nu` = 17 (2.11) at `n` = 288. Read: the
longer lag with normal critical values does not fix the size (9 to 12 % at h >= 6); the fixed-b critical
value brings it to 6 to 8 %, and EWC with `t_nu` to 4.8 to 6.6 %, close to nominal at every horizon. Same
caveats as check 1 (one data-generating process; the LLSW rules were derived for AR(1)-type dependence,
and here the overlap is MA(h - 1) plus signal persistence). Scratch script, not committed.

## 4. Ours vs evidence

| Aspect | Ours | Evidence | Gap | Severity |
|---|---|---|---|---|
| Overlap handling | NW lag `max(floor(4 (n/100)^(2/9)), h - 1)` (`inference.py:15-24`); the base rule is the Wooldridge variant of the textbook rule | `S = ceil(1.3 sqrt(n))` with fixed-b critical values for NW, or EWC `nu = floor(0.4 n^(2/3))` with `t_nu` (LLSW eq. 3-4, pp. 5, 12-13) | Lag covers the overlap but the test over-rejects: 12 to 13 % null rejection at 6m and 12m in check 1; our lag is 11 at h = 12 for both n = 144 and 288 and 4 at h = 1 for n = 144 (5 for n = 288), against LLSW's `S - 1` = 15 and 22, so the lag is shorter and the critical value is the missing part | weak |
| Critical value | t read against 1.96 by the reader; none in code (`metrics.py:40-58`) | Fixed-b: NW 5 % critical about 2.2 to 2.3 at n = 144 to 288 (simulated, check 2); EWC `t_nu` (2.1 to 2.2) | Nominal 1.96 is too lenient at h >= 6; with fixed-b values the same test is 6 to 8 % sized, EWC 4.8 to 6.6 % | weak |
| Non-overlapping cross-check | None | Subsampling every `h`-th date has right size (simulation) | No robust second estimate beside the HAC t | weak |
| Small-sample factor | `n/(n-1)` (`inference.py:54-55`) | Larger bias comes from the lag/bandwidth, not this factor | Cosmetic, harmless | ok |
| IC definition | Spearman per date, 20-name floor (`cross_section.py:96-115`) | Rank IC and the mean over dates is the standard time-series t input | None found | ok |
| Horizon scale | Per-`h` rows, IC and spread not rescaled (`metrics.py:40`) | Judgement: IC and spread grow with `h`; compare per month or with single-month returns | A 12m IC looks bigger than a 1m IC without carrying more per-month information | weak |
| Effective observations | `n` counts all dates for every `h` (`metrics.py:47-50`) | Information in an `h`-overlap series is about `n/h` | Reported `n` overstates the evidence at long `h` | weak |
| Multiple testing | None; up to 336 cells per run (section 3, Q3) | t above 3.0 for new factors (Harvey, Liu, Zhu); replications find most fail it (Hou, Xue, Zhang) | M9 reads t above 2 as "significant" (`signal-lab-momentum.md:193`); the many-cells problem is unmentioned | **wrong** for scanning use, ok for one pre-registered signal |
| Spread vs IC | Same lag rule on the spread series (`metrics.py:51`) | Quartile spread uses the 2 extreme buckets, noisier | The two disagree often (momentum note, section 3); not a gap in inference, a reporting gap | weak |
| Periods | Split by formation date, overlap crosses the split (design/finance/evaluation.md, Signal lab conventions (Inference)) | Split halves cut `n`, widen small-sample error | Consistent but `n` per cell is 150 to 200 | ok (flag) |
| IC and ICIR levels | None specified | No tier 1-3 threshold found | Cannot say what level counts; lab must rely on t and on stability across markets and periods | unguarded |
| **use case:** long-only | Spread top-minus-bottom is the headline; "top excess" is reported (design/finance/evaluation.md, Signal lab conventions (Spread)) | Top-only inference is noisier still | Inference exists for the spread and IC but the long-only measure (top excess) has no t of its own in the lens-facing summary | weak |

## 5. Verdict

**In general.** The lab's inference is directionally right (rank IC, HAC t, overlap-widened lag, naive t
shown as the foil) and sits above what most retail research does. It is not conservative enough for the
long horizons: the null simulation shows the t is about 2.5 times too eager at 6m and 12m, and the horizons
are compared on raw IC without a common scale. M9's "decay with horizon" reading (NW t falls at 12m) is
the right sign; the 12m rows that do pass t 2 are less secure than they look. A multiple-testing bar is
missing altogether.

**use case:** for a long-only account the headline question is whether the top bucket beats the average
name, at a horizon the investor will hold (3 to 12 months, turnover 0.2 to 0.7 per year). That means
the significance of top excess at long horizons, which is where the lab's t is weakest. Pre-2009 GB and DE
momentum market-ranked IC (t 3.9 and 4.0 at 1m) clears
t = 3 at 1m even allowing for the over-rejection; the post-2009 momentum IC rows (GB 1.94 and DE 2.48 at 1m,
US 0.34) do not clear the multiple-testing bar and should be read as suggestive.

**As one lens input.** The lab is a research gate, not a live score, so over-rejection costs a false
"works" label on a candidate signal. Fix it with the main remedy from Q1 (the EWC `t_nu` test, or Newey-West with
`S = ceil(1.3 sqrt(n))` and fixed-b critical values, instead of 1.96), plus a stricter multiple-testing bar
and a non-overlapping cross-check, before M10 and M12 take the signals as weights.

**What the re-read found (TASK-151, 2026-12-09).** The M9 notes were rewritten under the EWC t, fixed-b NW and the multiple-testing tiers (signal-lab-momentum.md, -us-broad.md, -trend-total-return.md, -gb-costs.md; N = 3,024 for the main run). What survived: the **sign and size of the pre-2009 IC** in GB and DE (the point estimates did not move), the **post-2009 decay** (market-ranked `mom_12_1` IC 0.005 to 0.027 at 1m and 0.000 to 0.063 over 1m to 12m, the US near zero throughout and DE 6m 0.063 and 12m 0.062, GB 12m 0.058; no post-2009 row at any tier), the **US zero** (also on the 1,000-name set), the **cost conclusion** for GB, and the **price-versus-total-return equivalence** of the trend signals. What did not: "t 3 to 4 means significant". Of the pre-2009 momentum and trend rows that read t 3 to 4.4 under NW, most are exploratory under the tiers (GB `mom_12_1` 3m 0.087 EWC t 3.45, DE 0.117 t 3.18); only a few clear t 3 (GB `mom_12_1` 1m 4.06, `mom_6_1` 3m 4.25, DE `pct_above_ma_200` 3m 4.47, DE `mom_6_1` 1m 5.31); and **no `mom_12_1` row in the m9_lab run (N = 3,024) reaches Bonferroni**. Post-2009 claims of "visible IC at NW t 1.7 to 2.5" are withdrawn (EWC t 1.3 to 2.2, exploratory). The long-only reading has the same fate: top-excess t for `mom_12_1` is 1.4 to 3.1 over the whole sample, never at tier, and GB's 12m post-2009 top excess is t 1.99. The horizon story changed with the profile: the monthly IC is front-loaded (GB pre-2009 only k = 1 at tier; DE whole sample k = 1 to 3), and the raw-IC "peak at 6m" was accumulation. The one **new** strong result is short-term reversal: GB sector-ranked `rev_1m` at 1m is the only `**` row of the m9_lab run (N = 3,024; IC -0.032, EWC t -5.59). The other runs have their own, smaller family: in the GB-costs runs (N = 504) the whole-sample GB `mom_6_1` 3m IC is `**` (market 0.042, t 4.88; sector t 5.21) and so are the JSON-only `mom_12_1` sector-ranked profile points at k = 1 and 2. The m9_lab run also has `*` rows in DE pre-2009, and the us-broad run in the broad US set. The over-rejection the simulations in section 3 found at long horizons shows in the direction of the changes: the pre-2009 market-ranked `mom_12_1` t fell by 0.2 to 0.7 from the old NW to the EWC t (GB 3m 3.81 to 3.45, 6m 3.20 to 2.56, 12m 1.80 to 1.63; DE 6m 3.17 to 2.48, 12m 1.88 to 1.54).

**Couldn't check:** block bootstrap (no source read); IC thresholds from the literature; the effect of fat
tails and cross-sectional dependence on the simulations; whether LLSW's constants are optimal for the MA
dependence of overlapping returns (check 2 shows they give near-nominal size, not that they are optimal). A real-data check on Ken French
momentum or the M9 JSON reports would need the stored panels, which this task does not fetch.

## 6. Glossary changes

None. No glossary entry covers rank IC, Newey-West or the lab's inference (the only related entry,
`momentum-12-1`, is about the signal, not its inference and is already verified). A rank-IC / Newey-West
entry is worth writing, but it needs a source for the rank-IC definition and a fixed-b table for the
Newey-West variant; the papers read here cover the inference, not the IC (proposed task 7).

## 7. Proposed tasks (outcomes added by TASK-151, 2026-12-09)

1. **Not built (user ruling).** *Original proposal:* **Add a non-overlapping cross-check t to the lab.** For each `h`, report the naive t of every `h`-th
   formation date (same size as the HAC under the null in section 3, `n/h` dates) next to the NW t, and
   flag rows where they disagree. Files: `kernels/inference.py` (new `subsampled_t`),
   `evaluation/metrics.py` (`TStats` field, `tstats`), `evaluation/report.py`, design/finance/evaluation.md Conventions
   (Inference), tests in `packages/alpha_nodes/tests/`.
2. **Done in TASK-147 and TASK-148** (EWC t as headline, fixed-b NW t beside it). *Original proposal:* **Replace the 1.96 reading of the lab's t with the LLSW test.** Per Lazarus et al. (2018, read in
   full): for the mean of a per-date series, report the **EWC t** as the primary significance test:
   `nu = floor(0.4 n^(2/3))` Type II cosines (`cos(pi j (t - 1/2) / n)`, `j = 1..nu`, scaled `sqrt(2/n)`),
   `lambda = mean_j (sum_t cos_j(t) e_t)^2` on the demeaned series `e`, `t = mean / sqrt(lambda / n)`, referred
   to Student `t_nu` (eq. 4, 12; the exact `t_nu` reference needs no table). Keep the Newey-West t beside
   it with the LLSW lag `S = 1.3 sqrt(n)` (`S = ceil(1.3 sqrt(n))`; Bartlett weights `1 - k/S`, i.e. our `lags = S - 1`; eq. 3), compared
   with a fixed-b critical value from a one-off iid simulation of the same `(n, S)` (about 2.26 at
   n = 144, S = 16 and 2.19 at n = 288, S = 23, at 5 % two-sided; the paper gives no table), not 1.96. The
   overlap `h - 1` floor is kept as a safeguard (it was not tested or derived in LLSW). Report p-values from
   these references. Add a null-rejection test reproducing check 2 (size within 3 to 8 % at h = 12,
   n = 144). Files: `kernels/inference.py` (new `ewc_t`, `nw_lag` rule, fixed-b critical-value helper),
   `evaluation/metrics.py` (`TStats`, `tstats`), `evaluation/report.py`, design/finance/evaluation.md Conventions
   (Inference), tests in `packages/alpha_nodes/tests/`.
3. **Superseded by the profile** (item 4): no scaling and no `n_eff` were built. *Original proposal:* **Report effective observations and per-month scaled IC.** Show `n_eff` about `n/h` next to `n`, and a
   per-month IC (`IC_h / sqrt(h)` is one candidate; a design decision for the task) so horizons share a
   scale. Files: `evaluation/metrics.py`, `evaluation/report.py`, design/finance/evaluation.md.
4. **Done in TASK-149.** *Original proposal:* **Add a one-month-return horizon profile.** IC of signal at `t` against the return of month `t + k`,
   `k = 1..12`, which has no overlap and shares the per-month scale; the cumulative sum is the horizon
   view. Files: `kernels/cross_section.py` (use `forward_returns` with a lag, or a new kernel),
   `evaluation/metrics.py`, `evaluation/report.py`, design/finance/evaluation.md. Needs a design choice before building.
5. **Done in TASK-150** (family size N and the `*` / `**` tiers in every report). *Original proposal:* **State the multiple-testing bar and count of cells in every report.** Print "cells in this run: N;
   family bar t about 3.0 to 3.8" and mark rows under it as exploratory. Files: `evaluation/report.py`,
   design/finance/evaluation.md Signal lab, `signal-lab-momentum.md` readings follow-up.
6. **Done in TASK-150.** *Original proposal:* **Report top-excess t next to IC t and spread t** in the lens-facing summary (related to item 8 of
   `signal-lab-momentum.md` section 7, which asks for the spread t next to the IC t). Files: `evaluation/metrics.py`,
   `evaluation/report.py`.
7. **Open; tracked as TASK-152.** *Original proposal:* **Research follow-up (what is still open):** read Harvey, Liu and Zhu (2016) in full; find a tier 1-3
   source for block bootstrap inference with overlapping returns; look for tier 1-3 sources on IC and ICIR
   levels; and, if the Newey-West variant is kept, a published fixed-b table for it (Kiefer and Vogelsang
   2002, 2005; LLSW give none) to check the simulated critical values against. Then write a rank-IC and
   Newey-West glossary entry.

## 8. Sources

Read in full on 2026-12-09 (PDFs supplied by the user, not committed): Hodrick (1992), Lazarus et al.
(2018) and Hou, Xue and Zhang (2017). Others from abstract or search excerpts only; none of those in full.

- Harvey, C. R., Liu, Y., Zhu, H. (2016). "... and the Cross-Section of Expected Returns." *Review of
  Financial Studies* 29(1), 5-68. https://nber.org/papers/w20592 (abstract and summaries, not read in
  full; tier 1). The t > 3 figure is as quoted by Hou, Xue and Zhang (2017, abstract, p. 2; p. 3).
- Hou, K., Xue, C., Zhang, L. (2017). "Replicating Anomalies." Fisher College of Business WP 2017-03-010,
  June 2017 version, https://ssrn.com/abstract=2961979 (also NBER w23394; later *Review of Financial
  Studies* 33(5), 2020, whose counts may differ). **Read in full, 2017 working-paper version.** Tier 2.
- Hodrick, R. J. (1992). "Dividend Yields and Expected Stock Returns: Alternative Procedures for
  Inference and Measurement." *Review of Financial Studies* 5(3), 357-386.
  https://econpapers.repec.org/RePEc:oup:rfinst:v:5:y:1992:i:3:p:357-86 (**read in full**, journal
  pagination; tier 1)
- Lazarus, E., Lewis, D. J., Stock, J. H., Watson, M. W. (2018). "HAR Inference: Recommendations for
  Practice." *Journal of Business & Economic Statistics* (version read: working paper dated July 14,
  2018, PDF page numbers cited; the published version's numbering and constants should be checked once
  more before implementation). https://scholar.harvard.edu/sites/scholar.harvard.edu/files/stock/files/lazarus_lewis_stock_watson_har_inference_recommendations_for_practice_jbes_2018.pdf
  (**read in full**; tier 1)
- Secondary only (cited inside the pages above, not read): Hansen and Hodrick (1980); Newey and West
  (1987); Ang and Bekaert (2001); Boudoukh, Richardson and Whitelaw (2008); Andrews (1991).
- Local simulation: scratch script using `alpha_nodes.kernels` (section 3, Quick checks 1 and 2); not committed.
