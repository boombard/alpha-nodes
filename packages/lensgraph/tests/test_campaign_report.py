"""The campaign text report: progress lines, the per-stratum table, shortfall and review rejections."""

from pathlib import Path

from lensgraph.campaign import (
    BatchProgress,
    CampaignResult,
    CandidateDecision,
    Shortfall,
    StratumStats,
)
from lensgraph.campaign.report import progress_line, render_campaign_text, write_campaign_json
from lensgraph.types import CandidateRef


def _stats(name: str, **kw: object) -> StratumStats:
    base = {"stratum": name, "target": 2, "available": 5, "drawn": 4, "rejected_at": {}, "accepted": 2,
            "pass_rate": 0.5}
    return StratumStats.model_validate({**base, **kw})


def _decision(cand: str, stratum: str, stage: str, outcome: str, reason: str) -> CandidateDecision:
    return CandidateDecision(candidate=cand, stratum=stratum, batch=0, stage=stage, outcome=outcome,  # type: ignore[arg-type]
                             rule="r", reason=reason, run_id="run-1")


def _result(**kw: object) -> CampaignResult:
    base = {
        "campaign_id": "campaign-abc", "snapshot_hash": "deadbeef", "stop_reason": "quotas_met",
        "accepted": [CandidateRef(id="a-1", attrs={"kind": "a"})],
        "strata": [_stats("a"), _stats("b", rejected_at={"stage[0]": 1, "acceptance": 1, "review": 1})],
        "shortfall": [], "draws": [], "decisions": [], "run_ids": ["run-1"], "evaluated": 8,
        "llm_cost_usd": 1.2,
    }
    return CampaignResult.model_validate({**base, **kw})


def test_progress_line_format() -> None:
    p = BatchProgress(batch=2, drawn={"Energy": 4, "Industrials": 6}, accepted_total=17, total_min=50,
                      evaluated=60, max_evaluated=400, llm_cost_usd=1.2, max_llm_cost_usd=20.0)
    assert progress_line(p) == (
        "batch 3: drew 10 (Energy 4, Industrials 6) | accepted 17/50 | evaluated 60/400 | cost $1.20/$20.00"
    )
    uncapped = p.model_copy(update={"max_llm_cost_usd": None})
    assert progress_line(uncapped).endswith("| cost $1.20")


def test_render_campaign_text_quotas_met() -> None:
    text = render_campaign_text(_result())
    assert "campaign-abc" in text and "deadbeef" in text
    assert "stop reason: quotas_met" in text and "evaluated: 8" in text and "$1.20" in text
    header = next(line for line in text.splitlines() if line.startswith("stratum"))
    for col in ("target", "available", "drawn", "stage[0]", "acceptance", "review", "accepted", "pass rate"):
        assert col in header
    row = next(line for line in text.splitlines() if line.startswith("b "))
    assert row.split() == ["b", "2", "5", "4", "1", "1", "1", "2", "0.50"]
    assert "Quotas met" in text and "Shortfall" not in text


def test_render_campaign_text_shortfall_lists_strata_and_reasons() -> None:
    result = _result(
        stop_reason="exhausted",
        shortfall=[Shortfall(stratum="b", target=3, accepted=2, reason="exhausted"),
                   Shortfall(stratum="c", target=4, accepted=0, reason="stopped")],
    )
    text = render_campaign_text(result)
    assert "Quotas met" not in text
    section = text.split("Shortfall", 1)[1]
    assert "b: accepted 2/3 (exhausted)" in section
    assert "c: accepted 0/4 (stopped)" in section


def test_render_lists_review_rejections() -> None:
    result = _result(decisions=[
        _decision("a-1", "a", "review", "reject", "brief_conflict: off brief"),
        _decision("a-2", "a", "review", "pass", "no rejecting flags"),
        _decision("a-3", "a", "acceptance", "reject", "not this one"),
    ])
    text = render_campaign_text(result)
    section = text.split("Review rejections", 1)[1]
    assert "a-1 (a): brief_conflict: off brief" in section
    assert "a-2" not in section and "a-3" not in section
    assert "Review rejections" not in render_campaign_text(_result())


def test_write_campaign_json_round_trips(tmp_path: Path) -> None:
    result = _result()
    path = write_campaign_json(result, tmp_path / "out")
    assert path == tmp_path / "out" / "campaign.json"
    assert CampaignResult.model_validate_json(path.read_text()) == result
