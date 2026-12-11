"""Print the saved spike results (`.spike_state/result_*.json`) as a markdown table."""

from common import STATE, Metrics

ORDER = ["a", "b", "c", "d", "e", "c_unpatched", "d_unpatched", "c_la0.25", "c_la4", "d_la0.25", "d_la4"]


def main() -> None:
    """One row per saved result, in the report's order."""
    print("| run | ann return | vol | Sharpe | max DD | turnover/mo | cost drag/yr | gross ret | names | s | peak MB |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for tag in ORDER:
        f = STATE / f"result_{tag}.json"
        if not f.exists():
            continue
        m = Metrics.model_validate_json(f.read_text())
        print(
            f"| {tag} | {m.ann_return:.2%} | {m.ann_vol:.2%} | {m.sharpe:.2f} | {m.max_drawdown:.1%} | "
            f"{m.monthly_turnover:.1%} | {m.ann_cost_drag:.2%} | {m.ann_return_gross:.2%} | {m.names_held:.1f} | "
            f"{m.seconds:.1f} | {m.peak_rss_mb:.0f} |"
        )


if __name__ == "__main__":
    main()
