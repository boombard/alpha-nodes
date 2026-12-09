# Signal lab inference across horizons with overlapping returns (TASK-144)

## 1. Header

- **Date:** 2026-12-08; claims verified against full texts 2026-12-09.
- **Method:** how the signal lab (M9) judges a signal when forward returns over `h` = 1, 3, 6, 12
  months overlap on monthly formation dates: the t-statistic of the mean rank IC and of the quartile
  spread, the horizon comparison, and the evidence bar to call a result convincing.
- **Covers:** `kernels/inference.py` (`nw_lag`, `naive_t`, `newey_west_t`), `kernels/cross_section.py`
  (`forward_returns`, `rank_ic`), `evaluation/metrics.py` (`tstats`), design/finance/evaluation.md Signal lab (Conventions,
  Inference) and the M9 results in `signal-lab-momentum.md`. Glossary ids covered (added by TASK-152, section 9):
  `rank-ic`, `hac-t-tests`.
- **Use case:** the default (long-only personal account, UK share dealing, retail costs). The research
  questions are about statistics and apply to any use case; only the closing verdict is use-case specific.
- **Data:** about 25 to 30 years of monthly formation dates per market (GB, DE, US); cross-sections of 80 to
  350 names (about 1000 for a broad US screen); several signals x horizons x rankings x periods per run.
- **Method of work:** the evidence (section 3) was answered first, then our code was read (section 2).
  Hodrick (1992), Lazarus et al. (2018) and Hou, Xue and Zhang (2017 working paper) were read in full
  (verified 2026-12-09, section 8); Harvey, Liu and Zhu (2016) and the secondary sources were not
  (Harvey, Liu and Zhu were read in full later, in the TASK-152 follow-up, section 9).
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

**What the re-read found (TASK-151, 2026-12-09).** The M9 notes were rewritten under the EWC t, fixed-b NW and the multiple-testing tiers (signal-lab-momentum.md, -us-broad.md, -trend-total-return.md, -gb-costs.md; N = 3,024 for the main run). What survived: the **sign and size of the pre-2009 IC** in GB and DE (the point estimates did not move), the **post-2009 decay** (market-ranked `mom_12_1` IC 0.005 to 0.027 at 1m and 0.000 to 0.063 over 1m to 12m, the US near zero throughout and DE 6m 0.063 and 12m 0.062, GB 12m 0.058; no post-2009 row at any tier), the **US zero** (also on the 1,000-name set), the **cost conclusion** for GB, and the **price-versus-total-return equivalence** of the trend signals. What did not: "t 3 to 4 means significant". Of the pre-2009 momentum and trend rows that read t 3 to 4.4 under NW, most are exploratory under the tiers (GB `mom_12_1` 3m 0.087 EWC t 3.45, DE 0.117 t 3.18); only a few clear t 3 (GB `mom_12_1` 1m 4.06, `mom_6_1` 3m 4.25, DE `pct_above_ma_200` 3m 4.47, DE `mom_6_1` 1m 5.31); and **no `mom_12_1` row in the m9_lab run (N = 3,024) reaches Holm** (at the time, Bonferroni; TASK-161 changed the tier to Holm and no cell moved). Post-2009 claims of "visible IC at NW t 1.7 to 2.5" are withdrawn (EWC t 1.3 to 2.2, exploratory). The long-only reading has the same fate: top-excess t for `mom_12_1` is 1.4 to 3.1 over the whole sample, never at tier, and GB's 12m post-2009 top excess is t 1.99. The horizon story changed with the profile: the monthly IC is front-loaded (GB pre-2009 only k = 1 at tier; DE whole sample k = 1 to 3), and the raw-IC "peak at 6m" was accumulation. The one **new** strong result is short-term reversal: GB sector-ranked `rev_1m` at 1m is the only `**` row of the m9_lab run (N = 3,024; IC -0.032, EWC t -5.59). The other runs have their own, smaller family: in the GB-costs runs (N = 504) the whole-sample GB `mom_6_1` 3m IC is `**` (market 0.042, t 4.88; sector t 5.21) and so are the JSON-only `mom_12_1` sector-ranked profile points at k = 1 and 2. The m9_lab run also has `*` rows in DE pre-2009, and the us-broad run in the broad US set. The over-rejection the simulations in section 3 found at long horizons shows in the direction of the changes: the pre-2009 market-ranked `mom_12_1` t fell by 0.2 to 0.7 from the old NW to the EWC t (GB 3m 3.81 to 3.45, 6m 3.20 to 2.56, 12m 1.80 to 1.63; DE 6m 3.17 to 2.48, 12m 1.88 to 1.54).

