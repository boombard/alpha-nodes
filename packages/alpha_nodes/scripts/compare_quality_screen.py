"""Compare the deterministic quality screen with a campaign's `quality_value` gate.

Offline: reads the run index and the blob store only (design/finance/lenses.md, Deterministic quality screen). Usage:
    uv run python packages/alpha_nodes/scripts/compare_quality_screen.py CAMPAIGN_ID [--lens quality_value]
        [--pass-stance 2] [--store PATH]

For every `ok` verdict of the lens in the campaign's runs, loads the four metric inputs named in the verdict's
`provenance.input_hashes`, applies `quality_screen`, and prints the counts, the confusion matrix against
"stance >= gate threshold" (the campaign's `lens_gate` `reject_at_or_below` + 1, else `--pass-stance`),
Cohen's kappa, mean stance with and without a veto, and the disagreeing symbols.
"""

from pathlib import Path

import click
from alpha_nodes.metrics import (
    BalanceSheetResult,
    CapitalReturnsResult,
    CashGenerationResult,
    ProfitabilityResult,
)
from alpha_nodes.quality_screen import (
    QualityScreenResult,
    agreement,
    gate_threshold,
    quality_screen,
)
from lensgraph.config import Settings
from lensgraph.store.files import FileBlobStore
from lensgraph.store.location import StoreLocation
from lensgraph.store.pg_index import PostgresRunIndex
from lensgraph.verdict import Dossier, LensVerdict
from pydantic import BaseModel, ConfigDict

INPUTS = ("profitability", "balance_sheet", "cash_generation", "capital_returns")


class ScreenedCandidate(BaseModel):
    """One candidate's gate stance and screen result."""

    model_config = ConfigDict(extra="forbid")

    candidate: str
    stance: int
    screen: QualityScreenResult


def _verdicts(index: PostgresRunIndex, blobs: FileBlobStore, campaign: str, lens: str) -> dict[str, LensVerdict]:
    """The first `ok` verdict of `lens` per candidate across the campaign's runs."""
    out: dict[str, LensVerdict] = {}
    for link in index.campaign_runs(campaign):
        aggregator = (index.run_config(link.run_id).get("panel") or {}).get("aggregator", "dossier")
        for result in index.node_results(link.run_id):
            if result.key.name != aggregator or result.key.candidate is None or result.output_hash is None:
                continue
            dossier = blobs.get(result.output_hash)
            if not isinstance(dossier, Dossier):
                continue
            verdict = next((v for v in dossier.verdicts if v.lens == lens and v.status == "ok"), None)
            if verdict is not None and verdict.stance is not None:
                out.setdefault(result.key.candidate, verdict)
    return out


def screen_campaign(
    store: StoreLocation, campaign: str, lens: str, pass_stance: int
) -> tuple[int, list[ScreenedCandidate], int]:
    """Screen every ok verdict of `lens`; returns (gate threshold, screened candidates, skipped without inputs)."""
    index = PostgresRunIndex.open(store.index_dsn)
    try:
        blobs = FileBlobStore(store.blobs_dir)
        threshold = gate_threshold(index.campaign_record(campaign).config, lens, default=pass_stance)
        screened, skipped = [], 0
        for candidate, verdict in sorted(_verdicts(index, blobs, campaign, lens).items()):
            hashes = verdict.provenance.input_hashes
            prof, bal, cash, cap = (blobs.get(hashes[n]) if n in hashes else None for n in INPUTS)
            if not (
                isinstance(prof, ProfitabilityResult)
                and isinstance(bal, BalanceSheetResult)
                and isinstance(cash, CashGenerationResult)
                and isinstance(cap, CapitalReturnsResult)
            ):
                skipped += 1
                continue
            assert verdict.stance is not None
            screened.append(
                ScreenedCandidate(candidate=candidate, stance=verdict.stance, screen=quality_screen(prof, bal, cash, cap))
            )
    finally:
        index.close()
    return threshold, screened, skipped


def render(threshold: int, screened: list[ScreenedCandidate], skipped: int) -> str:
    """The plain-text report: counts, confusion matrix, kappa, stance by veto and the disagreements."""
    gate = [c.stance >= threshold for c in screened]
    a = agreement([c.screen.passed for c in screened], gate)
    lines = [
        f"candidates screened: {len(screened)} (skipped, inputs missing: {skipped})",
        f"gate passes (stance >= {threshold}): {sum(gate)}; screen passes: {a.both + a.screen_only}",
        "confusion (rows screen, columns gate):",
        f"            gate pass  gate fail\n  screen pass {a.both:>8} {a.screen_only:>10}\n  screen fail {a.gate_only:>8} {a.neither:>10}",
        f"Cohen's kappa: {'n/a' if a.kappa is None else f'{a.kappa:.2f}'}",
    ]
    for label, group in (
        ("with a veto", [c for c in screened if c.screen.vetoes]),
        ("no veto", [c for c in screened if not c.screen.vetoes]),
    ):
        mean = f"{sum(c.stance for c in group) / len(group):.2f}" if group else "n/a"
        lines.append(f"mean stance, {label}: {mean} (n={len(group)})")
    lines.append("disagreements:")
    for c, g in zip(screened, gate, strict=True):
        if c.screen.passed != g:
            s = c.screen
            lines.append(
                f"  {c.candidate}: stance {c.stance}, screen {'pass' if s.passed else 'fail'}"
                f" vetoes={','.join(s.vetoes) or '-'} below_floor={','.join(s.below_floor) or '-'}"
                f" missing={','.join(s.missing) or '-'}"
            )
    return "\n".join(lines)


@click.command()
@click.argument("campaign_id")
@click.option("--lens", default="quality_value", show_default=True, help="Lens whose gate the screen copies.")
@click.option("--pass-stance", default=2, show_default=True, help="Stance needed to pass when the campaign has no `lens_gate` for the lens.")
@click.option("--store", type=click.Path(path_type=Path), help="Store root (default: LENSGRAPH_STORE_ROOT, else .lensgraph).")
def main(campaign_id: str, lens: str, pass_stance: int, store: Path | None) -> None:
    """Print how the deterministic quality screen agrees with CAMPAIGN_ID's gate on LENS."""
    click.echo(render(*screen_campaign(StoreLocation.from_settings(Settings(), store), campaign_id, lens, pass_stance)))


if __name__ == "__main__":
    main()
