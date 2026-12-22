"""Tests of the signal-lab runner and the synthetic panel generator."""

from datetime import date

import pytest
from alpha_nodes.evaluation.bounds import DELIST_GRID_NOTE
from alpha_nodes.evaluation.models import PANEL_SCHEMA, LabReport, LabSpec, PricePanel
from alpha_nodes.evaluation.report import render_text
from alpha_nodes.evaluation.run import (
    DIFFERENCE_NOTE,
    SURVIVORSHIP_NOTE,
    StageTimer,
    evaluate_differences,
    evaluate_overlaps,
    evaluate_panel,
    run_lab,
)
from alpha_nodes.evaluation.synthetic import synthetic_panel
from lensgraph.sources import PostgresSourceStore

from .conftest import NOW, PriceFeed

Feed = tuple[PostgresSourceStore, PriceFeed]


def _feed_spec(**extra: object) -> LabSpec:
    return LabSpec.model_validate(
        {
            "markets": [
                {
                    "name": "GB",
                    "calendar_mic": "XLON",
                    "symbols": ["AAA.L", "BBB.L"],
                    "cost": {"buy_bps": 50, "sell_bps": 10},
                }
            ],
            "signals": ["rev_1m", "mom_6_1"],
            "horizons": [1, 3],
            "history_start": date(2025, 1, 1),
            "formation_start": date(2025, 3, 1),
            "min_names": 2,
            "min_group": 1,
            "periods": [{"name": "recent", "start": date(2026, 1, 1), "end": date(2026, 12, 31)}],
            **extra,
        }
    )


async def test_run_lab_on_fake_feed(price_feed: Feed) -> None:
    store, _ = price_feed
    spec = _feed_spec()
    report = await run_lab(spec, store)
    keys = {(r.market, r.signal, r.ranking, r.horizon, r.period) for r in report.rows}
    expected = {
        ("GB", s, rk, h, p)
        for s in spec.signals
        for rk in spec.rankings
        for h in spec.horizons
        for p in ("all", "recent")
    }
    assert keys == expected
    assert len(report.rows) == len(expected)
    assert [c.market for c in report.coverage] == ["GB"]
    assert report.coverage[0].with_prices == 2
    stages = {t.stage for t in report.timings}
    assert stages == {"panel:GB", "signals:GB", "metrics:GB"}
    assert all(t.seconds >= 0 for t in report.timings)
    assert report.created_at == NOW


async def test_run_lab_fills_profiles(price_feed: Feed) -> None:
    store, _ = price_feed
    spec = _feed_spec(profile_months=3)
    report = await run_lab(spec, store)
    keys = {(p.market, p.signal, p.ranking, p.period) for p in report.profiles}
    assert keys == {("GB", s, rk, p) for s in spec.signals for rk in spec.rankings for p in ("all", "recent")}
    assert all([pt.k for pt in p.points] == [1, 2, 3] for p in report.profiles)
    assert {t.stage for t in report.timings} == {"panel:GB", "signals:GB", "metrics:GB"}
    off = await run_lab(_feed_spec(profile_months=0), store)
    assert off.profiles == []


async def test_report_notes_always_include_survivorship_and_costs(price_feed: Feed) -> None:
    store, _ = price_feed
    report = await run_lab(_feed_spec(), store)
    text = "\n".join(report.notes)
    assert "survivorship" in text.lower()
    assert "late start" in text.lower()
    assert "GB" in text and "50" in text and "10" in text  # assumed costs (bps)


def test_survivorship_note_states_both_directions() -> None:
    for phrase in ("understates", "overstates", "unknown", "top bucket", "US evidence"):
        assert phrase in SURVIVORSHIP_NOTE
    assert "documentation/research/signal-lab-survivorship.md" in SURVIVORSHIP_NOTE


async def test_notes_state_inference(price_feed: Feed) -> None:
    store, _ = price_feed
    report = await run_lab(_feed_spec(), store)
    notes = [n for n in report.notes if n.startswith("Inference")]
    assert len(notes) == 1
    note = notes[0]
    assert "EWC" in note and "Newey-West" in note and "fixed-b" in note and "naive" in note
    assert "0.4 n^(2/3)" in note and "LLSW" in note


async def test_report_roundtrips_json(price_feed: Feed) -> None:
    store, _ = price_feed
    report = await run_lab(_feed_spec(), store, offline=True)
    assert LabReport.model_validate_json(report.model_dump_json()) == report


