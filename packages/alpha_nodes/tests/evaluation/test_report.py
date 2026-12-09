"""Tests of the lab config loader and the text report."""

import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
import yaml
from alpha_nodes.evaluation.bounds import DELIST_GRID_NOTE, delist_grids
from alpha_nodes.evaluation.models import (
    BandSpec,
    DelistGridSpec,
    LabReport,
    LabSpec,
    MetricRow,
    PanelCoverage,
    PanelExclusion,
    PeriodSpec,
    ProfilePoint,
    ProfileRow,
    StageTiming,
    TStats,
)
from alpha_nodes.evaluation.report import (
    DISAGREE_P,
    P_T3,
    LabConfig,
    family_size,
    load_lab_config,
    render_text,
    tier,
)
from pydantic import ValidationError
from scipy.stats import norm
from scipy.stats import t as student_t

from .conftest import NOW

REPO = Path(__file__).resolve().parents[4]
SOURCES = {"catalog": "alpha_nodes.catalog:CATALOG", "providers": {"prices": ["yfinance"]}}


def _write(tmp_path: Path, doc: dict) -> Path:
    path = tmp_path / "lab.yaml"
    path.write_text(yaml.safe_dump(doc, default_flow_style=False))
    return path


def test_load_lab_config_rejects_unknown_key(tmp_path: Path, lab_spec: LabSpec) -> None:
    doc = {"sources": SOURCES, "lab": lab_spec.model_dump(mode="json")}
    assert isinstance(load_lab_config(_write(tmp_path, doc)), LabConfig)
    with pytest.raises(ValidationError):
        load_lab_config(_write(tmp_path, {**doc, "extra": 1}))


LAB_CONFIGS = sorted((REPO / "runs").glob("*lab*.yaml"))


def test_there_are_lab_configs() -> None:
    assert LAB_CONFIGS, "no runs/*lab*.yaml found: the parametrized load test would be empty"


@pytest.mark.parametrize("path", LAB_CONFIGS, ids=lambda p: p.name)
def test_lab_configs_load(path: Path) -> None:
    """Every lab config under runs/ loads, so a new one is covered without editing this test."""
    assert isinstance(load_lab_config(path), LabConfig)


def test_m9_lab_yaml_screens_gb_de_and_us() -> None:
    """The M9 demo config holds GB, DE (one venue each) and the 99 pinned US large caps."""
    config = load_lab_config(REPO / "runs" / "m9_lab.yaml")
    markets = {m.name: m for m in config.lab.markets}
    assert list(markets) == ["GB", "US", "DE"]
    assert markets["US"].symbols is not None and len(markets["US"].symbols) == 99
    assert markets["GB"].cost.buy_bps == 60
    assert len(config.lab.signals) == 7
    venues = {}
    for name in ("GB", "DE"):
        population = markets[name].population
        assert population is not None
        venues[name] = [e for c in population.selected_countries() for e in population.listing_entities(c)]
    assert venues == {"GB": ["GB:XLON"], "DE": ["DE:XETR"]}


def _stats(mean: float | None, t: float | None = None, p: float | None = None) -> TStats:
    """Stats with the EWC t `t` (and its p, default Student t_20 from |t|); NW and naive t equal `t`."""
    if mean is None:
        return TStats(mean=None, t_naive=None, t_ewc=None, p_ewc=None, ewc_dof=None, t_nw=None, p_nw=None,
                      nw_crit=None, nw_lag=None, n=100)  # fmt: skip
    if p is None and t is not None:
        p = float(2 * student_t.sf(abs(t), 20))
    return TStats(mean=mean, t_naive=t, t_ewc=t, p_ewc=p, ewc_dof=20, t_nw=t, p_nw=p,
                  nw_crit=2.5, nw_lag=3, n=100)  # fmt: skip


def _row(signal: str, **extra: object) -> MetricRow:
    base = {
        "market": "TOY", "signal": signal, "ranking": "market", "horizon": 3, "period": "all",
        "names_median": 30.0, "ic": _stats(0.0309, 1.95), "spread": _stats(0.00842, 1.85),
        "top_excess": _stats(0.004, 1.0), "top_turnover": 0.4, "spread_net": 0.002,
        "top_excess_net": 0.0021,
    }  # fmt: skip
    return MetricRow.model_validate({**base, **extra})


