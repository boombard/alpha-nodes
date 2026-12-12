"""Illustration for research/expected-returns.md, section 7: what noisy IC estimates do to a blend of signals.

Throwaway research code, assumed parameters (not measurements). K standardised signals with cross-sectional
correlation matrix R; the next return correlates with signal k at `true_ic[k]` and with nothing else. A blend
`s = w'z` then has IC = (w'ic) / sqrt(w'Rw). Each month's IC estimate has sd 0.17 (the GB 12-1 monthly IC series,
research/signal-lab-momentum.md; derived in expected-returns.md), so T months give a standard error 0.17/sqrt(T).

Run: uv run python spikes/m13-portfolio/blend_sim.py
"""

import numpy as np

SD_IC = 0.17
RNG = np.random.default_rng(7)


def blend_ic(w: np.ndarray, ic: np.ndarray, corr: np.ndarray) -> float:
    """True IC of the blend `w'z` given true per-signal ICs and signal correlation."""
    return float(w @ ic / np.sqrt(w @ corr @ w))


def run(true_ic: list[float], rho: float, label: str, trials: int = 4000) -> None:
    ic = np.array(true_ic)
    k = len(ic)
    corr = np.full((k, k), rho)
    np.fill_diagonal(corr, 1.0)
    best = blend_ic(np.linalg.solve(corr, ic), ic, corr)
    equal = blend_ic(np.ones(k), ic, corr)
    print(f"\n{label}: true ICs {true_ic}, signal corr {rho}; oracle blend IC {best:.4f}, equal-weight {equal:.4f}")
    print("  T months | IC-weighted | optimised R^-1 ic | 50/50 shrink of IC-weighted to equal | (mean true IC of the blend; equal-weight above)")
    for t in (24, 60, 120, 240, 380):
        se = SD_IC / np.sqrt(t)
        res = {"icw": [], "opt": [], "shr": []}
        for _ in range(trials):
            est = ic + RNG.normal(0, se, k)
            w_icw = np.clip(est, 0, None)
            if w_icw.sum() == 0:
                w_icw = np.ones(k)
            w_opt = np.linalg.solve(corr, est)
            w_opt = np.clip(w_opt, 0, None) if (w_opt > 0).any() else np.ones(k)
            w_shr = 0.5 * w_icw / w_icw.sum() + 0.5 * np.ones(k) / k
            res["icw"].append(blend_ic(w_icw, ic, corr))
            res["opt"].append(blend_ic(w_opt, ic, corr))
            res["shr"].append(blend_ic(w_shr, ic, corr))
        print(f"  {t:>8} | {np.mean(res['icw']):.4f}      | {np.mean(res['opt']):.4f}            | {np.mean(res['shr']):.4f}")


if __name__ == "__main__":
    run([0.03, 0.02], -0.3, "A: momentum + value, both real")
    run([0.03, 0.02, 0.0], -0.1, "B: add a third signal with no real IC")
    run([0.03, 0.01], 0.6, "C: two correlated signals, one weak")
