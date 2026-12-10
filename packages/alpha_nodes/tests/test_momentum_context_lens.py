"""momentum_context AI lens: blinding, neutral prompt, abstention, flag list, citations, glossary."""

import re
from typing import Any

import pytest
from alpha_nodes.lenses.momentum_context import MOMENTUM_CONTEXT_FLAGS, MomentumContext
from alpha_nodes.peers import MarketStateResult, PeerRankResult
from lensgraph.node import NodeContext
from lensgraph.types import CandidateRef
from lensgraph.verdict import LensVerdict
from pydantic_ai.messages import SystemPromptPart, UserPromptPart

from .ai_lens_helpers import Scripted, bound, parts, registry_for

pytestmark = pytest.mark.usefixtures("forbid_real_model_requests")

GOOD: dict[str, Any] = {
    "status": "ok",
    "stance": 1,
    "conviction": "low",
    "claims": [
        {
            "text": "Both momentum windows rank in the upper half of peers",
            "direction": 1,
            "cites": ["momentum_rank.percentile", "momentum_6_1_rank.percentile"],
        },
        {
            "text": "The market is not in crash conditions",
            "direction": 1,
            "cites": ["market_state.crash_conditions"],
        },
    ],
    "flags": [],
}

CANDIDATE_ID = "ACME.L"
NAME_LIST = [
    "buffett", "graham", "jegadeesh", "titman", "carhart", "fama", "french", "asness",
    "berkshire", "zotero", "nber", "ssrn", "lo and mackinlay", "moskowitz", "daniel",
]  # fmt: skip
MOMENTUM_FIELDS = ("mom_12_1", "mom_6_1", "rev_1m", "season_1y")
INPUT_NAMES = ("momentum_rank", "momentum_6_1_rank", "reversal_1m_rank", "season_1y_rank")


def rank(
    field: str, percentile: float | None = 0.8, fallback: bool = False, note: str | None = None, peer_set: str = "GB"
) -> PeerRankResult:
    quartile = None if percentile is None else min(4, int(percentile * 4) + 1)
    return PeerRankResult(
        field=field, percentile=percentile, quartile=quartile, peer_count=120, peer_set=peer_set,
        fallback=fallback, note=note,
    )  # fmt: skip


def state(crash: bool | None = False) -> MarketStateResult:
    return MarketStateResult(
        peer_set="GB", constituents=300, market_return_12m=0.08, market_return_24m=0.12,
        market_vol_126=0.14, market_vol_756=0.17, market_pct_above_ma=0.04, crash_conditions=crash,
    )  # fmt: skip


def make_inputs(**overrides: Any) -> dict[str, Any]:
    inputs: dict[str, Any] = {n: rank(f) for n, f in zip(INPUT_NAMES, MOMENTUM_FIELDS, strict=True)}
    inputs["market_state"] = state()
    inputs.update(overrides)
    return inputs


async def run_lens(model: Scripted, lens_params: dict[str, Any] | None = None, **overrides: Any) -> LensVerdict:
    lens = bound(MomentumContext(profile="test", **(lens_params or {})))
    ctx = NodeContext(
        run_id="r", candidate=CandidateRef(id=CANDIDATE_ID, attrs={"name": "Acme Holdings plc"}),
        services={"profiles": registry_for(model)},
    )  # fmt: skip
    return await lens.run(ctx, **make_inputs(**overrides))


async def test_inputs_are_blinded(make_model):
    model = make_model(GOOD)
    await run_lens(model)
    user = parts(model, UserPromptPart)
    assert not re.search(r"\d{4}-\d{2}-\d{2}", user)
    assert not re.search(r"\b(?:19|20)\d{2}\b", user)
    assert CANDIDATE_ID not in user and "ACME" not in user and "Acme" not in user
    assert "mom_12_1" in user and "crash_conditions" in user


async def test_prompt_has_no_names(make_model):
    model = make_model(GOOD)
    await run_lens(model)
    system = parts(model, SystemPromptPart).lower()
    assert [n for n in NAME_LIST if n in system] == []
    assert not re.search(r"\b(?:19|20)\d{2}\b", system)
    assert "do not guess" in system  # the blinding instruction


def test_inputs_are_only_ranks_and_market_state():
    assert set(MomentumContext.inputs) == {*INPUT_NAMES, "market_state"}
    assert MomentumContext.optional_inputs == {}


