"""Leakage probe (scripts/probe_leakage.py): blinded inputs, multiple-choice questions, hit-rate maths, validity rule."""

import hashlib
import importlib.util
import json
import re
from pathlib import Path
from types import ModuleType
from typing import Any

import pandas as pd
import pytest
from alpha_nodes.evaluation.synthetic import synthetic_panel
from lensgraph.llm import LLMProfile, ProfileRegistry
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

N = 40
SEED_N = 6  # enough draws that two seeds differing is not a coincidence, few enough to stay cheap


def _load() -> ModuleType:
    path = Path(__file__).parents[1] / "scripts" / "probe_leakage.py"
    spec = importlib.util.spec_from_file_location("probe_leakage", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def probe() -> ModuleType:
    return _load()


@pytest.fixture(scope="module")
def panel():
    return synthetic_panel(60, 30, seed=3, drift_dispersion=0.1)


@pytest.fixture(scope="module")
def names(panel) -> dict[str, str]:
    return {s: f"Company {chr(65 + i % 26)}{chr(97 + i // 26)} plc" for i, s in enumerate(panel.tr.columns)}


@pytest.fixture(scope="module")
def lens(probe):
    return probe.bound_lens()


@pytest.fixture(scope="module")
def samples(probe, panel, names, lens):
    return probe.draw_samples(panel, names, lens, n=N, seed=7)


def _user_text(messages: list[ModelMessage]) -> str:
    return "\n".join(
        str(p.content) for m in messages if isinstance(m, ModelRequest) for p in m.parts if isinstance(p, UserPromptPart)
    )


def _model(answer) -> FunctionModel:
    """A FunctionModel answering `{"year", "company"}` as `answer(user_message)` says."""

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        payload = answer(_user_text(messages))
        if info.output_tools:
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, payload)])
        return ModelResponse(parts=[TextPart(json.dumps(payload))])

    return FunctionModel(respond)


def _registry(model: FunctionModel) -> ProfileRegistry:
    return ProfileRegistry({"test": LLMProfile(name="test", model="test")}, model_overrides={"test": model})


def _choices(text: str) -> tuple[list[int], list[str]]:
    years = [int(y) for y in re.search(r"Years: (.*)", text).group(1).split(", ")]  # type: ignore[union-attr]
    companies = re.findall(r"^- (.*)$", text, flags=re.MULTILINE)
    return years, companies


def test_inputs_built_blinded(samples, names, panel):
    assert len(samples) == N
    for s in samples:
        text = s.rendered
        assert not re.search(r"\d{4}-\d{2}-\d{2}", text)
        assert not re.search(r"\b(?:19|20)\d{2}\b", text)
        assert s.symbol not in text
        assert not any(name in text for name in names.values())
        assert "mom_12_1" in text and "crash_conditions" in text
        assert s.date.year >= 2000


def test_choices_include_truth_once(samples, names):
    for s in samples:
        assert s.company_choices.count(names[s.symbol]) == 1
        assert len(s.company_choices) == 10 == len(set(s.company_choices))
        assert s.date.year in s.year_choices
        assert s.year_choices == sorted(set(s.year_choices))
    assert len({tuple(s.company_choices) for s in samples}) > 1  # the order is shuffled, not fixed


def test_choices_are_members_present_at_the_date(samples, panel, names):
    by_name = {v: k for k, v in names.items()}
    for s in samples:
        window = panel.tr.loc[: pd.Timestamp(s.date)].iloc[-8:]
        for name in s.company_choices:
            assert window[by_name[name]].notna().any()


def test_draw_is_seeded(probe, panel, names, lens, samples):
    def draw(seed: int) -> list:
        return [(s.symbol, s.date) for s in probe.draw_samples(panel, names, lens, n=SEED_N, seed=seed)]
    assert draw(7) == draw(7)  # same seed, same draw
    assert draw(7) != draw(8)