@pytest.fixture
def report(lab_spec: LabSpec) -> LabReport:
    coverage = PanelCoverage(
        market="TOY", members=6, with_prices=5, exclusions=[PanelExclusion(symbol="X", reason="no bars")],
        late_start=["E"], suspect_bars=2,
        suspect_reasons={"non_session_bar": 2, "missing_sessions:1": 1}, notes=["a population note"],
    )  # fmt: skip
    undefined = _stats(None)
    rows = [
        _row("mom_12_1"),
        _row(
            "rev_1m",
            ic=undefined,
            spread=undefined,
            top_excess=undefined,
            top_turnover=None,
            top_excess_net=None,
            names_median=None,
        ),
    ]
    return LabReport(
        spec=lab_spec, created_at=NOW, coverage=[coverage], rows=rows,
        timings=[StageTiming(stage="panel:TOY", seconds=1.5)],
        notes=["Survivorship bias: universes are current listings only."],
    )  # fmt: skip


def test_render_text_sections(report: LabReport) -> None:
    text = render_text(report)
    assert "2026-11-30" in text and "TOY" in text
    assert "coverage: 6 members, 5 with prices" in text
    assert "no bars x1" in text and "late starts: 1" in text and "suspect bars: 2" in text
    assert "a population note" in text
    assert "-- TOY / mom_12_1 --" in text and "-- TOY / rev_1m --" in text
    assert "panel:TOY: 1.5 s" in text
    assert "Survivorship bias" in text
    undefined_row = next(ln for ln in text.splitlines() if ln.startswith("market ") and ln.split()[3] == "-")
    assert undefined_row.split()[3:] == ["-"] * 12


def test_render_text_prints_suspect_reasons(report: LabReport) -> None:
    text = render_text(report)
    assert "suspect reasons: missing_sessions:1 x1; non_session_bar x2" in text
    empty = report.model_copy(update={"coverage": [report.coverage[0].model_copy(update={"suspect_reasons": {}})]})
    assert "suspect reasons" not in render_text(empty)


def test_render_text_numbers(report: LabReport) -> None:
    text = render_text(report)
    assert "0.031 (1.95)" in text
    assert "0.84 (1.85)" in text
    assert "0.40" in text and "0.21" in text  # top excess gross and net, in percent


def test_cli_import_does_not_load_evaluation() -> None:
    code = "import sys, alpha_nodes.cli; sys.exit('alpha_nodes.evaluation' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def _summary(report: LabReport) -> list[str]:
    """Lines of the first market summary block (header excluded), up to the next blank line."""
    lines = render_text(report).splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith("-- TOY summary"))
    end = next(i for i in range(start, len(lines)) if lines[i] == "")
    return lines[start:end]


def _with_rows(report: LabReport, rows: list[MetricRow], period: str | None = None) -> LabReport:
    """`report` with `rows`, and (if given) a spec that declares the period `period`."""
    update: dict = {"rows": rows}
    if period:
        spec = report.spec.model_copy(
            update={"periods": [PeriodSpec(name=period, start=date(2021, 1, 1), end=date(2021, 12, 31))]}
        )
        update["spec"] = spec
    return report.model_copy(update=update)


def test_summary_block_per_market(report: LabReport) -> None:
    lines = render_text(report).splitlines()
    header_at = lines.index("-- TOY summary (market ranking) --")
    assert header_at > next(i for i, ln in enumerate(lines) if ln.startswith("coverage:"))
    assert header_at < lines.index("-- TOY / mom_12_1 --")
    block = _summary(report)
    assert block[1].split() == [
        "signal", "horizon", "all", "IC", "(EWC", "t)", "all", "spread", "%", "(EWC", "t)",
        "all", "top", "excess", "%", "(EWC", "t)", "flag",
    ]  # fmt: skip
    assert len(block) == 2 + 2  # header, column line, one line per signal and horizon
    assert block[2].startswith("mom_12_1") and block[3].startswith("rev_1m")


def test_summary_market_ranking_only(report: LabReport) -> None:
    sector = _row("mom_12_1", ranking="sector")
    block = _summary(_with_rows(report, [*report.rows, sector]))
    assert len(block) == 4


