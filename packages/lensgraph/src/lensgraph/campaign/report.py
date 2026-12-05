"""The campaign text report: per-batch progress lines, the stratum table, shortfall and stop reason.

See documentation/design/core.md, Campaigns (output and CLI) and Reporting. Pure functions over
`BatchProgress` and `CampaignResult`; the CLI prints them and `lensgraph campaign-report`
re-renders a stored result with the same code. Each batch's run-view reports are separate.
"""

import re
from pathlib import Path

from .loop import BatchProgress
from .models import CampaignResult, StratumStats

CAMPAIGN_JSON = "campaign.json"
_STAGE_LABEL = re.compile(r"stage\[(\d+)\]")


def progress_line(p: BatchProgress) -> str:
    """One line per batch (shown one-based; `p.batch` is zero-based): draws per stratum, accepted vs quota, evaluated vs budget, cost vs cap."""
    drawn = ", ".join(f"{name} {n}" for name, n in sorted(p.drawn.items()))
    cost = f"${p.llm_cost_usd:.2f}" + (f"/${p.max_llm_cost_usd:.2f}" if p.max_llm_cost_usd is not None else "")
    return (
        f"batch {p.batch + 1}: drew {sum(p.drawn.values())} ({drawn}) | accepted {p.accepted_total}/{p.total_min}"
        f" | evaluated {p.evaluated}/{p.max_evaluated} | cost {cost}"
    )


def render_campaign_text(result: CampaignResult) -> str:
    """The end-of-campaign report: header, per-stratum table, shortfall (or "Quotas met"), review rejections."""
    lines = [
        f"campaign: {result.campaign_id}",
        f"snapshot: {result.snapshot_hash}",
        f"stop reason: {result.stop_reason}",
        f"evaluated: {result.evaluated}",
        f"accepted: {len(result.accepted)}",
        f"cost: ${result.llm_cost_usd:.2f}",
        "",
        *_stratum_table(result.strata),
        "",
    ]
    if result.shortfall:
        lines.append("Shortfall")
        lines += [f"  {s.stratum}: accepted {s.accepted}/{s.target} ({s.reason})" for s in result.shortfall]
    else:
        lines.append("Quotas met")
    rejected = [d for d in result.decisions if d.stage == "review" and d.outcome == "reject"]
    if rejected:
        lines += ["", "Review rejections"]
        lines += [f"  {d.candidate} ({d.stratum}): {d.reason}" for d in rejected]
    return "\n".join(lines)


def write_campaign_json(result: CampaignResult, out_dir: Path) -> Path:
    """Write `<out_dir>/campaign.json` (the whole `CampaignResult`); returns its path."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / CAMPAIGN_JSON
    path.write_text(result.model_dump_json(indent=2))
    return path


def _stage_order(label: str) -> tuple[int, int]:
    """Sort key for rejection columns: gate stages by number, then acceptance, then review."""
    match = _STAGE_LABEL.fullmatch(label)
    if match:
        return 0, int(match.group(1))
    return {"acceptance": 1, "review": 2}.get(label, 3), 0


def _stratum_table(strata: list[StratumStats]) -> list[str]:
    """Fixed-width table: one column per rejection stage seen (rejected there), then accepted and pass rate."""
    stages = sorted({label for s in strata for label in s.rejected_at}, key=_stage_order)
    header = ["stratum", "target", "available", "drawn", *stages, "accepted", "pass rate"]
    rows = [
        [s.stratum, s.target, s.available, s.drawn, *(s.rejected_at.get(label, 0) for label in stages),
         s.accepted, f"{s.pass_rate:.2f}"]
        for s in strata
    ]
    cells = [[str(c) for c in row] for row in [header, *rows]]
    widths = [max(len(row[i]) for row in cells) for i in range(len(header))]
    return [
        "  ".join(c.ljust(w) if i == 0 else c.rjust(w) for i, (c, w) in enumerate(zip(row, widths, strict=True))).rstrip()
        for row in cells
    ]
