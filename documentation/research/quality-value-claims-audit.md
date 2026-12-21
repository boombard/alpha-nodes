# quality_value claims audit and gate distillation (2026-12-16)

Question: does the `quality_value` lens use the model's ability to reason across statements (for example
earnings against cash, or debt against interest), or does it mostly restate single fields? And how close
is its gate decision to a deterministic rule? Measured offline from stored verdicts: no LLM calls, no
fetches. Follow-ups: TASK-268 to TASK-271.

## Data

- Primary: `campaign-63cadca9b6cd` (2026-12-15, `runs/mvp_live.yaml` shape: gate rejects stance <= +1).
  532 `quality_value` verdicts: 468 ok, 64 abstained (Banks 37, Insurance 24, no fundamentals 3).
  All ok verdicts are variant `default`, `anthropic:claude-haiku-5-5` (`dev`), one prompt hash.
- Repeat: `campaign-9b692f76a07c` (2026-12-14, same config shape). 420 symbols are in both runs with
  identical inputs.
- 27 stored campaigns ran the lens (1994 ok verdicts pooled); pooled numbers mix prompt versions and
  are not used below.
- Extraction: verdicts, their claims and cites, and the stored lens inputs read from the blobs named in
  each verdict's `provenance.input_hashes` (nothing recomputed). Scripts were throwaway, outside the repo.

## Claim structure (primary run)

2268 claims over 468 verdicts. Statement groups per cite: income (income-statement fields,
`profitability`, earnings yield and P/E), cash (operating cash flow, capex, `cash_generation`),
balance (balance-sheet fields, `balance_sheet`), plus `capital_returns`, ranks, valuation and profile.

| per claim | 1 | 2 | 3 | 4+ |
|---|---|---|---|---|
| cites | 2.6 % | 15.8 % | 41.0 % | 40.5 % |
| distinct inputs | 17.1 % | 51.8 % | 23.9 % | 7.2 % |
| groups | 25.7 % | 47.0 % | 26.5 % | 0.8 % |

25.1 % of claims cite the raw `annual_fundamentals` frame. 64 % of verdicts have a claim that touches two
or more of income, cash and balance.

Reading a random sample of 30 claims and all disagreement cases: nearly every claim is a per-principle
summary ("Returns are high and steady: ROIC mean X, minimum Y, top quartile"). Multi-group claims are
mostly ratio pairs inside one principle (ROIC with ROE), not inferences across statements. Real
cross-statement reasoning appears in a few claims (FTS: negative FCF explained by capex at 2.6x D&A)
and in `accounting_concern`.

## accounting_concern (21 flags)

The flag is where the model does combine statements, and those findings are the useful kind:
positive net income with negative operating cash flow in every year (CORD.L, MNTN.L), net income far
above operating income (SMIN.L, CGEO.L), FCF above operating cash flow with no capex (PAH3.DE),
common equity zero beside a large total equity (BIP).

Most of the 21 are data defects, not company findings:
- **Negative revenue** in some years (LGEN.L, STJ.L, QLT.L, MNG.L, TRIG.L, IPO.L, SUPR.L, YCA.L,
  EXO.AS): yfinance books investment losses as revenue for trusts, insurers and holding companies.
  These verdicts get stances of -2 to 0 on bad inputs. TASK-269.
- **"Units differ between rows"** (MNTN.L, FEML.L, PHP.L, SUPR.L, IPO.L, LGEN.L, STJ.L): each row of
  the metric-major table hoists its own scale (`m`, `bn`) into its `unit` cell
  (`lensgraph/context.py`, `_hoist_suffix`), and the model reads different scales on different rows as
  figures that do not reconcile. Some of these may also be real data faults (interest expense against
  near-zero debt). TASK-268.

## Financial-sector leak