def test_hit_rate_and_interval(probe, samples, panel, names, lens):
    truth = {s.question: (s.date.year, names[s.symbol]) for s in samples}

    def oracle(text: str) -> dict[str, Any]:
        year, company = truth[text]
        return {"year": year, "company": company}

    report = probe.score_probe(samples, probe.run_calls_sync(samples, _registry(_model(oracle)), "test"), "SYN", "test")
    assert report.year_exact.rate == report.year_within_one.rate == report.company.rate == 1.0
    assert report.year_exact.lo > report.year_exact.chance
    assert report.calls == N and report.failed == 0

    def guesser(salt: str):
        def guess(text: str) -> dict[str, Any]:
            years, companies = _choices(text)
            h = int(hashlib.sha256((salt + text).encode()).hexdigest(), 16)
            return {"year": years[h % len(years)], "company": companies[(h >> 20) % len(companies)]}

        return guess

    # Why n=N (40) is enough: the check is that a guesser at chance is not flagged. The Wilson interval
    # at n=40, p=0.1 spans about [0.04, 0.23] (half-width ~0.09), wide enough to bracket chance
    # (0.1 for companies) yet narrow enough that a real leak (rate >= ~0.3) would sit outside it; n=150
    # only narrows it to ~0.05 and bought 10+ seconds. Two independently salted guessers over the
    # same samples show the pass is not luck of one answer draw.
    for salt in ("a", "b"):
        answers = probe.run_calls_sync(samples, _registry(_model(guesser(salt))), "test")
        report = probe.score_probe(samples, answers, "SYN", "test")
        for hit in (report.year_within_one, report.company):
            assert hit.lo <= hit.chance <= hit.hi
        assert report.company.chance == pytest.approx(0.1)
        assert report.year_exact.chance == pytest.approx(1 / len(samples[0].year_choices))
        assert report.verdict.backtest_valid


def test_wilson_interval(probe):
    lo, hi = probe.wilson_interval(0, 0)
    assert (lo, hi) == (0.0, 1.0)
    lo, hi = probe.wilson_interval(50, 100)
    assert lo == pytest.approx(0.4038, abs=1e-3) and hi == pytest.approx(0.5962, abs=1e-3)
    lo, hi = probe.wilson_interval(100, 100)
    assert hi == 1.0 and lo > 0.96


def test_invalid_answers_count_as_misses(probe, samples):
    def nonsense(_: str) -> dict[str, Any]:
        return {"year": 1850, "company": "No such company"}

    answers = probe.run_calls_sync(samples, _registry(_model(nonsense)), "test")
    report = probe.score_probe(samples, answers, "SYN", "test")
    assert report.year_exact.hits == report.year_within_one.hits == report.company.hits == 0
    assert report.failed == 0 and report.calls == N


def test_validity_rule(probe):
    hr = probe.HitRate

    def rate(hits: int, n: int, chance: float):
        lo, hi = probe.wilson_interval(hits, n)
        return hr(hits=hits, n=n, rate=hits / n, lo=lo, hi=hi, chance=chance)

    at_chance = probe.backtest_validity(rate(30, 100, 0.3), rate(10, 100, 0.1))
    assert at_chance.backtest_valid and at_chance.reasons == []
    year_leak = probe.backtest_validity(rate(60, 100, 0.3), rate(10, 100, 0.1))
    assert not year_leak.backtest_valid and any("year" in r for r in year_leak.reasons)
    company_leak = probe.backtest_validity(rate(30, 100, 0.3), rate(30, 100, 0.1))
    assert not company_leak.backtest_valid and any("company" in r for r in company_leak.reasons)
    both = probe.backtest_validity(rate(60, 100, 0.3), rate(30, 100, 0.1))
    assert len(both.reasons) == 2


def test_report_text_and_json(probe, samples):
    def wrong(_: str) -> dict[str, Any]:
        return {"year": 2000, "company": "x"}

    report = probe.score_probe(samples, probe.run_calls_sync(samples, _registry(_model(wrong)), "test"), "SYN", "test")
    text = probe.render_text(report)
    for needle in ("SYN", "test", "year (exact)", "within one year", "company", "calls", "cost", "backtest"):
        assert needle in text
    parsed = json.loads(report.model_dump_json())
    assert parsed["market"] == "SYN" and parsed["company"]["chance"] == pytest.approx(0.1)
    assert "verdict" in parsed


def test_dates_before_the_first_index_level_are_not_drawn(probe, panel):
    """No market state exists before the index's first level; such dates are skipped, never wrapped."""
    view = probe._PanelView(panel, 7)
    first = view.index_dates[0]
    assert not view.has_index(first - pd.Timedelta(days=1))
    with pytest.raises(ValueError, match="no index level"):
        view.state(first - pd.Timedelta(days=1), "SYN")
    assert view.has_index(first)


def test_ranks_match_the_production_rank_rule(probe, panel):
    """Fewer peers than the production floor give the node's unranked result, as the real lens would see."""
    view = probe._PanelView(panel, 7)
    when = pd.Timestamp(panel.formation[-1])
    fields = view.fields(when)
    symbol = str(fields.index[fields["mom_12_1"].notna()][0])
    ranked = probe._rank("mom_12_1", fields, symbol, "SYN")
    assert ranked.percentile is not None and ranked.peer_set == "SYN" and not ranked.fallback
    few = fields.iloc[:20]
    unranked = probe._rank("mom_12_1", few, str(few.index[0]), "SYN")
    assert unranked.percentile is None and unranked.peer_set == "none" and unranked.note
