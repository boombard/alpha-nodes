"""Signal-lab contracts: validation of the lab models and the panel schema."""

from datetime import date
from typing import Any

import pandas as pd
import pandera.errors as pa_errors
import pytest
from alpha_nodes.evaluation.models import (
    PANEL_SCHEMA,
    BandSpec,
    CostSpec,
    DelistGridSpec,
    LabSpec,
    PricePanel,
)
from lensgraph.sources import DateInterval, SourceUnavailable
from pydantic import ValidationError


def _spec(**over: Any) -> dict[str, Any]:
    market = {
        "name": "US",
        "calendar_mic": "XNYS",
        "symbols": ["A", "B"],
        "cost": {"buy_bps": 5, "sell_bps": 5},
    }
    base = {
        "markets": [market],
        "signals": ["mom_12_1"],
        "history_start": date(2020, 1, 1),
        "formation_start": date(2021, 1, 1),
    }
    return {**base, **over}


def _market(**over: Any) -> dict[str, Any]:
    return {**_spec()["markets"][0], **over}


def test_lab_spec_roundtrips_json(lab_spec: LabSpec) -> None:
    assert LabSpec.model_validate_json(lab_spec.model_dump_json()) == lab_spec


def test_unknown_field_rejected() -> None:
    with pytest.raises(ValidationError):
        LabSpec.model_validate(_spec(quantile=5))


def test_market_needs_exactly_one_universe() -> None:
    LabSpec.model_validate(_spec())
    both = _market(population={"countries": ["GB"]})
    with pytest.raises(ValidationError):
        LabSpec.model_validate(_spec(markets=[both]))
    neither = {k: v for k, v in _market().items() if k != "symbols"}
    with pytest.raises(ValidationError):
        LabSpec.model_validate(_spec(markets=[neither]))


def test_unknown_calendar_mic_rejected() -> None:
    with pytest.raises(ValidationError):
        LabSpec.model_validate(_spec(markets=[_market(calendar_mic="XXXX")]))