**Counts under the final methodology (TASK-161, 2026-12-09).** The four lab configs were rerun offline with the Holm tiers, the distinct-hypothesis count D and the BHY view in the report. Every IC, spread and top-excess value equals the TASK-151 report and no cell changed tier (Holm and Bonferroni agree on every `**` here). `**` and Holm count p-values of the N tests, so a result seen twice (a k = 1 profile point is also the h = 1 row) counts twice.

| Run | N | D | Holm discoveries (of N) | BHY discoveries, FDR 5 % (of D) | `*` bar as EWC t |
|---|---|---|---|---|---|
| `m9_lab` (GB, DE, US pinned 99) | 3,024 | 966 | 2 | 0 | 3.4 to 4.5 |
| `lab_us_broad` (US top 1000) | 864 | 276 | 0 | 0 | 3.4 to 3.85 |
| `lab_trend_tr` (price and total-return trend) | 2,160 | 690 | 0 | 40 | 3.4 to 4.1 |
| `lab_gb_costs` (GB, banded) | 504 | 168 | 5 | 60 | 3.4 to 3.76 |

What M9 found under the final methodology: one distinct result survives a family-wise bar in the main run, GB sector-ranked `rev_1m` at 1m (IC -0.032, EWC t -5.59), which is the 2 Holm discoveries (the 1m row and its k = 1 profile point), and the false-discovery view (BHY over 966 distinct p-values) finds nothing, so no momentum or trend claim in that run is a discovery at either error rate. The BHY counts of the other runs depend on the size of their family: the BHY bar scales with D and `c(D)`, so the smaller `lab_trend_tr` (D = 690) and `lab_gb_costs` (D = 168) families find 40 and 60 where the 966-cell main run finds none. They are a shortlist of where the IC sits under a smaller family, not forty or sixty independent findings, and the number is not comparable across runs. All runs share the survivor-only universes and the post-2009 decay found above.

**Couldn't check:** block bootstrap (no source read); IC thresholds from the literature; the effect of fat
tails and cross-sectional dependence on the simulations; whether LLSW's constants are optimal for the MA
dependence of overlapping returns (check 2 shows they give near-nominal size, not that they are optimal). A real-data check on Ken French
momentum or the M9 JSON reports would need the stored panels, which this task does not fetch.

## 6. Glossary changes

None at the time of writing (2026-12-08). Entries for rank IC and the lab's tests were written by
TASK-152: see section 9.10.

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
7. **Answered by TASK-152 (2026-12-09, section 9); one part still open (the published LLSW check).** *Original proposal:* **Research follow-up (what is still open):** read Harvey, Liu and Zhu (2016) in full; find a tier 1-3
   source for block bootstrap inference with overlapping returns; look for tier 1-3 sources on IC and ICIR
   levels; and, if the Newey-West variant is kept, a published fixed-b table for it (Kiefer and Vogelsang
   2002, 2005; LLSW give none) to check the simulated critical values against. Then write a rank-IC and
   Newey-West glossary entry.

## 8. Sources

Read in full on 2026-12-09 (PDFs supplied by the user, not committed): Hodrick (1992), Lazarus et al.
(2018) and Hou, Xue and Zhang (2017). Added by TASK-152 (2026-12-09, section 9; open-access copies
downloaded for the session, not committed): Harvey, Liu and Zhu (2016) read in full except Appendices A and B
(skimmed); Kiefer and Vogelsang (2005) read for the introduction, the critical-value section and Table I;
Zhang and Shao (2013) read for the introduction and the bootstrap discussion (Section 3); Zhang, Guo and Cao
(2020) read in full. Others from abstract or search excerpts only; none of those in full.