def test_summary_columns_per_period(report: LabReport) -> None:
    period = "pre"
    rows = [
        _row("mom_12_1"),
        _row("mom_12_1", period=period, ic=_stats(0.01, 0.5), spread=_stats(0.002, 0.4)),
    ]
    block = _summary(_with_rows(report, rows, period))
    assert "pre IC (EWC t)" in block[1] and "pre spread % (EWC t)" in block[1]
    assert "pre top excess % (EWC t)" in block[1]
    assert "0.031 (1.95)" in block[2] and "0.010 (0.50)" in block[2] and "0.20 (0.40)" in block[2]


def test_summary_flags_disagree_one_significant(report: LabReport) -> None:
    row = _row("mom_12_1", ic=_stats(0.03, 2.5), spread=_stats(0.008, 1.0))
    assert _summary(_with_rows(report, [row]))[2].endswith("disagree")


def test_summary_flags_disagree_opposite_signs(report: LabReport) -> None:
    row = _row("mom_12_1", ic=_stats(0.03, 2.5), spread=_stats(-0.008, -2.5))
    assert _summary(_with_rows(report, [row]))[2].endswith("disagree")


def test_summary_no_flag_when_both_agree(report: LabReport) -> None:
    for ic_t, sp_t in [(2.5, 2.2), (-2.5, -2.2), (1.0, 1.5)]:
        row = _row("mom_12_1", ic=_stats(0.03, ic_t), spread=_stats(0.008, sp_t))
        assert not _summary(_with_rows(report, [row]))[2].endswith("disagree")
    assert DISAGREE_P == 0.05


def test_summary_flags_any_period(report: LabReport) -> None:
    rows = [
        _row("mom_12_1"),
        _row("mom_12_1", period="pre", ic=_stats(0.03, 3.0), spread=_stats(0.008, 0.5)),
    ]
    assert _summary(_with_rows(report, rows, "pre"))[2].endswith("disagree")


def test_summary_undefined_prints_dash(report: LabReport) -> None:
    line = _summary(report)[3]  # rev_1m, all undefined
    assert line.split()[:2] == ["rev_1m", "3m"]
    assert line.split()[2:] == ["-", "-", "-"]
    assert not line.endswith("disagree")


def test_signal_tables_unchanged(report: LabReport) -> None:
    text = render_text(report)
    table = text.split("-- TOY / mom_12_1 --\n")[1].split("\n\n")[0].splitlines()
    assert table[0].split()[:3] == ["ranking", "horizon", "period"]
    assert table[1].split() == [
        "market", "3m", "all", "30", "0.031", "(1.95)", "0.0653", "20", "1.95", "0.0653", "3", "1.95",
        "0.84", "(1.85)", "0.40", "(1.00)", "0.21", "0.40",
    ]  # fmt: skip


def _table_of(report: LabReport, signal: str = "mom_12_1") -> list[str]:
    return render_text(report).split(f"-- TOY / {signal} --\n")[1].split("\n\n")[0].splitlines()


def test_signal_table_columns(report: LabReport) -> None:
    header = " ".join(_table_of(report)[0].split())
    assert header == (
        "ranking horizon period names IC (EWC t) IC p nu IC NW t IC NW p lag t naive "
        "spread % (EWC t) top excess % (EWC t) net % turnover"
    )


def test_cells_show_ewc_t(report: LabReport) -> None:
    row = _row(
        "mom_12_1",
        ic=_stats(0.0309, 2.41),
        spread=_stats(0.00842, 1.5),
        top_excess=_stats(0.004, 3.2),
    )
    line = _table_of(_with_rows(report, [row]))[1]
    assert "0.031 (2.41)" in line and "0.84 (1.50)" in line and "0.40 (3.20)" in line


def test_summary_flag_uses_ewc_p(report: LabReport) -> None:
    """The flag follows `p_ewc < DISAGREE_P`, whatever the NW t says."""
    split = _row("mom_12_1", ic=_stats(0.03, 1.0, p=0.04), spread=_stats(0.008, 1.0, p=0.2))
    assert _summary(_with_rows(report, [split]))[2].endswith("disagree")
    both_small = _row("mom_12_1", ic=_stats(0.03, 5.0, p=0.049), spread=_stats(0.008, 5.0, p=0.0499))
    assert not _summary(_with_rows(report, [both_small]))[2].endswith("disagree")
    at_threshold = _row("mom_12_1", ic=_stats(0.03, 5.0, p=0.05), spread=_stats(0.008, 5.0, p=0.2))
    assert not _summary(_with_rows(report, [at_threshold]))[2].endswith("disagree")


