"""Uncertainty for the evaluation numbers.

The eval set is small (tens of queries). A bare "83% refusal rate" over 6
observations is indistinguishable from 50% or 100%, so every reported rate should
carry its `n` and an interval.
"""
from __future__ import annotations

import numpy as np


def wilson_ci(
    successes: int, n: int, alpha: float = 0.05
) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion.

    Preferred over the normal approximation, which produces nonsense (intervals
    outside [0, 1], or zero width at p=0) exactly in the small-n / extreme-p
    regime this eval set lives in.
    """
    if n <= 0:
        return (0.0, 1.0)
    from scipy.stats import norm

    z = float(norm.ppf(1 - alpha / 2))
    p = successes / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    half = (z / denom) * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2))
    return (float(max(0.0, centre - half)), float(min(1.0, centre + half)))


def bootstrap_ci(
    values: list[float],
    n_boot: int = 2000,
    alpha: float = 0.05,
    seed: int | None = 0,
) -> tuple[float, float]:
    """Percentile bootstrap confidence interval for a mean."""
    arr = np.asarray(values, dtype=float)
    if arr.size == 0:
        return (0.0, 0.0)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, arr.size, size=(n_boot, arr.size))
    boots = arr[idx].mean(axis=1)
    lo = float(np.percentile(boots, 100 * alpha / 2))
    hi = float(np.percentile(boots, 100 * (1 - alpha / 2)))
    return (lo, hi)


def format_rate(successes: int, n: int, alpha: float = 0.05) -> str:
    """`63% (n=30, 95% CI [45%, 78%])` — the only honest way to print a rate here."""
    if n <= 0:
        return "n/a (n=0)"
    lo, hi = wilson_ci(successes, n, alpha)
    pct = int(round(100 * (1 - alpha)))
    return f"{successes / n:.0%} (n={n}, {pct}% CI [{lo:.0%}, {hi:.0%}])"


def format_mean(values: list[float], alpha: float = 0.05) -> str:
    """`0.528 (n=36, 95% CI [0.41, 0.65])`."""
    if not values:
        return "n/a (n=0)"
    lo, hi = bootstrap_ci(values, alpha=alpha)
    pct = int(round(100 * (1 - alpha)))
    mean = sum(values) / len(values)
    return f"{mean:.3f} (n={len(values)}, {pct}% CI [{lo:.3f}, {hi:.3f}])"
