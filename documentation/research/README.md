# Method research

Evidence reviews of the methods alpha-nodes implements: calc fields, lens components,
scoring rules and campaign gates. Each note asks whether our exact implementation is
supported by credible research, and where it departs from it. Notes are written with the
project skill `/lens-research` (`.claude/skills/lens-research/SKILL.md`), which wraps the
user-level `quant-research` skill.

How this fits with the rest of the docs:

- **Glossary entries** (`packages/alpha_nodes/src/alpha_nodes/glossary/`) hold the one
  definition of each term. A note's sources are what lets an entry move from `draft` to
  `verified` (see design/core/glossary-units.md, Glossary), and the entry's Sources section links back
  to its note. `verified` means the definition is standard and sourced; whether the signal
  is worth using is the note's verdict.
- **Design docs** (design/finance/) keep the policy and the reasons for it. When a
  note leads to a change, the task that makes it updates the design doc.
- **Names stay here.** Papers, authors and investors are cited in notes and glossary
  Sources sections, never in prompt notes or lens prompts (no priming).

## Writing a research task

A research task states the problem and asks open questions. It doesn't propose answers.
Listing candidate methods ("A vs B vs C?"), thresholds or rules in a question steers the
research toward picking one of them, and that defeats the evidence review.

- Phrase each question as the problem to solve ("How should significance be tested for
  overlapping returns?"), not a choice between named options.
- Say that any approach is in scope, including changing what is measured.
- Keep our implementation (code paths, current method) in a separate step that comes
  after the evidence: first what best practice is, then how we compare with it.
- Context the research needs (data size, frequency, use case, related tasks) is fine.
  Candidate answers are not.

## Note template

`<slug>.md`, named after the method (e.g. `momentum-12-1.md`, `roic-pre-gate.md`):

1. **Header**: date, the method, the glossary ids and code paths covered, and the use
   case assumed. The default is a long-only personal account in liquid listed equities
   across the broker's countries, with retail costs and no shorting or leverage.
2. **Spec as implemented**: signal definition, basis, windows, minimum history, data
   handling, parameters, scoring and cadence, each with a `file:line` reference, and how
   it compares with the TA-Lib reference (`../reference/ta-lib/`) for technical indicators.
3. **Evidence**: the concept, key papers, replications and reviews, credibility and
   trust rating, any quick check that was run (quant-research's answer shape, condensed).
4. **Ours vs evidence**: the gap table (aspect, ours, evidence, gap, severity). Gaps that
   follow only from the use case are marked **use case:**.
5. **Verdict**: first in general, then for the use case in the header (marked
   **use case:**), and for the method's role as one lens input.
6. **Glossary changes**: entries upgraded to `verified`, or left as `draft` and why.
7. **Proposed tasks**: one per gap worth acting on, with the files involved.
8. **Sources**: full citations with links.

## Library evaluations

Besides method notes, this folder holds **library evaluations**: reports that survey the Python
tooling for a part of the system against writing our own, test the leading option with a spike
on real data, and end with a recommendation the user approves before anything is built
(design/finance/evaluation.md, Evaluation: "Libraries before code"). Each is `library-evaluation-<topic>.md`,
the spike code lives under `spikes/<milestone>-<topic>/` with a README of commands (state in
its gitignored `.spike_state/`), and the report follows this outline:

1. Header: date, question, scope.
2. Requirements, from the design docs and the milestone.
3. Candidates table: one row per library (release, activity, licence, Python and pandas support
   actually tried, install weight, statistical correctness read in the code, grouping, fit),
   plus what was searched and dropped.
4. Component verdicts: use X, write our own, or wrap X.
5. Spike results and cross-checks, with the commands to reproduce them.
6. Recommendation: choice per component, package placement, what is reused by other milestones.
7. Risks and what would change the choice.
8. Proposed task list for the rest of the milestone.
9. Sources.

Portfolio libraries (M13): [library-evaluation-portfolio.md](library-evaluation-portfolio.md) (TASK-199; spike in `spikes/m13-portfolio/`).

Reading guide for the three M13 notes (library evaluation, optimisation methods, expected returns) with toy examples and sliders: [notebooks/portfolio_guide.py](../../notebooks/portfolio_guide.py), open with `uv run --group notebooks marimo edit notebooks/portfolio_guide.py`.

## Index

| Note | Method | Covers | Date | Verdict |
|---|---|---|---|---|
| [price-behaviour.md](price-behaviour.md) | price_behaviour lens: 12-1 momentum, price vs 200-day average and slope, volatility, max drawdown, absolute scoring | `momentum-12-1`, `moving-average`, `volatility`, `max-drawdown`, `drawdown-dates` verified; 5 price entries left draft | 2026-12-08 | Definitions standard, no wrong gaps. Momentum real but flat since 2009; 2/3 of weight on one factor; thresholds uncalibrated; absolute scoring where evidence is relative |
| [library-evaluation-signal-lab.md](library-evaluation-signal-lab.md) | Signal-lab tooling (library evaluation, M9.1) with a 12-1 momentum spike on US large caps 1995-2008 | alphalens-reloaded, ml4t-diagnostic, pyfolio/empyrical-reloaded, statsmodels, linearmodels, qlib vs own; speed benchmark | 2026-12-08 | Approved 2026-12-08: write the lab ourselves on numpy/scipy in `alpha_nodes` (no new runtime dependency); statsmodels as test oracle only. Spike: IC 0.031 (t_NW 1.95), 3-month t drops 2.58 to 1.78 under Newey-West; matches scipy, alphalens and Ken French (corr 0.86) |
| [library-evaluation-portfolio.md](library-evaluation-portfolio.md) | Portfolio tooling (library evaluation, M13.1): optimisers, risk models, backtesters against our own; four long-only GB portfolios on the lab panel with cross-checks | skfolio, Riskfolio-Lib, PyPortfolioOpt, cvxpy, bt, vectorbt, ml4t-backtest, zipline-reloaded; scipy#26388 | 2026-12-11 | proposed: own kernels and loop, cvxpy as the only new dependency; awaiting approval |
| [portfolio-optimisation-methods.md](portfolio-optimisation-methods.md) | Literature review (M13): Black-Litterman, robust/worst-case risk, CVaR/CDaR and cross-validated selection against shrunk MV and 1/N; the skfolio question | DeMiguel et al., Jagannathan-Ma, Scherer, Lim et al., Bailey et al., skfolio | 2026-12-12 | Not now for all four; keep own cvxpy model; skfolio not justified. Mostly abstract-level reading |
| [expected-returns.md](expected-returns.md) | Literature review (M13): turning deterministic signal scores into expected returns: Grinold's rule (own volatility against dispersion), IC estimation and shrinkage, parametric and score-weighted alternatives, momentum time variation, costs and alpha decay, blending several signals | Grinold-Kahn rule, Qian-Hua, Brandt et al., Garleanu-Pedersen, DeMiguel et al., Asness et al., Daniel-Moskowitz; two own checks in `spikes/m13-portfolio/` | 2026-12-12 | mu = IC x one cross-sectional dispersion x blended unit score (equal-weight-shrunk blend, walk-forward IC); own-volatility scaling adds a volatility tilt in GB (+31 to 33 % held-name volatility); 4 policy arms to backtest; 15 papers wanted |
| [factor-regression.md](factor-regression.md) | Literature review (M13 follow-up): Fama-MacBeth on scores as the blend estimator (identity with `R b = IC`, ridge), factor models for mu, factor covariance against Ledoit-Wolf, residual momentum, free UK factor data | Lewellen, Gu-Kelly-Xiu, Kozak-Nagel-Santosh, Ledoit-Wolf 2003/2017, Blitz-Huij-Martens, French/AQR/Northumbria/Exeter factors; three own checks in `spikes/m13-portfolio/` | 2026-12-12 | FM slope = `D x R^-1 IC` exactly; name ridge FM beside IC blend; no betas x premia for mu; evaluate single-index LW and PCA factor covariance as arms; queue residual momentum (rank corr 0.67 to 0.73 with `mom_12_1`, below the 0.8 bar); French Europe and AQR GBR factors are current |
| [signal-lab-momentum.md](signal-lab-momentum.md) | Signal-lab demo gate (M9.11): 12-1 momentum and six other price components in GB, DE and US, pre and post 2009, market and sector ranking, with assumed costs | `momentum-12-1` and the `price_behaviour` components, measured | 2026-12-08 | Momentum IC positive in all three markets pre-2009 and about halved or gone after (US zero); quartile spreads weak, GB costs decide; reproduces the spike; budget met |
| [m10-peer-ranking-demo.md](m10-peer-ranking-demo.md) | M10 demo gate (TASK-172): ranked momentum dossier and risk profile on the shared store; peer-set sizes, hand checks, lab comparison | `momentum_rank`, `risk_profile`, `peer_distribution`, measured | 2026-12-10 | 93rd percentile (Q4) of 339 GB peers on HFG.L; three hand checks and the lab at the same date match exactly; 3 AT candidates fall back to the pool |
| [m11-ai-momentum-demo.md](m11-ai-momentum-demo.md) | M11 demo gate (TASK-176): AI `momentum_context` and baseline `price_behaviour` stances side by side on 20 candidates (5 samples), and the live leakage probe (GB, n=100) | `momentum_context`, `price_behaviour`, leakage probe, measured | 2026-12-11 | stances agree exactly on 6 of 19 (the AI breaks the baseline's flat middle); probe year-within-one 19 % against 10.8 % chance, lower bound 12.5 %: not backtest-valid; cost about $0.16 |
| [mvp-demo.md](mvp-demo.md) | MVP demo gate (TASK-214): live ranked Europe + US campaign (`runs/mvp.yaml`) to portfolio weights, with the score-only warm-up, funnel per cell and app review | `signal_scores`, ranked draw, nested quotas, portfolio | 2026-12-13 | run 1: 36 of 40 accepted, 13 names all UK (cross-market `mu` scale not comparable); rerun 1 (IC pooling 0.5, region cap 0.6): 41 accepted, 19 names, Europe 60% / Americas 40%; rerun 2 (30/30/40 UK / continental Europe / US sub-region caps): 38 accepted, 19 names, all caps bind; total LLM spend about USD 0.48 (run 1 0.22, accidental rerun 0.22, reruns 0.00 and 0.04) against the 0.20 per-run ruling |
| [mvp-continental-weight.md](mvp-continental-weight.md) | Why the Western Europe bucket of the 30/30/40 MVP portfolio is thin (TASK-227): per-name table, portfolio-only variants (pooling, region caps, `max_weight`, sector cap, `top_n_equal`), marginal analysis, attribution of ASML.AS, CRBN.AS, DB1.DE and HAVAS.AS | `portfolio` build and optimiser, `signal_scores` on `campaign-97efddc675fa`; no library change | 2026-12-13 | Supply is not thin (11 of 12 names optimised); ASML.AS and CRBN.AS miss by 1.1 and 0.2 bp per month at the margin of a near-linear objective, with the 25% Industrials cap taking 15.1 of the 30; whole-share and minimum-trade sizing remove two orders; HAVAS.AS lost to one leading NaN return (listed 2024-12-16); no config change, `max_weight` 0.07 is the lever if wanted; no LLM spend |
| [signal-lab-inference.md](signal-lab-inference.md) | Signal-lab inference across horizons with overlapping returns: NW t on rank IC and spread, horizon comparison, multiple testing | `kernels/inference.py`, `kernels/cross_section.py`, `evaluation/metrics.py`; glossary: `rank-ic` (draft), `hac-t-tests` (verified) | 2026-12-08 | Direction right (rank IC, overlap-widened NW lag, naive t as foil) but null simulation shows lab NW t rejects 12 to 13 % at 6m and 12m (nominal 5 %); no multiple-testing bar, horizons not on a common scale. 7 proposed tasks |
| [signal-lab-rev-costs.md](signal-lab-rev-costs.md) | Does a long-only one-month reversal portfolio (`rev_1m_neg`) survive costs in GB and DE, plain and with a 0.5 holding band | `rev_1m_neg` in `evaluation/signals.py`, `runs/lab_rev_costs.yaml`; band and net excess in design/finance/evaluation.md (Signal lab) | 2026-12-09 | Market-ranked reversal does not survive costs in GB or DE; best case GB sector-ranked 3m, net 0.13 % (plain) or 0.27 % (banded) per quarter on an exploratory gross t, thin margin; DE only pre-2009; bid-ask bounce and survivorship unmeasured |
| [signal-lab-candidates.md](signal-lab-candidates.md) | Which other price signals deserve a lab run: TA-Lib indicators, long-term reversal, seasonality, residual momentum, 52-week high, information discreteness, volume; a pre-registered shortlist | `evaluation/signals.py`, design/finance/evaluation.md (Signal lab); TA-Lib reference | 2026-12-09 | Shortlist fixed before any run: `season_1y` and `season_2_5` are the primary family (6 tests over GB, DE, US_broad, Holm over 6, power about 20 % at IC 0.02), `ltrev_60_13` secondary; TA-Lib indicators are short-return proxies; residual momentum and frog-in-the-pan deferred; 52-week high and volume signals rejected |
| [signal-lab-lowrisk.md](signal-lab-lowrisk.md) | Pre-registered lab run of beta, volatility and residual momentum (TASK-200): overlap check, 6-test primary family (Holm), post-2009 and long-only readings, verdict per signal for M13 | `evaluation/signals.py`, `kernels/risk.py`, `kernels/returns.py`, design/finance/evaluation.md (Signal lab); `runs/lab_lowrisk.yaml` | 2026-12-13 | `resid_mom_12_1` enter (Holm passes in GB and DE, IC below raw momentum, rank corr 0.74 with it); `beta_252` and `vol_252` lab-only (no finding; sign flips with period and market) |
| [value-signals.md](value-signals.md) | Value signals for a long-only monthly Europe + US book (TASK-272): evidence on value premia since 2007, measures of cheapness, interaction with quality and momentum, combining several value measures (composites, disagreement), horizon and costs, free-data measurability, AI valuation judgement | `earnings_yield`, `pe`, `owner_earnings_yield`, `price_to_value`; all four glossary entries left draft (our definition differs from the standard `Ep`); Hou et al., Asness et al., Jacobs-Mueller, Novy-Marx and Velikov, Loughran-Wellman, Arnott et al., Novy-Marx 2013, QMJ, Fama-French international (all full text), Ken French, AQR GBR and Northumbria checks | 2026-12-19 | Value real long run and international but statistically zero since 2007 in all free series (Europe HML 1.1 %/yr t 0.45, US -0.9 %; UK AQR +4.6 % t 1.74, Northumbria -2.1 %); `earnings_yield` is a usable tilt at best, `owner_earnings_yield` and `price_to_value` untested/not tradable; enterprise multiple is on par with book-to-market, not better; book-to-price fell most after 2007 and E/P less; value conditioned on profitability is the best-evidenced addition and survives US costs (net 0.77 against 0.42 %/month); a composite of independent measures is the robust way to measure value but adds no return (US spreads all negative after 2007), and our four fields are only two measures; the `earnings_yield` prior IC (copied from ROIC) is unsupported; 11 proposed M18 tasks |
| [sector-relative-quality.md](sector-relative-quality.md) | quality_value fields read absolute vs as sector peer ranks; peer set, minimum, fiscal alignment, financials; the lens's flag cut values | `profitability`, `capital_returns`, `balance_sheet`, `cash_generation`, `fundamental_trend`, `valuation` as `quality_value` reads them; no glossary entry upgraded | 2026-12-10 | Levels lack a peer reference: rank margins, ROIC/ROE level, capex intensity, FCF conversion, 3y growth, valuation yields and D/E by sector within region (min 30, then whole screen); keep loss years, dilution, interest cover and stability absolute; only interest cover < 3 has an external anchor |
| [fundamental-peer-ranks-m7.md](fundamental-peer-ranks-m7.md) | M15 demo gate (TASK-185): fundamentals for the whole M7 screen, sector peer counts, exclusions, no-rank shares, period age, live `quality_value` rank claims | `fundamental_peer_distribution`, `<field>_rank` nodes, `quality_value`, measured | 2026-12-11 | 552 kept, 56 excluded; fetch 331 s; 4 of 10 fields blind because yfinance gives no `Total Revenue` for most European names; FRES.L cites a Q4 ROIC rank among 48 peers; Utilities and Energy under 30 peers |
| [quality-value-claims-audit.md](quality-value-claims-audit.md) | Do `quality_value` claims reason across statements, and how close is its gate to a deterministic rule? Claim cite structure, `accounting_concern` flags, financial-sector leak, rule vs gate agreement on the 12-14 and 12-15 live runs | `quality_value`, `lens_gate`, measured from stored verdicts | 2026-12-16 | Checklist-style claims; cross-statement findings only in `accounting_concern`, mostly filled by data defects (negative revenue, per-row scales); veto + `roic_pretax_min` >= 15 % + `roe_min` >= 12 % matches the gate at kappa 0.70 against the model's own 0.91 run-to-run; TASK-268 to 271 |
| [live-run-pilots.md](live-run-pilots.md) | Live pilots of `runs/live_full.yaml`: pilot 1 reviewer findings, the TASK-193 live check of the redesigned reviewer on five accepted names, pilots 2 to 6 | `finance_reviewer`, `runs/debug_review.yaml`, measured | 2026-12-11 | Reviewer cites 60 lens ids and no raw evidence; `lens_disagreement` on 4 of 5, `evidence_gap` (dilution) on all 5, no `brief_conflict`; summaries compare the lenses; cost $0.0049 for 5 reviews |
| [ig-dealing-costs.md](ig-dealing-costs.md) | TASK-205: IG UK share-dealing costs (commission, FX fee, stamp duty, spreads) for GB, DE, NL, AT, US and the `portfolio.cost` `CostModel` | commissions, FX, taxes | 2026-12-12 | GBP 0 commission, 0.7 % FX, 50 bps UK stamp duty; spreads assumed (none published) |
| [2026-12-14-panel-load-postgres.md](2026-12-14-panel-load-postgres.md) | Signal-lab panel loads, Postgres against DuckDB (TASK-245): `load_panel` cold and warm on four universes, where the time goes, a batched-read prototype | `load_panel`, `PostgresSourceStore.query`, `DuckDBSourceStore` | 2026-12-14 | Keep per-symbol reads; no `query_many`, no DuckDB engine (1.4-1.8x slower, seconds per lab run) |
| [blend-gate-diagnostics.md](blend-gate-diagnostics.md) | Does the `quality_value` gate or the `evidence_floor` undo the value-momentum blend (TASK-287): gate pass rate by momentum and earnings-yield rank quintile, floor rejections by lens stance sign pattern, per-market Spearman of the live signal ranks, top-20 overlap of the blend with each signal | `lens_gate`, `evidence_floor`, `signal_scores`, `blend_coefficients`, `ridge_coefficients`, measured on `campaign-63cadca9b6cd` and `campaign-9b692f76a07c` | 2026-12-20 | No: expensive momentum is not rejected more (9 of 59 pass against 56 of 381, p 0.85); the gate follows the ROIC rank (0 % to 39 % by quintile) and adds a hard profitability cut (passers' ROIC rank 0.84 against 0.57); the floor rejects 1 of 68 gate passers and only bites where the gate already has; rank correlations are -0.28 to +0.38, ridge changes at most 3 of the top 20; 4 follow-ups proposed, nothing changed |
| [value-lab-preregistration.md](value-lab-preregistration.md) | Pre-registration of the value lab run (TASK-286), committed before it: six value signals, US_broad on EDGAR point-in-time, GB and DE as an exploratory appendix, `formation_start` from coverage, Holm over 4, expected ranges, power, verdict rule, UK comparison plan | `runs/lab_value.yaml`, `evaluation/signals.py` (fundamental signals), design/finance/evaluation.md (Signal lab) | 2026-12-22 | Registered: a null on the confirmatory family (post-2007 value is about zero in every free series); minimum detectable IC about 0.03 at h = 1 and 0.07 to 0.10 at h = 12 |
| [value-lab-run.md](value-lab-run.md) | Results of the value lab run (TASK-286): rank IC of `earnings_yield`, `owner_earnings_yield` and four candidates in US_broad (791 EDGAR names, 2010-02 to 2026), GB and DE exploratory, UK series comparison, TASK-287 ridge rerun | `runs/lab_value.yaml`, `evaluation/` | 2026-12-22 | No: none of the four confirmatory cells passes Holm (IC 0.007 to 0.017, adjusted p 1.0); all US ICs positive but small; no signal enters `mu`, the `earnings_yield` evidence row stays unmeasured; `ebit_ev_yield`, `book_to_market`, `cf_yield`, `earnings_yield_5y` lab-only |
| [value-quality-preregistration.md](value-quality-preregistration.md) | Pre-registration of the value-within-quality lab run (TASK-289), committed before it: `restricted`, `conditional` and `rank_sum` arms of three value signals x gross profitability and `roic_pretax_mean`, `formation_start` 2012-02 from coverage, Holm over 4 IC differences, the Novy-Marx and Novy-Marx-Velikov figures checked against the papers, power, verdict rule, caveats | `runs/lab_value_quality.yaml`, `evaluation/` (arms, differences), design/finance/evaluation.md (Signal lab) | 2026-12-23 | Registered: a null on the confirmatory family; minimum detectable IC difference about 0.026 to 0.037 at h = 1 and 0.086 to 0.112 at h = 12 |
| [value-quality-run.md](value-quality-run.md) | Results of the value-within-quality run (TASK-289): 18 arms against each value and profitability signal alone, gross and net, 18 paired differences, ROIC arms, GB and DE exploratory, loss-maker pointer for TASK-293 | `runs/lab_value_quality.yaml`, `evaluation/` | 2026-12-23 | Conditioning improves value: not shown at this power (all four confirmatory differences positive, +0.004 to +0.010, adjusted p 0.93 to 1.0; minimum detectable 0.02 at h = 1, 0.04 to 0.07 at h = 12); exploratory: `conditional` beats `restricted` in 12 of 12 US sector IC cells, strongest with `roic_pretax_mean` |