def test_band_columns_only_with_a_band(report: LabReport) -> None:
    assert "banded" not in render_text(report)
    banded_spec = report.spec.model_copy(update={"band": BandSpec()})
    rows = [
        _row(
            "mom_12_1",
            banded_excess=_stats(0.0052, 2.31),
            banded_buy_turnover=0.18,
            banded_excess_net=0.0031,
        ),
        _row("rev_1m"),  # a row without band numbers prints dashes
    ]
    text = render_text(report.model_copy(update={"spec": banded_spec, "rows": rows}))
    table = text.split("-- TOY / mom_12_1 --\n")[1].split("\n\n")[0].splitlines()
    assert table[0].split()[-10:] == [
        "turnover",
        "banded",
        "%",
        "(EWC",
        "t)",
        "banded",
        "net",
        "%",
        "banded",
        "buys",
    ]
    assert table[1].split()[-4:] == ["0.52", "(2.31)", "0.31", "0.18"]
    other = text.split("-- TOY / rev_1m --\n")[1].split("\n\n")[0].splitlines()
    assert other[1].split()[-3:] == ["-", "-", "-"]


def _profile(ranking: str = "market", period: str = "all", k_max: int = 3) -> ProfileRow:
    points = [
        ProfilePoint(k=k, ic=_stats(0.01 * k, 1.5 * k), cum_ic=None if k == k_max else 0.01 * k * (k + 1) / 2)
        for k in range(1, k_max + 1)
    ]
    return ProfileRow(market="TOY", signal="mom_12_1", ranking=ranking, period=period, points=points)  # type: ignore[arg-type]


def test_report_prints_profile_market_ranking_only(report: LabReport) -> None:
    spec = report.spec.model_copy(
        update={"periods": [PeriodSpec(name="recent", start=date(2021, 1, 1), end=date(2021, 12, 31))]}
    )
    profiles = [_profile(), _profile(period="recent"), _profile(ranking="sector")]
    lines = render_text(report.model_copy(update={"spec": spec, "profiles": profiles})).splitlines()
    assert lines.count("-- TOY / mom_12_1 one-month profile (market ranking) --") == 1
    assert not any("rev_1m one-month profile" in ln for ln in lines)
    start = lines.index("-- TOY / mom_12_1 one-month profile (market ranking) --")
    header, *body = lines[start + 1 : start + 5]
    assert header.split() == ["k", "all", "IC", "(EWC", "t)", "all", "cum", "IC", "recent", "IC", "(EWC", "t)",
                              "recent", "cum", "IC"]  # fmt: skip
    assert body[0].split()[:4] == ["1", "0.010", "(1.50)", "0.010"]
    assert body[2].split()[3] == "-"  # cum IC undefined at k = 3
    # It follows the signal's own table.
    assert lines.index("-- TOY / mom_12_1 --") < start < lines.index("-- TOY / rev_1m --")


def test_report_no_profile_when_disabled(report: LabReport) -> None:
    assert report.profiles == []
    assert "one-month profile" not in render_text(report)


# --- multiple testing (TASK-150) ---


def test_p_t3_is_three_sigma() -> None:
    assert P_T3 == pytest.approx(0.0026998, rel=1e-4)


def test_family_size_counts_defined_ewc_p(report: LabReport) -> None:
    """Rows x (IC, spread, top excess) with a defined p, plus every profile point's IC."""
    assert family_size(report) == 3  # mom_12_1 only; rev_1m is all undefined
    no_p = _row(
        "mom_12_1",
        ic=_stats(0.03, 2.0).model_copy(update={"p_ewc": None}),
        spread=_stats(0.008, 1.0),
        top_excess=_stats(0.004, 1.0),
    )
    sector = _row("mom_12_1", ranking="sector")
    assert family_size(_with_rows(report, [no_p, sector])) == 2 + 3
    assert (
        family_size(report.model_copy(update={"profiles": [_profile(k_max=4), _profile(ranking="sector")]}))
        == 3 + 4 + 3
    )