- Harvey, C. R., Liu, Y., Zhu, H. (2016). "... and the Cross-Section of Expected Returns." *Review of
  Financial Studies* 29(1), 5-68, doi:10.1093/rfs/hhv059. **Read in full, published RFS text** (author copy,
  https://people.duke.edu/~charvey/Research/Published_Papers/P118_and_the_cross.PDF; page numbers in
  section 9 are the printed RFS pages), except Appendices A and B (skimmed through the main text's
  summary of them). Tier 1. The earlier line in this note, that the t > 3 figure is as quoted by Hou, Xue and
  Zhang, is replaced by section 9.2.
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
- **Added by TASK-152 (section 9).**
- Kiefer, N. M., Vogelsang, T. J. (2005). "A New Asymptotic Theory for Heteroskedasticity-Autocorrelation
  Robust Tests." *Econometric Theory* 21(6), 1130-1164. **Working-paper version read in part** (CAE Working
  Paper 05-08, January 2005, https://cae.economics.cornell.edu/05-08.pdf): abstract, Section 3.3 and Table I
  (Bartlett critical values), not the proofs. Tier 1. The published version was not read.
- Zhang, X., Shao, X. (2013). "Fixed-smoothing asymptotics for time series." *Annals of Statistics* 41(3),
  1329-1349, https://arxiv.org/abs/1204.4228 (arXiv version; read in part: introduction and the bootstrap
  discussion in Section 3, not the Edgeworth proofs). Tier 1. Used as the review of the bootstrap-for-HAC
  literature (Gonçalves-Vogelsang, Lahiri, Götze-Künsch, Hall-Horowitz, Andrews).
- Gonçalves, S., Vogelsang, T. J. (2011). "Block Bootstrap HAC Robust Tests: The Sophistication of the Naive
  Bootstrap." *Econometric Theory* 27(4), 745-791, https://econpapers.repec.org/RePEc:cup:etheor:v:27:y:2011:i:04:p:745-791_00
  (**abstract and the Zhang-Shao description only; no open full text found**). Tier 1.
- Zhang, F., Guo, R., Cao, H. (2020). "Information Coefficient as a Performance Measure of Stock Selection
  Models." arXiv:2010.08601, https://arxiv.org/abs/2010.08601 (**read in full**; unrefereed practitioner
  working paper from a bank's research team; tier 4, used only for what practitioners believe and for its
  simulations).
- Ding, Z., Martin, R. D. (2017). "The fundamental law of active management: Redux." *Journal of Empirical
  Finance* 43, 91-114, https://econpapers.repec.org/RePEc:eee:empfin:v:43:y:2017:i:c:p:91-114 (**abstract and
  search summaries only**; paywalled). Tier 1-2.
- Romano, J. P., Wolf, M. (2005). "Stepwise Multiple Testing as Formalized Data Snooping." *Econometrica*
  73(4), 1237-1282, https://econpapers.repec.org/RePEc:ecm:emetrp:v:73:y:2005:i:4:p:1237-1282 (**abstract only**). Tier 1.
- Harvey, C. R., Liu, Y. (2020). "False (and Missed) Discoveries in Financial Economics." *Journal of Finance*
  75(5), 2503-2553, https://arxiv.org/abs/2006.04269 (**abstract only**). Tier 1.