def test_synthetic_panel_shape_and_schema() -> None:
    panel = synthetic_panel(40, 3, seed=1, sectors=4)
    PANEL_SCHEMA.validate(panel.tr)
    assert panel.tr.shape[1] == 40
    assert panel.tr.equals(panel.close)
    assert set(panel.sectors.values()) <= {f"sector_{i}" for i in range(4)}
    first = {col: panel.tr[col].first_valid_index() for col in panel.tr.columns}
    assert len(set(first.values())) > 1  # staggered listings
    assert panel.tr.index[0] in first.values()
    assert panel.formation.isin(panel.tr.index).all()
    assert panel.coverage.with_prices == 40
    again = synthetic_panel(40, 3, seed=1, sectors=4)
    assert again.tr.equals(panel.tr)


def _momentum_ic(drift_dispersion: float):
    panel = synthetic_panel(300, 12, seed=3, drift_dispersion=drift_dispersion)
    spec = LabSpec.model_validate(
        {
            "markets": [
                {"name": "SYN", "calendar_mic": "XNYS", "symbols": ["x"], "cost": {"buy_bps": 0, "sell_bps": 0}}
            ],
            "signals": ["mom_12_1"],
            "horizons": [1],
            "rankings": ["market"],
            "history_start": date(2000, 1, 1),
            "formation_start": date(2000, 1, 1),
        }
    )
    rows, _ = evaluate_panel(spec, spec.markets[0], panel, StageTimer())
    assert len(rows) == 1
    return rows[0].ic


def test_planted_drift_gives_positive_momentum_ic() -> None:
    planted = _momentum_ic(0.3)
    assert planted.mean is not None and planted.mean > 0
    assert planted.t_ewc is not None and planted.t_ewc > 2
    null = _momentum_ic(0.0)
    assert null.t_ewc is not None and abs(null.t_ewc) < 3



async def test_run_lab_without_grid_has_none(price_feed: Feed) -> None:
    store, _ = price_feed
    report = await run_lab(_feed_spec(), store)
    assert report.delist_grids == [] and DELIST_GRID_NOTE not in report.notes
    assert "delist_grid" not in {t.stage for t in report.timings}


async def test_run_lab_with_grid_has_one_per_row(price_feed: Feed) -> None:
    store, _ = price_feed
    report = await run_lab(_feed_spec(delist_grid={}, quantiles=2), store)
    assert DELIST_GRID_NOTE in report.notes and "delist_grid" in {t.stage for t in report.timings}
    keys = {(g.market, g.signal, g.ranking, g.horizon, g.period) for g in report.delist_grids}
    rows = {(r.market, r.signal, r.ranking, r.horizon, r.period) for r in report.rows if r.bottom_mean is not None}
    assert keys == rows and keys
    assert LabReport.model_validate_json(report.model_dump_json()) == report


def _overlap_spec(lab_spec: LabSpec, **extra: object) -> LabSpec:
    pairs = [
        {"a": "mom_6_1", "b": "mom_6_1"},
        {"a": "rev_1m", "b": "rev_1m_neg"},
        {"a": "mom_12_1", "b": "mom_6_1"},
    ]
    return LabSpec.model_validate(
        {**lab_spec.model_dump(mode="json"), "overlaps": pairs, "overlap_min_names": 4, **extra}
    )


def test_overlap_of_a_signal_with_itself_and_its_negation(toy_panel: PricePanel, lab_spec: LabSpec) -> None:
    spec = _overlap_spec(lab_spec)
    rows = {(o.a, o.b): o for o in evaluate_overlaps(spec, spec.markets[0], toy_panel)}
    same, negated = rows[("mom_6_1", "mom_6_1")], rows[("rev_1m", "rev_1m_neg")]
    assert (same.median, same.q25, same.q75) == pytest.approx((1.0, 1.0, 1.0))
    assert negated.median == pytest.approx(-1.0)
    assert same.market == "TOY" and same.n_dates > 12


def test_overlap_start_drops_earlier_dates_and_min_names_drops_thin_ones(toy_panel: PricePanel, lab_spec: LabSpec) -> None:
    full = {(o.a, o.b): o for o in evaluate_overlaps(_overlap_spec(lab_spec), lab_spec.markets[0], toy_panel)}
    late_spec = _overlap_spec(lab_spec, overlap_start="2022-01-01")
    late = {(o.a, o.b): o for o in evaluate_overlaps(late_spec, lab_spec.markets[0], toy_panel)}
    assert late[("mom_6_1", "mom_6_1")].n_dates < full[("mom_6_1", "mom_6_1")].n_dates
    assert late[("mom_6_1", "mom_6_1")].n_dates == 12
    # mom_12_1 needs 253 bars and the toy panel has only 6 symbols: with 7 names required no date qualifies.
    thin = evaluate_overlaps(_overlap_spec(lab_spec, overlap_min_names=7), lab_spec.markets[0], toy_panel)
    assert all(o.n_dates == 0 and o.median is None for o in thin)


