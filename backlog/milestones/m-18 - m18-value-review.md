---
id: m-18
title: "M18 Value review"
---

## Description

Planned 2026-12-16 (user). Reviews how the method judges quality and value, after the `quality_value` claims audit
(documentation/research/quality-value-claims-audit.md):

- **Input defects that distort stances today:** per-row scales in metric-major tables (TASK-268) and negative yfinance
  revenue (TASK-269).
- **Does the AI lens add anything a rule cannot?** A `cross_statement` prompt variant compared with the default on 20 audit
  names (TASK-270; live LLM spend, run by the user/coordinator), and a deterministic quality screen that replicates the gate
  and reports agreement on any stored campaign (TASK-271).
- **Value signals have no evidence review yet** (TASK-272). `earnings_yield` already feeds `mu` on a prior IC, and the lens
  reads yields and a no-growth value band as context only.

Open user decision (not a task yet): whether `quality_value` should abstain on Financials industries outside the canonical
three (Asset Management covers UK investment trusts and LGEN.L; see the audit note, Financial-sector leak).

Out of scope: backtesting the gate or a value signal over history. The M13 backtest is price-only; fundamentals need
TASK-180's US point-in-time data.