- Not obtained: the published JBES 36(4) version of Lazarus et al. (2018). The Harvard author page returned
  403 and the UCL repository copy (https://discovery.ucl.ac.uk/10160486/1/har_JBES_v8.pdf) is the same
  July 14, 2018 manuscript as the Zotero copy (text identical). Question 5 therefore stays open.
- Local simulations (scratch scripts, not committed): section 9.3 (check 3, studentized block bootstrap) and
  section 9.5 (the lab's critical values against Kiefer-Vogelsang Table I).

## 9. Follow-up, TASK-152 (2026-12-09)

Questions left open by section 7 item 7. Method of work as in section 1: the evidence was answered first
(9.2 to 9.6), then the lab as built by TASK-147 to 150 was compared with it (9.7). Use case: the default
(long-only personal account), as in section 1. The lab's conventions are in
design/finance/evaluation.md, Signal lab (Inference, Multiple testing). **Trust: moderate to good** for
questions 1 and 4 (primary sources read; one simulation agrees with a published table), **moderate** for
question 2 (theory read at second hand, one small simulation), **low** for question 3 (no tier 1-3 threshold exists
in what was found), and question 5 is **still open**.

### 9.1 What was and was not available

Zotero ("finance" collection) had none of the new papers, so the user chose open-access copies. Read in full:
Harvey, Liu and Zhu (2016, published RFS text, except Appendices A and B), Zhang, Guo and Cao (2020). Read in
part: Kiefer and Vogelsang (2005, Table I and the critical-value section), Zhang and Shao (2013, the
bootstrap discussion). Abstract only: Gonçalves and Vogelsang (2011), Ding and Martin (2017), Romano and Wolf
(2005), Harvey and Liu (2020). No open full text was found for those four. Section 8 lists each.

### 9.2 Q1. Multiple testing: what Harvey, Liu and Zhu (HLZ) propose

Page numbers are the printed RFS pages.

- **The question they ask.** 316 factors from 313 papers (250 published) have been proposed to explain the
  cross-section of expected returns, and many more were tried and never published (pp. 6, 8). With that many
  looks, the single-test cutoff (t = 2) is not a valid criterion (abstract, p. 5). Their object is the
  community-wide hurdle for a *newly proposed factor*, and it rises over time as the count of tried
  factors rises (Figure 3, p. 25; conclusion, p. 36).
- **What kind of test they adjust.** A two-sided single test of one factor (footnote 26, p. 23: p-values are
  two-sided; t is converted to a p-value with the normal as an approximation to the t, p. 24). The t-statistics
  are the published ones, **taken as given**, "econometrically sound with respect to the usual suspects
  (heteroscedasticity, autocorrelation, clustering, outliers, etc.)" (p. 23). So HLZ say nothing about *how* to
  compute a t from an overlapping series; that is the HAC question of section 3.
- **Three p-value adjustments for M tests** (pp. 17-22, Table 3):
  - **Bonferroni**: multiply each p by M (or test at `alpha / M`); controls the family-wise error rate (FWER,
    the chance of at least one false discovery); valid under **any** dependence.
  - **Holm**: step-down on the sorted p-values, reject `p(b) <= alpha / (M + 1 - b)` until the first failure;
    controls FWER under any dependence and "is uniformly more powerful than Bonferroni" (p. 20). Bonferroni's
    only merit is simplicity.
  - **Benjamini-Hochberg-Yekutieli (BHY)**: step-up, reject up to the largest `b` with
    `p(b) <= b alpha / (M c(M))`; controls the false discovery rate (FDR, the expected share of false
    discoveries among the discoveries). With `c(M) = sum_{j<=M} 1/j` it is valid under **arbitrary**
    dependence; with `c(M) = 1` only under independence or positive dependence (pp. 20-22). They do not say which
    of FWER and FDR is right and report both (p. 17).
- **Hurdles they find** (t-equivalents, normal approximation; 5 % unless stated).
  If all tried factors were the 316 published ones (M = R; pp. 24-26): Bonferroni 3.78 in 2012 (4.00 by 2032),
  Holm 3.64 at 316 factors (3.29 at 113), BHY at 1 % FDR 3.39, at 5 % FDR 2.78.
  Allowing for hidden tests (Appendix A, a simulation that assumes **independent** t-statistics; 71 % of tried
  factors estimated missing; p. 28): Bonferroni 4.01, Holm 3.96, BHY 3.68 (1 %) and 3.18 (5 %); with
  `c(M) = 1`, 3.17 and 3.05.
  With a model that lets the strategy returns correlate (Section 4, pp. 29-35, Table 5): across correlation
  `rho` from 0 to 0.8 the FWER (5 %) hurdle runs 3.35 to 3.91 (baseline, `r = 1/2`) and 3.44 to 4.17 (more
  hidden tests), the FDR (1 %) hurdle 2.88 to 3.25 and 3.30 to 3.55; the estimated number of tests tried is
  1,297 to 5,392. They read the evidence as `rho` about 0.2 (0.15 in S&P Capital IQ data for 1985-2014; 0.05
  in McLean and Pontiff; p. 35), and summarise "3.9 and 3.0 to control FWER at 5 % and FDR at 1 %" (p. 35).
- **The recommendation is "t > 3.0 for a new factor"** (p. 37; p-value 0.27 %), with two stated softenings
  and one hardening: a factor derived from first principles may use a lower hurdle, but "2.0 is no longer
  appropriate" even for those (pp. 7, 37); 3.0 is "likely too low" because published factors undercount
  the tests (p. 37). Other stated limits: the tests are unconditional (p. 7), the hidden-test count is
  unobservable and enters through a model (p. 28), and a statistical hurdle cannot rule out
  economic non-factors that clear it (p. 36).
- **Dependence.** Under positive dependence all three procedures become conservative; in the limit of perfectly
  correlated tests no adjustment is needed (Section 3.7.1, p. 27). HLZ handle it by a parametric model of
  the contemporaneous correlation (Section 4) and point to resampling approaches (permutation and bootstrap
  tests that "take the correlation structure into account and no model is needed", p. 29, citing Westfall 1993
  and Ge et al. 2003) without using them.

**How it applies to a single research lab.** The machinery is generic and fits our case: a set of p-values
from many tests on the same data, some dependent. Three things do not carry over.
(a) HLZ's 3.0 is a hurdle for a *community* that has tried over a thousand factors on the same US data; it is
not the family-wise bar for a lab's own 336 or 3,024 cells. It is the right order of magnitude as a lower
bound, not a derivation for our N.
(b) Our cells are not 3,024 distinct hypotheses. The same signal is read at several horizons, in two rankings,
in `all` and in the pre and post periods (`all` contains both halves), and the profile's k = 1 point equals
the h = 1 IC row (evaluation.md, Horizon profile). That is the strong positive dependence in which HLZ say
Bonferroni and Holm are conservative and perfect dependence needs no correction. The number of distinct
economic hypotheses is nearer signals x markets (about 20) than N.
(c) Holm is free: same assumptions and guarantee as Bonferroni, and more powerful. BHY with `c(M)` is the
dependence-proof FDR view and fits a lab whose product is a shortlist, not a proof (it tolerates a stated
share of false leads). Resampling the dates jointly across all cells, as Romano and Wolf (2005; abstract only:
stepwise FWER control that "implicitly captures the joint dependence structure of the test statistics") and
HLZ's own pointer describe, would take our dependence into account without a model. The lab keeps every
per-date series, so the inputs exist; whether the gain is worth building is a judgement for 9.7.
Harvey and Liu (2020, abstract only) add a double bootstrap that sets a hurdle for a given FDR and weighs missed
discoveries against false ones; not read.

### 9.3 Q2. Resampling for the mean of a series built from overlapping returns

- **Theory found (tier 1, second hand).** Gonçalves and Vogelsang (2011; abstract and the description in Zhang
  and Shao 2013): block bootstrap tests of the mean scaled by a HAC variance (the "naive" block bootstrap, with
  the i.i.d. bootstrap as the special case) share the fixed-b limit distribution and are "much more accurate than
  the standard normal approximation", increasingly so for a larger bandwidth. Zhang and Shao (2013, read in
  part): in the Gaussian location model the fixed-b approximation has error of order `1/T` for two-sided tests,
  against a worse order for the small-b (normal) approximation; they prove second-order correctness only for a
  new Gaussian dependent bootstrap, and for the moving block bootstrap "rigorous theoretical justification seems
  very difficult", the block length being "an important problem" not solved (end of Section 3). The older
  block-bootstrap refinements (Lahiri; Götze and Künsch; Hall and Horowitz; Andrews, as cited there) are for
  increasing-bandwidth asymptotics, and whether a bootstrap beats `o(1/T)` when studentised by a HAC
  estimator was an open problem before Zhang and Shao. I found **no tier 1-3 simulation at n of 144 to 360 with
  `MA(h - 1)` overlap** (the closest are the papers above, which use AR-type designs).
- **Check 3 (run, not from a paper).** Same null design as checks 1 and 2 of section 3 (150 names, normal 6 %
  monthly returns, AR(1) signal phi = 0.9 with zero true IC, the lab's `forward_returns` and `rank_ic`, 156
  dates so `n` = 144 to 155 after the last `h` are dropped, 5 % two-sided, 1,000 replications per row, standard
  error about 0.7 percentage points). The lab's two tests as built, plus a studentised moving block bootstrap in
  the Gonçalves-Vogelsang style: resample blocks of the IC series (399 draws, block length `l`), recompute the
  Newey-West t (lag `S - 1` as in the lab, no small-sample factor) about the original mean, and reject when
  the original `|t|` exceeds the 95th percentile of the draws.

  | n | h | EWC `t_nu` | NW, fixed-b value | block bootstrap `l = max(h, 4)` | block bootstrap `l = 2 max(h, 4)` | NW read against 1.96 |
  |---|---|---|---|---|---|---|
  | 155 | 1 | 0.048 | 0.057 | 0.057 | 0.055 | 0.088 |
  | 150 | 6 | 0.046 | 0.058 | 0.045 | 0.043 | 0.092 |
  | 144 | 12 | 0.062 | 0.088 | 0.053 | 0.064 | 0.134 |

  Read: all three corrected tests are within about 1 to 4 points of 5 % here; the fixed-b NW t is the least
  accurate at h = 12 (8.8 %, as in check 2) and the bootstrap and EWC are the best, with no measurable gap
  between them. Caveats: one data-generating process; the IC series is near-normal, which is the case where
  the bootstrap has least to add; block length was not tuned.
- **What a bootstrap would add next to the HAC tests.** For the mean of one series: not much on this
  evidence. The EWC test is already near nominal and needs no tuning (`nu` and `t_nu` follow from `n`); a
  block bootstrap adds a block-length choice and cost. Where it could earn its place is (i) series with
  heavy tails or heteroskedasticity (spread and top excess more than IC), which no check here covers, and
  (ii) **joint resampling across all cells for multiple testing** (9.2), where it is the standard route to a
  dependence-aware family bar.

### 9.4 Q3. IC and ICIR levels that are economically meaningful

- **Tier 1-3: nothing found** that fixes a threshold for a monthly rank IC or for the information ratio of an IC
  series. What exists is theory. Grinold's fundamental law (1989; not read) and Ding and Martin (2017, abstract
  only) relate the ex-ante information ratio of an optimal portfolio to the mean IC, the number of assets and the
  **volatility of the IC over time**: it rises with the first two and falls with the third. That makes ICIR
  (mean IC over its standard deviation) the right summary of consistency, but it is a relationship, not a
  threshold, and it is for an unconstrained optimal portfolio (a long-only account with costs gets less).