The lens abstains on the canonical industries Banks, Insurance and Investment Funds. In the primary
run 59 ok verdicts are sector Financials with other industries: Asset Management 34 (including UK
investment trusts and LGEN.L, an insurer), Capital Markets 10, Credit Services 6, Financial Data &
Stock Exchanges 4, Insurance Brokers 3, Financial Conglomerates 2. Several pass the gate (CME, PYPL,
PLUS.L). Not changed by any task yet: whether to abstain on Asset Management (which would also drop
genuine asset managers) or to fix the yfinance industry mapping for trusts is a user decision.

## Gate distillation

Stance by a deterministic veto that mirrors the flag triggers (interest cover < 3, any loss year,
FCF conversion < 0.5 with no loss year, share count CAGR > 3 %/yr):

| | -2 | -1 | 0 | +1 | +2 |
|---|---|---|---|---|---|
| veto | 44 | 117 | 53 | 33 | 1 |
| no veto | 0 | 9 | 30 | 114 | 67 |

Gate = stance +2 (68 of 468). Rules on the non-vetoed names, scored by Cohen's kappa against the gate:

| rule (after the veto) | predicted | true pos | kappa 12-15 | kappa 12-14 |
|---|---|---|---|---|
| mean sector percentile of 5 ranks >= 0.65 | 98 | 51 | 0.54 | |
| `roic_pretax_min` >= 15 % | 103 | 58 | 0.61 | 0.59 |
| `roic_pretax_min` >= 15 % and `roe_min` >= 12 % | 79 | 55 | 0.70 | 0.66 |
| `roic_pretax_min` >= 15 % and `interest_cover` >= 8 | 78 | 53 | 0.68 | 0.62 |

Thresholds were picked by eye on the 12-15 run; the 12-14 run shares 420 names, so it is a repeat,
not an out-of-sample test. Spearman between a continuous version (rank composite minus 0.5 under a
veto) and the stance: 0.81.

**Ceiling.** The model agrees with itself between the two runs at kappa 0.91 on pass/fail (93 % exact
stance agreement) on identical inputs. So the gap between 0.70 and 0.91 is consistent judgement, not
sampling noise.

What that judgement is, from the 35 disagreements with the best rule:
- marks down a falling recent trend despite good minimums (EQNR, BESI.AS, CCC.L);
- marks down high but serviceable leverage (LNG, CPAY, MICC.AS, MAR);
- marks down thin margins or heavy reinvestment (TEP.L, GRG.L);
- forgives a lower ROIC or ROE minimum when margins are very high and stable (CME, G24.DE, CMCSA,
  MPE.L, GMAB);
- about ten +1 against +2 calls with no visible reason (WST, EOG, BOSS.DE, MOH.DE, ULTA).

No disagreement turned on the business description or a moat argument.

**Reproduced by script (2026-12-21).** `packages/alpha_nodes/scripts/compare_quality_screen.py` (TASK-271) reproduces this on the main store. `campaign-63cadca9b6cd`: 468 screened, 0 skipped, kappa 0.70; screen pass/gate pass 55, screen pass/gate fail 24, screen fail/gate pass 13, screen fail/gate fail 376. `campaign-9b692f76a07c`: 443 screened, 0 skipped, kappa 0.66; confusion 48 / 22 / 17 / 356. Mean stance with a veto is -0.69 and -0.67, without a veto 1.09 in both.

## Conclusions

1. The lens reads like a checklist. The prompt sets one up, the stance rewards quality only, and
   `accounting_concern` is the one outlet for cross-statement findings, and data defects fill it.
   The cross-statement findings it does make are good; nothing asks it to look for the subtler ones.
   TASK-270 tests a prompt variant built around consistency across statements.
2. The gate is mostly a rule: the veto explains the rejections, and two minimums reach kappa 0.70.
   The rest is consistent weighing of trend and leverage. TASK-271 builds the rule as a
   deterministic screen to report beside the gate (and, later, a backtest arm once TASK-180 gives US
   point-in-time fundamentals; the M13 backtest is price-only).
3. Two input defects distort stances today: negative revenue (TASK-269) and per-row scales
   (TASK-268).
