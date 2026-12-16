"""Walk-forward IC evidence: no look-ahead, parity with the signal lab's market-ranking IC."""

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.backtest.evidence import ic_series, walk_forward_corr, walk_forward_evidence
from alpha_nodes.backtest.models import EvidenceSpec
from alpha_nodes.evaluation.metrics import _series, tstats
from alpha_nodes.evaluation.models import CostSpec, LabSpec, MarketSpec
from alpha_nodes.evaluation.signals import compute_signal, sample_levels
from alpha_nodes.evaluation.synthetic import synthetic_panel
from alpha_nodes.kernels import peer_percentile

TOLERANCE = 7


@pytest.fixture(scope="module")
def panel():
    return synthetic_panel(60, 6, seed=3, drift_dispersion=0.3, listing_spread=0.2)


@pytest.fixture(scope="module")
def sig_levels(panel):
    sig = compute_signal("mom_12_1", panel, TOLERANCE)
    return sig.to_numpy(dtype=float), sample_levels(panel, TOLERANCE).to_numpy(dtype=float)


@pytest.fixture(scope="module")
def ic(sig_levels) -> np.ndarray:
    sig, levels = sig_levels
    return ic_series(peer_percentile(sig), levels)


def test_ic_series_matches_lab_rank_ic(panel, sig_levels, ic) -> None:
    sig, levels = sig_levels
    spec = LabSpec(
        markets=[
            MarketSpec(
                name="SYN", calendar_mic="XLON", symbols=["x"], cost=CostSpec(buy_bps=0, sell_bps=0)
            )
        ],
        signals=["mom_12_1"],
        history_start=panel.formation[0].date(),
        formation_start=panel.formation[0].date(),
    )
    lab = _series(
        pd.DataFrame(sig, index=panel.formation),
        pd.DataFrame(levels, index=panel.formation),
        None,
        1,
        spec,
    )["ic"].to_numpy()
    assert np.isfinite(ic).sum() > 20
    np.testing.assert_allclose(ic, lab, equal_nan=True)


def _evidence(ic, panel, t, **kw):
    return walk_forward_evidence({"mom_12_1": ic}, panel.formation, t, "SYN", EvidenceSpec(**kw))


def test_evidence_window_ends_before_formation(panel, ic) -> None:
    for t in (45, 60, len(panel.formation) - 1):
        (ev,) = _evidence(ic, panel, t, min_months=12)
        assert ev.status == "measured"
        assert ev.window_end < panel.formation[t].date()
        assert ev.window_start is not None and ev.window_start <= ev.window_end
        assert ev.source == "backtest:walk-forward"
        assert ev.market == "SYN" and ev.signal_id == "mom_12_1"


def test_evidence_unchanged_by_future_returns(panel, sig_levels) -> None:
    sig, levels = sig_levels
    t = 50
    pct = peer_percentile(sig)
    base = _evidence(ic_series(pct, levels), panel, t, min_months=12)
    bumped = levels.copy()
    rng = np.random.default_rng(1)
    bumped[t:] *= rng.uniform(0.5, 2.0, bumped[t:].shape)  # levels from formation[t] on
    other = _evidence(ic_series(pct, bumped), panel, t, min_months=12)
    assert base == other


def test_short_history_is_unmeasured(panel, ic) -> None:
    (ev,) = _evidence(ic, panel, 10, min_months=36)
    assert ev.status == "unmeasured"
    assert ev.window_end < panel.formation[10].date()


def test_rolling_window_counts_at_most_window_months(panel, ic) -> None:
    (ev,) = _evidence(ic, panel, 70, window="rolling", window_months=24, min_months=12)
    assert ev.n_months == 24


def test_ic_se_is_the_ewc_standard_error_of_the_window(panel, ic) -> None:
    t = 60
    (ev,) = _evidence(ic, panel, t, min_months=12)
    window = ic[: t - 1][np.isfinite(ic[: t - 1])]
    assert ev.ic_se == pytest.approx(tstats(pd.Series(window), 1).se_ewc)
    (rolling,) = _evidence(ic, panel, t, window="rolling", window_months=24, min_months=12)
    assert rolling.ic_se == pytest.approx(tstats(pd.Series(window[-24:]), 1).se_ewc)


def test_walk_forward_corr_uses_rows_before_t(panel) -> None:
    """The correlation at `t` is the mean over rows `< t` of the per-row correlation; later rows change nothing."""
    rng = np.random.default_rng(0)
    rows, names = len(panel.formation), 30
    base = rng.normal(size=(rows, names))
    z = {"a": base, "b": 0.6 * base + 0.8 * rng.normal(size=(rows, names)), "c": rng.normal(size=(rows, names))}
    spec = EvidenceSpec(min_months=3)
    t = 40
    corr = walk_forward_corr(z, t, spec)
    expected = np.mean([np.corrcoef([z[k][s] for k in z]) for s in range(t)], axis=0)
    assert corr.shape == (3, 3)
    assert corr == pytest.approx(expected)
    assert corr[0, 1] > 0.4 and np.allclose(np.diag(corr), 1.0)
    shaken = {k: np.where(np.arange(rows)[:, None] >= t, rng.normal(size=v.shape), v) for k, v in z.items()}
    assert walk_forward_corr(shaken, t, spec) == pytest.approx(corr)


def test_walk_forward_corr_skips_thin_rows_and_respects_rolling_window() -> None:
    rng = np.random.default_rng(1)
    z = {"a": rng.normal(size=(20, 25)), "b": rng.normal(size=(20, 25))}
    z["a"][8, :] = np.nan  # a row with no scores contributes nothing
    spec = EvidenceSpec(window="rolling", window_months=4, min_months=3)
    corr = walk_forward_corr(z, 10, spec)
    expected = np.mean([np.corrcoef(z["a"][s], z["b"][s])[0, 1] for s in (6, 7, 9)])
    assert corr[0, 1] == pytest.approx(expected)
    assert walk_forward_corr(z, 0, spec) == pytest.approx(np.eye(2))  # no rows before t: no correlation known