- **Tier 4 (read in full, Zhang, Guo and Cao 2020):** "it is well accepted that a realistic stock selection
  model can hardly have an IC materially different from 0 ... a stellar model, for example, may often have an
  IC of 0.05 or 0.1" (p. 1, citing Ding and Martin and a vendor model review, neither a threshold study). Their
  simulations show a cross-sectional IC from N names has a static sampling error of about `1/sqrt(N - 3)` (so
  about 0.1 at N = 100) and that the time-varying part dominates the variability of realised ICs: of about two
  dozen published models, all but one had a standard deviation at least three times the mean (up to 11 times;
  Table 5 and the text after it). They also say the IC maps to a quintile spread but give no mapping to
  returns. This agrees with the lab's use of the mean over dates and its t, and is no basis for a cut-off.
- **My arithmetic, not a source.** Under a bivariate normal signal and return, the expected return of the top
  quartile minus the cross-section mean is `IC x sigma_cs x 1.27` (1.27 is the mean of a standard normal given it
  is in the top 25 %), with `sigma_cs` the cross-sectional standard deviation of the horizon return. For
  `sigma_cs` of about 8 % a month (an assumption; the lab's panels could measure it) an IC of 0.03 is about
  0.3 % a month, 3 to 4 % a year **before costs**, which a long-only account loses largely to turnover and
  spreads. So an IC level is worth reading only through the quantity the lab already reports (net top excess,
  with its own t); the IC adds the consistency story.
- **Verdict Q3:** no threshold can be quoted. The defensible reading is t (at the family tier), stability across
  markets and periods, and net top excess in return units. The question stays "unguarded" in section 4, and
  guarding it by a published number is not possible with this evidence.

### 9.5 Q4. Fixed-b critical values for the Bartlett kernel

Kiefer and Vogelsang (2005, Table I) tabulate right-tail critical values of the Bartlett-kernel `t_b` for
`b = M/T = 0.02, 0.04, ..., 1.0` at 90, 95, 97.5 and 99 %, simulated with 50,000 replications and 1,000-step
Brownian-motion approximations, and recommend using the value for `b = M/T` and interpolating between grid
points (Section 3.3). Their Bartlett weights are `1 - |j|/M`, so `M` is our `S` (our `lags + 1`). The two-sided
5 % value is the 97.5 % column. The lab's simulated null (`nw_fixed_b_crit`, 20,000 iid normal series,
no small-sample factor, `lags = S - 1`) against the table, linearly interpolated:

