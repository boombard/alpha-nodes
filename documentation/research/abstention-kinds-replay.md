# Abstention kinds: what the 2026-12-22 rulings change in the live book (TASK-294)

**Date:** 2026-12-22. **Question:** TASK-291 makes a `not_applicable` abstention leave the aggregator's `W_max` and pass `lens_gate`; a `missing_data` one still counts and rejects. Re-applied to the stored stage-2 dossiers of the last live campaign, which names newly pass the `quality_value` gate and the evidence floor? **Scope:** measurement only, offline: no LLM call, no network beyond the local Postgres run index; no config or floor change. Design: design/finance/universe.md (gate rule in force), design/finance/lenses.md (abstention kinds), design/core/verdicts.md (Aggregation). Method of reading stored dossiers: research/blend-gate-diagnostics.md, section 8.

## 1. Verdict

1. **Excluded industries are the whole effect.** In `campaign-63cadca9b6cd` (532 candidates through stage 2) the gate passed 68 names before and passes 129 after: all 61 `quality_value` not-applicable names (banks 37, insurers 24) now pass it. The floor accepts 49 of them, so accepted names go from 67 to 116 (+49, +73 %). The repeat `campaign-9b692f76a07c` agrees: gate 65 to 119 (+54), accepted 65 to 113 (+48).
2. **Every newly accepted name rests on `momentum_context` alone.** The live panel is two lenses, so with `quality_value` out of `W_max` the dossier is that one lens's verdict: 49 of 49 (48 of 48 in the repeat). Their evidence share is 0.50 or 0.75 (the lens's conviction, low or medium) and their stance is +1 (one +2 in the repeat). The floor (`min_direction` 0.3) therefore reduces to "the momentum stance is positive"; the 12 not-applicable names it rejects have momentum stance 0 or -1 (listed in section 3). The share floor 0.45 never binds for them (lowest share 0.50) and is not retuned (user ruling, 2026-12-22).
3. **Missing data still rejects, as intended.** The 3 `quality_value` missing-data abstentions (no fundamentals) stay rejected at the gate. `momentum_context`'s missing 12-1 rank is now `missing_data`, so those 5 names keep their old evidence share: `AMC.L` passes the gate (`quality_value` +2) and is still rejected by the floor at share 0.344, as in the live run. Had the rank stayed `not_applicable`, `AMC.L`'s share would have roughly doubled to about 0.69 (`momentum_context` leaving `W_max`, so the same weight is over half the denominator) and it would have been accepted on `quality_value` alone, with no price evidence.
4. **What it means for the book.** A bank or insurer is accepted when the momentum lens reads its 12-1 rank as above the middle and nothing else; no lens sees its fundamentals. Whether to keep that, retune the floor or require a second lens for not-applicable names is a later ruling; this count is its evidence.

## 2. Gate and floor by abstention kind

Stage-2 `quality_value` verdicts, `campaign-63cadca9b6cd`. "Before" reads every abstention as `missing_data` (the live run as made); "after" uses the inferred kinds with the TASK-291 aggregator and gate. The gate is the live `lens_gate` (`reject_at_or_below: 1`, `reject_abstained: true`), the floor the live `evidence_floor` (0.3, 0.45).

| `quality_value` verdict | n | gate pass before | gate pass after | accepted before | accepted after |
|---|---|---|---|---|---|
| ok | 468 | 68 | 68 | 67 | 67 |
| abstained, not applicable (excluded industry) | 61 | 0 | 61 | 0 | 49 |
| abstained, missing data (no fundamentals) | 3 | 0 | 0 | 0 | 0 |

Repeat `campaign-9b692f76a07c` (501), same columns: ok 443 (65, 65, 65, 65); not applicable 54 (0, 54, 0, 48); missing data 4 (0, 0, 0, 0).

`momentum_context` abstentions (all missing data, 5 names; repeat 4): none is newly accepted; `AMC.L` is the one that passes the gate and fails the floor.

## 3. Newly accepted names (campaign-63cadca9b6cd, 49)

Momentum stance is the `momentum_context` stance. Evidence share "before" has `quality_value` counted in `W_max` (the live run); "after" has it left out.