async def test_run_lab_reports_overlaps_and_renders_them(price_feed: Feed) -> None:
    store, _ = price_feed
    pair = {"a": "rev_1m", "b": "rev_1m_neg"}
    report = await run_lab(_feed_spec(overlaps=[pair], overlap_min_names=2), store)
    assert [(o.market, o.a, o.b) for o in report.overlaps] == [("GB", "rev_1m", "rev_1m_neg")]
    assert report.overlaps[0].median == pytest.approx(-1.0)
    assert "overlap:GB" in {t.stage for t in report.timings}
    assert "GB: rev_1m vs rev_1m_neg: -1.000" in render_text(report)
    assert (await run_lab(_feed_spec(), store)).overlaps == []


def _arm_spec(**extra: object) -> LabSpec:
    """Two momentum signals standing in for a value and a profitability signal, on a synthetic panel."""
    return LabSpec.model_validate(
        {
            "markets": [
                {"name": "SYN", "calendar_mic": "XNYS", "symbols": ["x"], "cost": {"buy_bps": 5, "sell_bps": 5}}
            ],
            "signals": ["mom_12_1", "mom_6_1"],
            "horizons": [1],
            "rankings": ["market", "sector"],
            "history_start": date(2000, 1, 1),
            "formation_start": date(2000, 1, 1),
            "profile_months": 2,
            "arms": [
                {"name": "cond", "kind": "conditional", "value": "mom_6_1", "profitability": "mom_12_1"},
                {"name": "rs", "kind": "rank_sum", "value": "mom_6_1", "profitability": "mom_12_1"},
            ],
            "differences": [{"a": "cond", "b": "mom_6_1"}, {"a": "rs", "b": "cond"}],
            **extra,
        }
    )


@pytest.fixture(scope="module")
def arm_panel() -> PricePanel:
    return synthetic_panel(150, 8, seed=2, sectors=3, drift_dispersion=0.3)


def test_evaluate_panel_evaluates_arms_after_signals(arm_panel: PricePanel) -> None:
    spec = _arm_spec()
    rows, profiles = evaluate_panel(spec, spec.markets[0], arm_panel, StageTimer())
    assert [r.signal for r in rows] == ["mom_12_1"] * 2 + ["mom_6_1"] * 2 + ["cond"] * 2 + ["rs"] * 2
    assert {p.signal for p in profiles} == {"mom_12_1", "mom_6_1", "cond", "rs"}
    cond = next(r for r in rows if r.signal == "cond" and r.ranking == "sector")
    assert cond.ic.n > 0 and cond.names_median is not None


def test_evaluate_differences_pairs_the_operands(arm_panel: PricePanel) -> None:
    spec = _arm_spec()
    market = spec.markets[0]
    diffs = evaluate_differences(spec, market, arm_panel, StageTimer())
    assert [(d.a, d.b, d.ranking) for d in diffs] == [
        ("cond", "mom_6_1", "market"), ("cond", "mom_6_1", "sector"),
        ("rs", "cond", "market"), ("rs", "cond", "sector"),
    ]  # fmt: skip
    rows, _ = evaluate_panel(spec, market, arm_panel, StageTimer())
    by = {(r.signal, r.ranking): r for r in rows}
    # Paired over the dates where both operands are defined (the metrics tests check the mean by hand).
    n_cond, n_val = by["cond", "market"].ic.n, by["mom_6_1", "market"].ic.n
    assert 0 < diffs[0].ic.n <= min(n_cond, n_val)
    assert evaluate_differences(spec.model_copy(update={"differences": []}), market, arm_panel, StageTimer()) == []


async def test_run_lab_fills_differences_and_notes(price_feed: Feed) -> None:
    store, _ = price_feed
    arms = [{"name": "rs", "kind": "rank_sum", "value": "rev_1m", "profitability": "mom_6_1"}]
    diffs = [{"a": "rs", "b": "rev_1m"}]
    report = await run_lab(_feed_spec(arms=arms, differences=diffs), store)
    assert {r.signal for r in report.rows} == {"rev_1m", "mom_6_1", "rs"}
    assert {(d.a, d.b) for d in report.differences} == {("rs", "rev_1m")}
    assert "differences:GB" in {t.stage for t in report.timings}
    assert DIFFERENCE_NOTE in report.notes
    plain = await run_lab(_feed_spec(), store)
    assert plain.differences == [] and DIFFERENCE_NOTE not in plain.notes