| n | S | b = S/n | Kiefer-Vogelsang 97.5 % | lab (current code) | difference |
|---|---|---|---|---|---|
| 100 | 13 | 0.130 | 2.325 | 2.323 | -0.003 |
| 144 | 16 | 0.111 | 2.269 | 2.231 | -0.037 |
| 200 | 19 | 0.095 | 2.221 | 2.209 | -0.012 |
| 288 | 23 | 0.080 | 2.179 | 2.173 | -0.005 |
| 360 | 25 | 0.069 | 2.151 | 2.159 | +0.008 |

**They agree.** Differences are within what the two simulations' own noise allows (a quantile standard error of
about 0.02 for either, plus the grid interpolation and the finite `n` of the lab against the asymptotic table).
The values quoted in section 3 and in TASK-152 (about 2.26 at n = 144 and 2.19 at n = 288) came from an earlier
20,000-draw run; the cached values the lab uses now are 2.23 and 2.17, and all of them lie within 0.04 of the
published numbers. The published values are 1.96 plus roughly 0.2 to 0.3 here, so reading NW against 1.96 is
too lenient exactly as section 3 found. Table I is tier 1 and is a table of simulated quantiles; no closed form
exists except at `b = 1`. This also supports the choice of fixed-b over small-b asymptotics: Zhang and Shao
(2013, introduction) report that Jansson and Sun, Phillips and Jin (cited there) prove the fixed-b
approximation has a smaller error order than the normal one in the Gaussian location model.