| name | industry | momentum stance | evidence share before | after |
|---|---|---|---|---|
| TRV | Insurance | +1 | 0.375 | 0.75 |
| BAP | Banks | +1 | 0.250 | 0.50 |
| MFG | Banks | +1 | 0.250 | 0.50 |
| TD | Banks | +1 | 0.250 | 0.50 |
| MTRO.L | Banks | +1 | 0.375 | 0.75 |
| MUFG | Banks | +1 | 0.250 | 0.50 |
| BMO | Banks | +1 | 0.250 | 0.50 |
| STB.L | Banks | +1 | 0.250 | 0.50 |
| KB | Banks | +1 | 0.250 | 0.50 |
| MET | Insurance | +1 | 0.250 | 0.50 |
| BNS | Banks | +1 | 0.250 | 0.50 |
| RBI.VI | Banks | +1 | 0.250 | 0.50 |
| ALL | Insurance | +1 | 0.250 | 0.50 |
| BGEO.L | Banks | +1 | 0.375 | 0.75 |
| BG.VI | Banks | +1 | 0.250 | 0.50 |
| ABN.AS | Banks | +1 | 0.250 | 0.50 |
| SMFG | Banks | +1 | 0.250 | 0.50 |
| CM | Banks | +1 | 0.250 | 0.50 |
| BNY | Banks | +1 | 0.250 | 0.50 |
| MFC | Insurance | +1 | 0.250 | 0.50 |
| HSX.L | Insurance | +1 | 0.250 | 0.50 |
| VIG.VI | Insurance | +1 | 0.250 | 0.50 |
| TBCG.L | Banks | +1 | 0.250 | 0.50 |
| ASRNL.AS | Insurance | +1 | 0.375 | 0.75 |
| RY | Banks | +1 | 0.250 | 0.50 |
| BVA.L | Banks | +1 | 0.375 | 0.75 |
| ALV.DE | Insurance | +1 | 0.375 | 0.75 |
| CB | Insurance | +1 | 0.375 | 0.75 |
| SDLF.L | Insurance | +1 | 0.375 | 0.75 |
| TLX.DE | Insurance | +1 | 0.250 | 0.50 |
| UQA.VI | Insurance | +1 | 0.250 | 0.50 |
| CSN.L | Insurance | +1 | 0.375 | 0.75 |
| UBS | Banks | +1 | 0.250 | 0.50 |
| STAN.L | Banks | +1 | 0.250 | 0.50 |
| AIBG.L | Banks | +1 | 0.250 | 0.50 |
| AXA.DE | Insurance | +1 | 0.375 | 0.75 |
| VLK.AS | Banks | +1 | 0.250 | 0.50 |
| HNR1.DE | Insurance | +1 | 0.375 | 0.75 |
| CBK.DE | Banks | +1 | 0.250 | 0.50 |
| BRK-B | Insurance | +1 | 0.250 | 0.50 |
| AFL | Insurance | +1 | 0.250 | 0.50 |
| NN.AS | Insurance | +1 | 0.250 | 0.50 |
| INGA.AS | Banks | +1 | 0.250 | 0.50 |
| MUV2.DE | Insurance | +1 | 0.250 | 0.50 |
| AGN.AS | Insurance | +1 | 0.250 | 0.50 |
| CINF | Insurance | +1 | 0.250 | 0.50 |
| DBK.DE | Banks | +1 | 0.250 | 0.50 |
| ACGL | Insurance | +1 | 0.250 | 0.50 |
| WRB | Insurance | +1 | 0.250 | 0.50 |

Newly passing the gate but rejected by the floor (12; momentum stance in brackets): SLF (0), HSBA.L (0), SHG (-1), LLOY.L (-1), EBS.VI (0), USB (0), FITB (0), PNC (-1), IBN (0), C (-1), SAN (-1), CFG (0).

Industry split of the 61 gate passers: Banks 37 (26 accepted), Insurance 24 (23 accepted). Accepted on `momentum_context` alone: **49 of 49**.

## 4. Limits

- The kinds are inferred from the reason text ("not applicable to industry" is not applicable, everything else is missing data), because the stored dossiers predate `abstain_kind`. All 61 not-applicable abstentions carry that text.
- The momentum stances are those of the live run; a re-run could differ. The stage-2 sample is a quota draw, not the screen, so the 61 are not the share of financials in the universe.
- The replay assumes the default `ShrunkMeanAggregator` (the live configs name no aggregator params).

## 5. Script

Run from the repo root: `LENSGRAPH_INDEX_DSN=postgresql://USER:PASS@HOST:5432/lensgraph_index BLOB_ROOT=<store>/blobs uv run python replay.py campaign-63cadca9b6cd campaign-9b692f76a07c`. It lives outside the repo.