async def test_abstains_without_momentum_rank(make_model):
    model = make_model(GOOD)
    v = await run_lens(model, momentum_rank=rank("mom_12_1", None, note="fewer than 253 bars"))
    assert v.status == "abstained"
    assert "fewer than 253 bars" in (v.error or "")
    assert model.calls == []


def test_flag_codes_limited():
    assert MomentumContext.flag_codes == frozenset({"crash_conditions", "signals_disagree", "thin_peers"})
    assert MOMENTUM_CONTEXT_FLAGS == MomentumContext.flag_codes


async def test_unknown_flag_rejected(make_model):
    bad = {**GOOD, "flags": [{"severity": "warn", "code": "bogus", "text": "t", "cites": []}]}
    v = await run_lens(make_model(bad, GOOD))
    assert v.provenance.attempts == 2


async def test_allowed_flag_accepted(make_model):
    said = {
        **GOOD,
        "flags": [
            {"severity": "warn", "code": "crash_conditions", "text": "Crash conditions hold", "cites": ["market_state.crash_conditions"]}
        ],
    }
    v = await run_lens(make_model(said), market_state=state(True))
    assert [f.code for f in v.flags] == ["crash_conditions"]


async def test_claims_cite_rank_fields(make_model):
    v = await run_lens(make_model(GOOD))
    assert v.status == "ok"
    cites = {c for claim in v.claims for c in claim.cites}
    assert cites == {"momentum_rank.percentile", "momentum_6_1_rank.percentile", "market_state.crash_conditions"}


async def test_uncited_or_unknown_cite_rejected(make_model):
    bad = {**GOOD, "claims": [{**GOOD["claims"][0], "cites": ["momentum_rank.nonexistent"]}]}
    v = await run_lens(make_model(bad, GOOD))
    assert v.provenance.attempts == 2


async def test_prompt_states_principles(make_model):
    model = make_model(GOOD)
    await run_lens(model)
    system = parts(model, SystemPromptPart)
    for code in MOMENTUM_CONTEXT_FLAGS:
        assert code in system
    assert "+2" in system and "-2" in system
    assert "do not count" in system  # season_1y shares information with 12-1


def test_glossary_covers_inputs():
    lens = bound(MomentumContext())  # raises GlossaryError naming any uncovered field
    assert lens._dictionary.startswith("## Data dictionary")


def season_in_message(model: Scripted) -> bool:
    """Whether the user message shows the seasonal rank's data (not just a NOT AVAILABLE line)."""
    return "### season_1y_rank: NOT AVAILABLE" not in parts(model, UserPromptPart) and "season_1y" in parts(
        model, UserPromptPart
    )


async def test_gb_keeps_seasonal_rank(make_model):
    model = make_model(GOOD)
    await run_lens(model)
    assert season_in_message(model)


@pytest.mark.parametrize("peer_set", ["DE", "pool", "none"])
async def test_other_markets_and_pool_drop_seasonal_rank(make_model, peer_set):
    model = make_model(GOOD)
    v = await run_lens(model, season_1y_rank=rank("season_1y", 0.7, peer_set=peer_set))
    user = parts(model, UserPromptPart)
    assert "### season_1y_rank: NOT AVAILABLE" in user
    assert "season_1y\"" not in user  # no field value of the rank reached the model
    assert v.status == "ok"  # dropping it neither abstains nor breaks citations


async def test_dropped_seasonal_rank_cannot_be_cited(make_model):
    cites_season = {**GOOD, "claims": [{**GOOD["claims"][0], "cites": ["season_1y_rank.percentile"]}]}
    v = await run_lens(make_model(cites_season, GOOD), season_1y_rank=rank("season_1y", 0.7, peer_set="DE"))
    assert v.provenance.attempts == 2


async def test_season_markets_param_overrides_default(make_model):
    model = make_model(GOOD)
    await run_lens(model, {"season_markets": frozenset({"DE"})}, season_1y_rank=rank("season_1y", 0.7, peer_set="DE"))
    assert season_in_message(model)
    model = make_model(GOOD)
    await run_lens(model, {"season_markets": frozenset({"DE"})})  # GB no longer evidenced
    assert not season_in_message(model)