@pytest.mark.parametrize(
    "over",
    [
        {"signals": ["mom_12_1", "mom_12_1"]},
        {"horizons": [1, 1]},
        {"horizons": [0, 1]},
        {"markets": [_market(), _market()]},
    ],
)
def test_duplicate_signals_horizons_markets_rejected(over: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        LabSpec.model_validate(_spec(**over))


def test_dates_ordered() -> None:
    with pytest.raises(ValidationError):
        LabSpec.model_validate(_spec(history_start=date(2022, 1, 1)))
    with pytest.raises(ValidationError):
        LabSpec.model_validate(_spec(formation_end=date(2020, 6, 1)))


def test_period_named_all_rejected() -> None:
    period = {"name": "all", "start": date(2021, 1, 1), "end": date(2022, 1, 1)}
    with pytest.raises(ValidationError):
        LabSpec.model_validate(_spec(periods=[period]))


def test_band_defaults_to_none_and_half() -> None:
    assert LabSpec.model_validate(_spec()).band is None
    assert BandSpec().exit_pct == 0.5
    spec = LabSpec.model_validate(_spec(band={"exit_pct": 0.25}))
    assert spec.band == BandSpec(exit_pct=0.25)


@pytest.mark.parametrize(
    ("quantiles", "exit_pct", "ok"),
    [(4, 0.5, True), (4, 0.74, True), (4, 0.75, False), (4, 0.0, False), (4, -0.1, False),
     (2, 0.5, False), (2, 0.4, True), (5, 0.8, False), (5, 0.79, True)],
)  # fmt: skip
def test_band_exit_must_lie_below_entry(quantiles: int, exit_pct: float, ok: bool) -> None:
    over = _spec(quantiles=quantiles, band={"exit_pct": exit_pct})
    if ok:
        LabSpec.model_validate(over)
    else:
        with pytest.raises(ValidationError):
            LabSpec.model_validate(over)


def test_band_rejects_unknown_key() -> None:
    with pytest.raises(ValidationError):
        LabSpec.model_validate(_spec(band={"exit_pct": 0.5, "entry_pct": 0.8}))


def test_cost_round_trip() -> None:
    assert CostSpec(buy_bps=50, sell_bps=10).round_trip() == pytest.approx(0.006)


def test_panel_schema_accepts_toy_panel(toy_panel: PricePanel) -> None:
    PANEL_SCHEMA.validate(toy_panel.tr)
    PANEL_SCHEMA.validate(toy_panel.close)
    assert toy_panel.tr.index.equals(toy_panel.close.index)


def test_panel_schema_rejects_duplicate_dates_and_nonpositive(toy_panel: PricePanel) -> None:
    dup = pd.concat([toy_panel.tr.iloc[:2], toy_panel.tr.iloc[:1]])
    with pytest.raises(pa_errors.SchemaError):
        PANEL_SCHEMA.validate(dup)
    bad = toy_panel.tr.copy()
    bad.iloc[3, 0] = 0.0
    with pytest.raises(pa_errors.SchemaError):
        PANEL_SCHEMA.validate(bad)


WINDOW = DateInterval(start=date(2025, 1, 1), end=date(2025, 12, 31))


async def test_price_feed_serves_prices(price_feed) -> None:
    store, feed = price_feed
    await store.ensure("prices", ["BBB.L"], WINDOW)
    frame = store.query("prices", "BBB.L", WINDOW).frame
    assert frame["date"].min() == pd.Timestamp(feed.listed["BBB.L"])
    assert frame["date"].is_monotonic_increasing


async def test_price_feed_no_bars_symbol_returns_none(price_feed) -> None:
    store, _ = price_feed
    await store.ensure("prices", ["CCC.L"], WINDOW)
    assert store.query("prices", "CCC.L", WINDOW).frame.empty


async def test_price_feed_error_switch(price_feed) -> None:
    store, feed = price_feed
    feed.errors.add("AAA.L")
    with pytest.raises(SourceUnavailable):
        await store.ensure("prices", ["AAA.L"], WINDOW)


def test_lab_spec_profile_months_default_and_bounds() -> None:
    assert LabSpec.model_validate(_spec()).profile_months == 12
    assert LabSpec.model_validate(_spec(profile_months=0)).profile_months == 0
    with pytest.raises(ValidationError):
        LabSpec.model_validate(_spec(profile_months=-1))


def test_delist_grid_defaults_to_none_and_carries_the_notes_values() -> None:
    assert LabSpec.model_validate(_spec()).delist_grid is None
    grid = LabSpec.model_validate(_spec(delist_grid={})).delist_grid
    assert grid is not None and grid == DelistGridSpec()
    assert grid.fail_terminals == [-0.30, -0.55, -1.0] and grid.merger_terminals == [0.0194, 0.0231]
    assert grid.drift_points == pytest.approx([0, 1 / 3, 2 / 3, 1])
    assert grid.low_shares == [0.005, 0.012, 0.056] and grid.top_low_shares == [0.005]


@pytest.mark.parametrize(
    "over",
    [
        {"fail_terminals": []}, {"fail_terminals": [-0.3, -0.3]}, {"fail_terminals": [0.1]},
        {"fail_terminals": [-1.5]}, {"merger_terminals": [-1.5]}, {"drift_points": [1.5]},
        {"drift_points": [-0.1]}, {"low_shares": [0.0]}, {"low_shares": [1.5]},
        {"top_low_shares": [0.02]},  # not among low_shares
        {"surprise": 1},
    ],
)  # fmt: skip
def test_delist_grid_spec_rejects(over: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        DelistGridSpec.model_validate(over)


def test_delist_grid_spec_accepts_overrides() -> None:
    grid = DelistGridSpec(fail_terminals=[-0.5], drift_points=[0.0, 1.0], low_shares=[0.01], top_low_shares=[])
    assert grid.top_low_shares == []


def _arm(**over: Any) -> dict[str, Any]:
    return {"name": "val_cond", "kind": "conditional", "value": "earnings_yield", "profitability": "mom_12_1", **over}


def test_arms_and_differences_validate() -> None:
    spec = LabSpec.model_validate(
        _spec(
            signals=["mom_12_1", "earnings_yield"],
            arms=[_arm(), _arm(name="val_rs", kind="rank_sum")],
            differences=[{"a": "val_cond", "b": "earnings_yield"}, {"a": "val_cond", "b": "val_rs"}],
        )
    )
    assert [a.name for a in spec.arms] == ["val_cond", "val_rs"]
    assert LabSpec.model_validate_json(spec.model_dump_json()) == spec


@pytest.mark.parametrize(
    "arms",
    [
        [_arm(name="mom_12_1")],  # clashes with a signal name
        [_arm(), _arm()],  # duplicate arm name
        [_arm(name="Bad-Name")],  # not an identifier
        [_arm(value="mom_6_1")],  # component not in signals
        [_arm(profitability="rev_1m")],
        [_arm(kind="sum")],  # unknown kind
    ],
)
def test_bad_arm_rejected(arms: list[dict[str, Any]]) -> None:
    with pytest.raises(ValidationError):
        LabSpec.model_validate(_spec(signals=["mom_12_1", "earnings_yield"], arms=arms))


def test_difference_operand_must_be_signal_or_arm() -> None:
    base = _spec(signals=["mom_12_1", "earnings_yield"], arms=[_arm()])
    LabSpec.model_validate({**base, "differences": [{"a": "val_cond", "b": "mom_12_1"}]})
    with pytest.raises(ValidationError, match="val_cnd"):
        LabSpec.model_validate({**base, "differences": [{"a": "val_cnd", "b": "mom_12_1"}]})
    with pytest.raises(ValidationError, match="rev_1m"):  # a real signal that is not in `signals`
        LabSpec.model_validate({**base, "differences": [{"a": "val_cond", "b": "rev_1m"}]})
