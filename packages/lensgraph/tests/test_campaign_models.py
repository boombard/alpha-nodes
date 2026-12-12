"""Campaign spec/config/snapshot models and the campaign registry."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from lensgraph.campaign import (
    Budget,
    CampaignConfig,
    CampaignSpec,
    Exclusion,
    PopulationSnapshot,
    QuotaLevel,
    Quotas,
    RegisteredRef,
    default_campaign_registry,
)
from lensgraph.graph import ParamsError
from lensgraph.types import CandidateRef
from pydantic import ValidationError
from toy.population import ToyPopulation


def _spec_dict(**over: Any) -> dict[str, Any]:
    spec: dict[str, Any] = {
        "population": {"name": "toy_population"},
        "strata": "kind",
        "quotas": {"total_min": 6},
        "stages": [{"lenses": ["growth_lens"]}, {"lenses": ["safety_lens"], "gate": {"name": "lens_gate", "params": {"lens": "safety_lens"}}}],
        "acceptance": {"name": "evidence_floor", "params": {"min_direction": 0.0, "min_evidence_share": 0.5}},
        "budget": {"max_evaluated": 20},
        "seed": 1,
    }
    spec.update(over)
    return spec


def test_campaign_spec_from_yaml_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "c.yaml"
    path.write_text(yaml.safe_dump({"registry": "toy.registry:build_registry", "campaign": _spec_dict()}))
    cfg = CampaignConfig.from_yaml(path)
    assert cfg.campaign.strata == "kind"
    assert cfg.campaign.batch_size == 20
    assert CampaignConfig.model_validate(cfg.model_dump(mode="json")) == cfg


def test_unknown_key_rejected(tmp_path: Path) -> None:
    path = tmp_path / "c.yaml"
    path.write_text(yaml.safe_dump({"registry": "r:x", "campaign": _spec_dict(sead=3)}))
    with pytest.raises(ValidationError, match="sead"):
        CampaignConfig.from_yaml(path)


def test_lens_in_two_stages_rejected() -> None:
    with pytest.raises(ValidationError, match="growth_lens"):
        CampaignSpec.model_validate(_spec_dict(stages=[{"lenses": ["growth_lens"]}, {"lenses": ["growth_lens"]}]))


def test_stage_lenses_cumulative() -> None:
    spec = CampaignSpec.model_validate(_spec_dict())
    assert spec.stage_lenses(0) == ["growth_lens"]
    assert spec.stage_lenses(1) == ["growth_lens", "safety_lens"]


def test_quotas_explicit_requires_per_stratum_min() -> None:
    with pytest.raises(ValidationError, match="per_stratum_min"):
        Quotas(total_min=3, mode="explicit")
    assert Quotas(total_min=3, mode="explicit", per_stratum_min={"a": 3}).per_stratum_min == {"a": 3}


def test_quotas_per_stratum_min_forbidden_outside_explicit() -> None:
    with pytest.raises(ValidationError, match="per_stratum_min"):
        Quotas(total_min=3, mode="equal", per_stratum_min={"a": 3})


def test_snapshot_members_unique_and_sorted() -> None:
    a, b = CandidateRef(id="a"), CandidateRef(id="b")
    with pytest.raises(ValidationError, match="unique"):
        PopulationSnapshot(members=[a, a])
    with pytest.raises(ValidationError, match="sorted"):
        PopulationSnapshot(members=[b, a])


def test_snapshot_notes_are_part_of_the_hash() -> None:
    a = CandidateRef(id="a", attrs={})
    plain = PopulationSnapshot(members=[a])
    noted = PopulationSnapshot(members=[a], notes=["listings not covered: FR"])
    assert plain.notes == [] and plain.snapshot_hash() != noted.snapshot_hash()


def test_snapshot_hash_stable_and_content_sensitive() -> None:
    a, b = CandidateRef(id="a"), CandidateRef(id="b")
    base = PopulationSnapshot(members=[a, b])
    assert base.snapshot_hash() == PopulationSnapshot(members=[a, b]).snapshot_hash()
    assert base.snapshot_hash() != PopulationSnapshot(members=[a]).snapshot_hash()
    assert base.snapshot_hash() != PopulationSnapshot(members=[a, b], excluded=[Exclusion(id="c", reason="x")]).snapshot_hash()


def test_registry_unknown_name_lists_known() -> None:
    reg = default_campaign_registry()
    with pytest.raises(ParamsError, match="nope.*evidence_floor"):
        reg.policy(RegisteredRef(name="nope"))
    reg.register_population(ToyPopulation)
    with pytest.raises(ParamsError, match="nope.*toy_population"):
        reg.population(RegisteredRef(name="nope"))


def test_registry_bad_params_is_params_error() -> None:
    reg = default_campaign_registry()
    with pytest.raises(ParamsError, match="min_directon"):
        reg.policy(RegisteredRef(name="evidence_floor", params={"min_directon": 1, "min_evidence_share": 0.1}))
    assert reg.policy(RegisteredRef(name="lens_gate", params={"lens": "x"})).name == "lens_gate"


async def test_toy_population_snapshot() -> None:
    snap = await ToyPopulation().snapshot({})
    kinds = [m.attrs["kind"] for m in snap.members]
    assert set(kinds) == {"bacterium", "yeast", "archaeon"}
    assert kinds.count("archaeon") == 2
    assert snap.snapshot_hash() == (await ToyPopulation().snapshot({})).snapshot_hash()


@pytest.mark.parametrize(
    "build",
    [
        lambda: Quotas(total_min=3, mode="explicit", per_stratum_min={"a": -1}),
        lambda: Quotas(total_min=3, per_stratum_max=0),
        lambda: Quotas(total_min=3, mode="explicit", per_stratum_min={"a": 4}, per_stratum_max=3),
        lambda: Budget(max_evaluated=5, max_llm_cost_usd=0),
        lambda: Budget(max_evaluated=5, max_wall_s=-1),
    ],
    ids=["negative_min", "zero_max", "min_above_max", "zero_cost", "negative_wall"],
)
def test_quota_and_budget_numbers_bounded(build: Callable[[], object]) -> None:
    with pytest.raises(ValidationError):
        build()


def _nested(*levels: dict[str, Any], total_min: int = 40) -> dict[str, Any]:
    return {"total_min": total_min, "mode": "nested", "levels": list(levels)}


def test_single_strata_string_unchanged() -> None:
    spec = CampaignSpec.model_validate(_spec_dict())
    assert spec.strata == "kind" and spec.strata_attrs == ["kind"]
    assert CampaignSpec.model_validate(_spec_dict(strata=["a", "b"])).strata_attrs == ["a", "b"]


def test_nested_requires_levels_matching_strata() -> None:
    level = {"attr": "region", "mode": "equal"}
    with pytest.raises(ValidationError, match="levels"):
        Quotas(total_min=4, mode="nested")
    with pytest.raises(ValidationError, match="levels"):
        Quotas(total_min=4, levels=[QuotaLevel(attr="region", mode="equal")])  # levels without nested
    ok = _spec_dict(strata=["region", "sector"], quotas=_nested(level, {"attr": "sector", "mode": "proportional"}))
    assert [lv.attr for lv in CampaignSpec.model_validate(ok).quotas.levels] == ["region", "sector"]
    for strata, quotas in [
        (["region", "sector"], _nested(level)),  # too few levels
        ("region", _nested(level, {"attr": "sector", "mode": "equal"})),  # too many
        (["sector", "region"], _nested(level, {"attr": "sector", "mode": "equal"})),  # wrong order
    ]:
        with pytest.raises(ValidationError, match="levels"):
            CampaignSpec.model_validate(_spec_dict(strata=strata, quotas=quotas))


def test_explicit_only_on_level_one() -> None:
    with pytest.raises(ValidationError, match="level 1"):
        Quotas.model_validate(_nested(
            {"attr": "region", "mode": "equal"},
            {"attr": "sector", "mode": "explicit", "per_value": {"a": 40}},
        ))
    with pytest.raises(ValidationError, match="per_value"):
        Quotas.model_validate(_nested({"attr": "region", "mode": "equal", "per_value": {"EU": 40}}))


def test_explicit_per_value_sums_to_total_min() -> None:
    explicit = {"attr": "region", "mode": "explicit", "per_value": {"EU": 20, "US": 19}}
    with pytest.raises(ValidationError, match="total_min"):
        Quotas.model_validate(_nested(explicit))
    explicit["per_value"] = {"EU": 20, "US": 20}
    assert Quotas.model_validate(_nested(explicit)).levels[0].per_value == {"EU": 20, "US": 20}
    with pytest.raises(ValidationError, match="per_value"):
        Quotas.model_validate(_nested({"attr": "region", "mode": "explicit"}))