### 9.6 Q5. LLSW constants against the published JBES version: parked

The Zotero PDF is the July 14, 2018 manuscript ("har_JBES_v8"). The only other copy found online (UCL
repository, "har_JBES_v8.pdf") has identical text. The published JBES 36(4), 541-559 (doi
10.1080/07350015.2018.1506926) could not be fetched (the Harvard author page returned 403). So the constants
`S = ceil(1.3 sqrt(T))`, `nu = floor(0.4 T^(2/3))` and the rounding of footnote 3 are checked only against the
manuscript, where they appear as in section 3 (abstract; eq. 3; the text after eq. 4). **Parked: the user has no access to the
published version (2026-12-09); reopen if a copy becomes available.** The risk is probably small (the indexed abstract of the published version gives the same
`S = 1.3 T^(1/2)` rule and the EWC recommendation; a search summary does not show the `nu` constant) but that
is not a check.

### 9.7 Ours vs evidence (TASK-152 additions)

| Aspect | Ours | Evidence | Gap | Severity |
|---|---|---|---|---|
| Family-wise bar | (Until TASK-161.) Bonferroni over every defined EWC p in the run (N up to 3,024), tier `**` also needs t 3 (evaluation.md, Multiple testing) | Holm dominates Bonferroni with the same guarantee (HLZ p. 20); BHY gives the dependence-proof FDR view (pp. 20-22) | Bonferroni is the weakest FWER choice, and N counts nested and duplicate cells, so the bar is too high for the distinct hypotheses; the header already says "upper bound" | weak (conservative, lost power only) |
| Family size | (Until TASK-161, which adds the distinct count D.) Counts all, pre and post, both rankings, every profile point (incl. k = 1 = the h = 1 row) | HLZ: dependence makes Bonferroni and Holm conservative (p. 27); a lab has about signals x markets distinct hypotheses | N is an overcount of distinct tests by one to two orders of magnitude | weak |
| Dependence-aware bar | None; stated as an upper bound | Resampling dates jointly captures dependence without a model (HLZ p. 29; Romano and Wolf 2005, abstract) | Not built; inputs exist | optional |
| "t 3" tier | `*` when `p_ewc < 2 norm.sf(3)` (about 0.0027), which is HLZ's 3.0 as a p-value | HLZ's t is normal-approximated (p. 24); our p comes from `t_nu` | In EWC-t units the `*` bar is about 3.4 to 4.0 (nu 10 to 20; n 144 to 360), `**` at N = 3,024 about 5.6 to 7.7. The p-based rule is the correct translation; the "t 3" label misleads | weak (wording) |
| Pre-registered signal | One tier set for all signals | HLZ: lower hurdle for theory-derived factors, but 2.0 is too low (pp. 7, 37) | The doc treats every test alike, so 12-1 momentum is graded like a scan | ok (use-case choice) |
| Resampling | None | Studentised block bootstrap near nominal, no better than EWC (check 3); theory second-hand | No gap for single-series inference | none |
| Critical values | Simulated fixed-b, 20,000 draws | Kiefer-Vogelsang Table I agrees within 0.04 (9.5) | None | ok |
| IC level | No threshold, t and net top excess carry the verdict | No tier 1-3 threshold exists (9.4) | None to close with this evidence | ok |
| Constants | Manuscript values | Published version not read | Check open (9.6) | open |
| **use case:** long-only | Top excess has its own t and tier | IC to return conversion is `IC x sigma_cs x 1.27` before costs (my arithmetic, 9.4) | Read the verdict from net top excess, not IC | ok |

