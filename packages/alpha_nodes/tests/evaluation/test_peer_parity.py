"""Parity of the lens-path peer rank with the signal lab (TASK-169, milestone M10 parity test)."""

import numpy as np
import pandas as pd
import pytest
from alpha_nodes.evaluation.signals import compute_signal
from alpha_nodes.evaluation.synthetic import synthetic_panel
from alpha_nodes.kernels import peer_percentile
from alpha_nodes.nodes.peer_rank import rank_in_chain
from alpha_nodes.peers import PeerDistribution, PeerField, PeerGroup
from alpha_nodes.price_fields import field_value
from alpha_nodes.series import total_return

TOLERANCE = 7


@pytest.mark.parametrize("field", ["mom_12_1", "vol_252"])
def test_lens_ranking_equals_lab_peer_percentile(field: PeerField) -> None:
    panel = synthetic_panel(60, 4, seed=5, drift_dispersion=0.2, listing_spread=0.3)
    day: pd.Timestamp = panel.formation.to_list()[-6]
    lab = compute_signal(field, panel, TOLERANCE).loc[day]
    lab_pct = pd.Series(peer_percentile(lab.to_numpy(float)[None, :])[0], index=lab.index)

    values: dict[str, float | None] = {}
    for symbol in panel.tr.columns:
        bars = panel.tr[symbol].loc[:day].dropna()
        if bars.empty or day - bars.index[-1] > pd.Timedelta(days=TOLERANCE):
            continue  # not listed (or delisted) at the formation date, as the lab's grid treats it
        frame = pd.DataFrame(
            {
                "date": bars.index,
                "close": bars.to_numpy(),
                "dividends": 0.0,
                "currency": "USD",
                "quality": "ok",
            }
        )
        values[symbol] = field_value(field, total_return(frame), TOLERANCE)

    symbols = sorted(values)
    group = PeerGroup(key="SYN", symbols=symbols, values={field: [values[s] for s in symbols]})
    dist = PeerDistribution(
        effective_date=day.date(), screen="synthetic", min_peers=2, groups={"SYN": group}, fields=[field],
        grouping="listing_country",
    )  # fmt: skip

    ranked = {
        s: rank_in_chain(values[s], s, field, ["SYN"], dist).percentile
        for s in symbols
        if values[s] is not None
    }
    assert len(ranked) > 20  # the panel is big enough to say something
    assert set(ranked) == set(lab.dropna().index)
    for symbol, pct in ranked.items():
        assert pct == pytest.approx(lab_pct[symbol]), symbol
    assert all(np.isfinite(p) for p in ranked.values() if p is not None)