@pytest.mark.parametrize(
    ("p", "family", "expected"),
    [
        (4e-5, 1000, "strong"),  # below 0.05 / 1000 = 5e-5, which is below P_T3
        (1e-5, 1000, "strong"),
        (1e-4, 1000, "t3"),
        (5e-5, 1000, "t3"),  # not below the Bonferroni bar
        (0.002, 1000, "t3"),
        (P_T3, 1000, "exploratory"),  # strict
        (0.01, 1000, "exploratory"),
        (0.002, 5, "strong"),  # small family: 0.05 / 5 = 0.01 > P_T3, so the t 3 bar decides
        (0.003, 5, "exploratory"),
        (P_T3 / 2, 1, "strong"),
    ],
)
def test_tier_boundaries(p: float, family: int, expected: str) -> None:
    assert tier(p, family) == expected


def test_tier_none_is_exploratory() -> None:
    assert tier(None, 100) == "exploratory"


def test_header_states_family_and_bars(report: LabReport) -> None:
    lines = render_text(report).splitlines()
    formation = next(i for i, ln in enumerate(lines) if ln.startswith("formation:"))
    n = family_size(report)
    x = f"{0.05 / n:.3g}"
    y = f"{norm.isf(0.05 / n / 2):.3g}"
    assert lines[formation + 1] == (
        f"multiple testing: {n} tests; ** = Bonferroni 5 % (p < {x}, about |z| {y}; an upper bound, "
        "the tests are correlated) and t 3; * = t 3 (p < 0.0027); unmarked = exploratory"
    )


def _header_line(report: LabReport) -> str:
    return next(ln for ln in render_text(report).splitlines() if ln.startswith("multiple testing:"))


def test_header_says_which_tests_are_not_printed(report: LabReport) -> None:
    """Sector-ranking profile points count in N but have no table: the header says how many."""
    withp = report.model_copy(update={"profiles": [_profile(), _profile(ranking="sector", k_max=4)]})
    assert family_size(withp) == 3 + 3 + 4
    assert _header_line(withp).startswith(
        "multiple testing: 10 tests (4 of them sector-ranking profile points, in the JSON only); ** ="
    )


def test_header_unchanged_when_everything_is_printed(report: LabReport) -> None:
    printed = report.model_copy(update={"profiles": [_profile()]})
    assert _header_line(printed).startswith("multiple testing: 6 tests; ** =")
    assert "JSON only" not in _header_line(report)


def _marked_report(report: LabReport) -> LabReport:
    """A report whose IC is strong, spread t3 and top excess exploratory, with matching profile points."""
    row = _row("mom_12_1", ic=_stats(0.03, 5.0, p=1e-7), spread=_stats(0.008, 3.1, p=0.002),
               top_excess=_stats(0.004, 1.0, p=0.3))  # fmt: skip
    points = [ProfilePoint(k=k, ic=_stats(0.02, 4.0, p=1e-6), cum_ic=0.02) for k in range(1, 31)]
    profile = ProfileRow(market="TOY", signal="mom_12_1", ranking="market", period="all", points=points)
    return report.model_copy(update={"rows": [row], "profiles": [profile]})


def test_cells_carry_markers(report: LabReport) -> None:
    marked = _marked_report(report)
    assert family_size(marked) == 33  # 3 row tests + 30 profile points: 0.05 / 33 = 0.0015 < P_T3
    line = _table_of(marked)[1]
    assert "0.030 (5.00)**" in line
    assert "0.80 (3.10)*" in line and "0.80 (3.10)**" not in line
    assert "0.40 (1.00)" in line and "0.40 (1.00)*" not in line
    summary = _summary(marked)[2]
    assert "0.030 (5.00)**" in summary and "0.80 (3.10)*" in summary and "0.40 (1.00)" in summary
    assert "0.40 (1.00)*" not in summary
    text = render_text(marked)
    assert "0.020 (4.00)**" in text.split("one-month profile (market ranking) --\n")[1]


def test_undefined_cells_have_no_marker(report: LabReport) -> None:
    assert "-*" not in render_text(report)


def test_summary_has_top_excess_per_period(report: LabReport) -> None:
    rows = [_row("mom_12_1"), _row("mom_12_1", period="pre", top_excess=_stats(0.002, 2.2))]
    block = _summary(_with_rows(report, rows, "pre"))
    assert block[1].split().count("top") == 2
    assert block[2].split()[2:8] == ["0.031", "(1.95)", "0.84", "(1.85)", "0.40", "(1.00)"]
    assert "0.20 (2.20)" in block[2]