### 9.8 Verdict

**In general.** The follow-up confirms the lab's choices where it could check them: the fixed-b critical
values agree with the published table, resampling would not improve the single-series test, and no source
supports an IC threshold the lab lacks. The one real change is multiple testing: the lab uses the crudest
sound bar (Bonferroni on an overcounted family) where Holm costs nothing and a distinct-hypothesis count, or a
resampled bar, would be more honest. Direction: the lab errs on the side of too few discoveries, which suits a
research gate before M10 and M12 trust a weight.

**use case:** long-only personal account: act on net top excess at the holding horizon, with its EWC t read
against the family tier. Most pre-2009 momentum rows are exploratory under the lab's tiers (section 5, TASK-151
reading); the changes above could move a few rows from exploratory to `*` (Holm, distinct-hypothesis count) but would
not lift post-2009 rows, whose EWC t are 1.3 to 2.2.

**As one lens input.** No change to the lens path: inference is a research-gate matter.

### 9.9 Proposed tasks (not created)

1. **Done in TASK-161.** **Holm adjustment in the report tiers.** Replace the Bonferroni test in `tier` by Holm over the family's
   p-values (`**` when the Holm-adjusted p is below 0.05 and p < P_T3), keep the `*` tier, report both counts.
   Files: `evaluation/report.py`, design/finance/evaluation.md (Multiple testing), `notebooks/signal_lab_guide.py`
   (same change, per CLAUDE.md), tests in `packages/alpha_nodes/tests/evaluation/`.
2. **Done in TASK-161.** **State the distinct-hypothesis count beside N.** Count cells once (drop the duplicate k = 1 point,
   count `all` but not `pre` and `post`, or count signal x market), print it and the BHY (FDR 5 %) count of
   discoveries next to the Bonferroni and Holm ones as a second view. Same files as 1.
3. **Done in TASK-161.** **Reword the `*` tier as a p-value bar with its t-equivalent.** "p < 0.0027, t about 3.4 to 4.0 at the
   row's `nu`", so a reader does not read it as EWC t 3. Files: `evaluation/report.py`, evaluation.md.
4. **Spike (optional, after 1 and 2): resampled family-wise bar.** A joint date-resampling (Romano-Wolf style
   stepdown, reading the full paper first) over the market-ranked cells; compare with Holm on the M9 JSON
   series; build only if it changes which rows are `**`. Files: a spike under `spikes/` and a note.
5. **Check LLSW constants against the published JBES version.** Parked: the published version is not
   accessible (2026-12-09). If a copy becomes available, add one paragraph to section 9.6. `hac-t-tests` stays `verified`
   (against the July 2018 manuscript); this check only confirms the LLSW constants against the published
   JBES text, and the entry is demoted to `draft` if any of them differ. No code.
6. **Optional: fat-tailed null for spread and top excess.** The checks here use near-normal IC series; run
   check 2 and check 3 on heavy-tailed return series to see whether the EWC and fixed-b sizes hold for the
   spread and top-excess series. Files: a note in this file only.

### 9.10 Glossary changes

Two entries written, in `packages/alpha_nodes/src/alpha_nodes/glossary/`:
- `hac-t-tests` (EWC and Newey-West fixed-b tests, naive t as foil): **verified** against the Lazarus et al.
  July 2018 manuscript (read in full), Kiefer-Vogelsang (2005) Table I (the paper was read in part: Section 3.3
  and the table) and Hodrick (1992). The check of the LLSW constants against the published JBES text is parked
  (9.6, 9.9 item 5: no access to the published version): it only confirms them, and the entry is demoted to `draft` if any differ.
- `rank-ic`: left **draft**. The definition is our own code's and textbook; no tier 1-3 source for the rank
  (Spearman) form was read in full, and Zhang, Guo and Cao (2020) is tier 4. Promote when a source for the
  definition is read.