```python
"""TASK-294 replay: re-apply the abstention-kind rules to stored stage-2 dossiers (read-only, no LLM, no network).

Usage: LENSGRAPH_INDEX_DSN=postgresql://USER:PASS@HOST:PORT/lensgraph_index BLOB_ROOT=<store>/blobs
       uv run python replay.py CAMPAIGN_ID [CAMPAIGN_ID ...]
"""
import os
import sys
from pathlib import Path

import pandas as pd
import psycopg

from lensgraph.aggregate import ShrunkMeanAggregator
from lensgraph.campaign.policies import EvidenceFloor, LensGate
from lensgraph.store.files import FileBlobStore

bs = FileBlobStore(Path(os.environ["BLOB_ROOT"]))
conn = psycopg.connect(os.environ["LENSGRAPH_INDEX_DSN"])
AGG = ShrunkMeanAggregator()
GATE = LensGate(lens="quality_value", reject_at_or_below=1, reject_abstained=True)  # runs/mvp_live.yaml
FLOOR = EvidenceFloor(min_direction=0.3, min_evidence_share=0.45)


def kind_of(v) -> str | None:
    """Infer the abstention kind from the reason text (stored dossiers predate the field)."""
    if v.status != "abstained":
        return None
    return "not_applicable" if "not applicable to industry" in (v.error or "") else "missing_data"


def with_kind(v):
    return v.model_copy(update={"abstain_kind": kind_of(v)}) if v.status == "abstained" else v


def load(cid):
    rows = conn.execute(
        "select n.candidate, n.output_hash from campaign_runs r join node_results n using(run_id)"
        " where r.campaign_id=%s and r.stage='stage[1]' and n.node='dossier' and n.status='ok'", (cid,)).fetchall()
    return {c: bs.get(h) for c, h in rows}


def outcome(dossier):
    g = GATE.decide(dossier)
    f = FLOOR.decide(dossier) if g.outcome == "pass" else None
    return g.outcome, (f.outcome if f else "-"), g.reason, (f.reason if f else "")


def run(cid):
    out = []
    for sym, old in load(cid).items():
        # "before": every abstention read as missing data (the pre-TASK-291 aggregator and gate)
        before_v = [v.model_copy(update={"abstain_kind": "missing_data"}) if v.status == "abstained" else v for v in old.verdicts]
        after_v = [with_kind(v) for v in old.verdicts]
        b = AGG.combine(old.candidate, before_v)
        a = AGG.combine(old.candidate, after_v)
        v = {x.lens: x for x in after_v}
        q, m = v["quality_value"], v["momentum_context"]
        bo, ao = outcome(b), outcome(a)
        out.append(dict(
            symbol=sym, q_status=q.status, q_kind=kind_of(q), m_status=m.status, m_kind=kind_of(m),
            m_stance=m.stance, q_stance=q.stance, industry=(q.error or "").split("'")[1] if kind_of(q) == "not_applicable" else None,
            share_before=b.evidence_share, share_after=a.evidence_share, dir_after=a.direction,
            gate_before=bo[0], floor_before=bo[1], gate_after=ao[0], floor_after=ao[1], floor_reason=ao[3],
            accepted_before=(bo[0], bo[1]) == ("pass", "pass"), accepted_after=(ao[0], ao[1]) == ("pass", "pass")))
    return pd.DataFrame(out)


if __name__ == "__main__":
    pd.set_option("display.width", 220, "display.max_columns", 30, "display.max_rows", 200)
    for cid in sys.argv[1:]:
        df = run(cid)
        print(f"\n=== {cid}: {len(df)} stage-2 candidates")
        print(df.groupby(["q_status", "q_kind"], dropna=False).agg(
            n=("symbol", "size"), gate_pass_before=("gate_before", lambda s: (s == "pass").sum()),
            gate_pass_after=("gate_after", lambda s: (s == "pass").sum()),
            accepted_before=("accepted_before", "sum"), accepted_after=("accepted_after", "sum")))
        print("momentum abstentions:", df[df.m_status == "abstained"].groupby("m_kind").size().to_dict())
        print("gate before/after:", df.gate_before.value_counts().to_dict(), df.gate_after.value_counts().to_dict())
        print("accepted before/after:", int(df.accepted_before.sum()), int(df.accepted_after.sum()))
        new = df[df.accepted_after & ~df.accepted_before]
        newg = df[(df.gate_after == "pass") & (df.gate_before == "reject")]
        print("newly passing gate:", len(newg), " newly accepted:", len(new))
        cols = ["symbol", "industry", "m_stance", "share_before", "share_after", "dir_after", "floor_after"]
        print(newg[cols].to_string(index=False))
        print("by industry x floor:", newg.groupby(["industry", "floor_after"]).size().to_dict())
        print("m_stance of newly accepted:", new.m_stance.value_counts().sort_index().to_dict())
        print("gate-newly-pass but floor rejects:", newg[newg.floor_after == "reject"].floor_reason.tolist())
        print("momentum_context alone (qv abstained n/a, mc ok) among newly accepted:", int(((new.q_kind == "not_applicable") & (new.m_status == "ok")).sum()))
        mm = df[df.m_status == "abstained"]
        print("momentum abstained:", mm[["symbol", "q_status", "q_kind", "share_before", "share_after", "gate_after", "floor_after"]].to_string(index=False))
```