def test_disagree_flag_unchanged_by_top_excess(report: LabReport) -> None:
    agree = {"ic": _stats(0.03, 1.0), "spread": _stats(0.008, 1.5)}
    for top in (_stats(0.004, 9.0, p=1e-9), _stats(0.004, 0.1), _stats(None)):
        assert not _summary(_with_rows(report, [_row("mom_12_1", top_excess=top, **agree)]))[2].endswith("disagree")
    split = {"ic": _stats(0.03, 2.5), "spread": _stats(0.008, 1.0)}
    for top in (_stats(0.004, 9.0, p=1e-9), _stats(0.004, 0.1), _stats(None)):
        assert _summary(_with_rows(report, [_row("mom_12_1", top_excess=top, **split)]))[2].endswith("disagree")


def _grid_report(report: LabReport) -> LabReport:
    """`report` with the grid on: survivor means and ses on the mom_12_1 row, its grids attached."""
    row = _row(
        "mom_12_1", bottom_mean=0.02, top_mean=0.10, universe_mean=0.06,
        spread=_stats(0.04, 1.85).model_copy(update={"se_ewc": 0.01}),
        top_excess=_stats(0.04, 1.0).model_copy(update={"se_ewc": 0.01}),
    )  # fmt: skip
    spec = report.spec.model_copy(update={"delist_grid": DelistGridSpec(), "horizons": [3]})
    grids = delist_grids(DelistGridSpec(), [row])
    return report.model_copy(update={"spec": spec, "rows": [row], "delist_grids": grids, "notes": [*report.notes, DELIST_GRID_NOTE]})


def test_no_grid_section_without_grids(report: LabReport) -> None:
    assert "delisting sensitivity grid" not in render_text(report)


def test_grid_section_states_scope(report: LabReport) -> None:
    text = render_text(_grid_report(report))
    start = text.index("== delisting sensitivity grid ==")
    section = text[start : text.index("== timings ==")]
    assert "only the dropped-delisting effect" in section
    assert "selection on later success" in section
    assert "not a measured bias" in section and "every share, terminal return and drift in it is an assumption" in section


def test_grid_section_prints_anchors_and_one_line_per_row_set(report: LabReport) -> None:
    text = render_text(_grid_report(report))
    assert "share anchors at 3m" in text and "bottom 5.5 %, top 4.2 %, universe 1.7 %" in text
    table = text[text.index("-- TOY delisting grid") : text.index("== timings ==")].splitlines()[1:]
    lines = [ln for ln in table if ln.startswith("mom_12_1")]
    labels = ["bottom, failures", "top, merger-only", "top, mixed", "universe"]
    assert [next(lb for lb in labels if lb in ln) for ln in lines] == labels
    assert len(lines) == 4  # one summary line per row set; the cells are in the JSON, not the text


def test_grid_none_leaves_the_text_unchanged(report: LabReport) -> None:
    """Rows carrying survivor means but no grid print exactly what the report printed before."""
    with_means = report.model_copy(update={"rows": [_row("mom_12_1", bottom_mean=0.02, top_mean=0.1, universe_mean=0.06)]})
    assert render_text(with_means) == render_text(report.model_copy(update={"rows": with_means.rows}))
    assert "delisting" not in render_text(with_means)


def test_banded_t_beyond_the_bar_is_not_starred(report: LabReport) -> None:
    """The banded excess is outside the multiple-testing family: even a t of 9 prints without a marker."""
    banded_spec = report.spec.model_copy(update={"band": BandSpec()})
    row = _row("mom_12_1", banded_excess=_stats(0.0052, 9.0), banded_buy_turnover=0.18, banded_excess_net=0.0031,
               ic=_stats(0.03, 9.0), spread=_stats(0.01, 9.0))  # fmt: skip
    marked = report.model_copy(update={"spec": banded_spec, "rows": [row]})
    assert tier(marked.rows[0].banded_excess.p_ewc, family_size(marked)) == "strong"  # type: ignore[union-attr]
    text = render_text(marked)
    table = text.split("-- TOY / mom_12_1 --\n")[1].split("\n\n")[0].splitlines()
    assert "0.52 (9.00)" in table[1] and "0.52 (9.00)*" not in table[1]
    assert "0.030 (9.00)**" in table[1]  # the IC in the same row is still marked
    assert "banded t is outside the family and never marked" in text
