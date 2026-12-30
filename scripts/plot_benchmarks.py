#!/usr/bin/env python3
"""
Render benchmark charts (PNG) from the eval result JSONs for the README.

Reproducible: reads runs/v2/*.json (produced by calibrate_gate.py,
latency_benchmark.py, error_analysis.py) and writes docs/img/*.png. No numbers
are hard-coded — regenerate after re-running the benchmarks.

Palette: Okabe-Ito (colorblind-safe by construction). Light surface, dark ink,
recessive grid, direct value labels, colour used only to mark best/worst.

Usage:
    python -m scripts.plot_benchmarks
"""

import json
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

EVAL = "runs/v2"
OUT = "runs/v2/charts"

# Okabe-Ito — CVD-safe
BLUE = "#0072B2"
GREEN = "#009E73"
ORANGE = "#E69F00"
VERMILLION = "#D55E00"
GRAY = "#999999"
INK = "#222222"
GRID = "#DDDDDD"


def _load(name: str) -> dict:
    path = os.path.join(EVAL, name)
    if not os.path.exists(path):
        print(f"  (skip) missing {path}")
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _style(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(GRID)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=INK, labelsize=9)
    ax.set_axisbelow(True)


def plot_gate(cal: dict) -> None:
    g = cal.get("gate", {})
    base = g.get("baseline_ce_fixed_0.3", {})
    best = g.get("fitted_ce_top1", {})
    if not base or not best:
        return
    degenerate = bool(best.get("degenerate"))
    groups = [
        "Positive gate openings\n(higher = better)",
        "Negative gate closures\n(higher = better)",
    ]
    base_vals = [base["in_scope_answer_rate"] * 100, base["out_of_scope_refusal_rate"] * 100]
    fit_vals = [best["in_scope_answer_rate"] * 100, best["out_of_scope_refusal_rate"] * 100]

    fig, ax = plt.subplots(figsize=(7, 3.8), dpi=150)
    x = range(len(groups))
    w = 0.36
    fit_label = "fitted τ, degenerate" if degenerate else "fitted τ (grouped CV)"
    b1 = ax.bar([i - w / 2 for i in x], base_vals, w, label="fixed 0.3 (shipped)", color=GRAY)
    b2 = ax.bar(
        [i + w / 2 for i in x],
        fit_vals,
        w,
        label=fit_label,
        color=VERMILLION if degenerate else BLUE,
    )
    for bars in (b1, b2):
        for r in bars:
            ax.text(
                r.get_x() + r.get_width() / 2,
                r.get_height() + 1.5,
                f"{r.get_height():.0f}%",
                ha="center",
                va="bottom",
                fontsize=9,
                color=INK,
                fontweight="bold",
            )
    ax.set_xticks(list(x))
    ax.set_xticklabels(groups)
    ax.set_ylim(0, 112)
    ax.set_ylabel("rate (%)", color=INK, fontsize=9)
    n_in = g.get("n_in_scope", "?")
    n_oos = g.get("n_out_of_scope", "?")
    title = "Gate decisions at fixed and fitted thresholds"
    ax.set_title(f"{title}\n(n={n_in} in-scope, {n_oos} out-of-scope)", fontsize=11, color=INK)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.legend(frameon=False, fontsize=9, loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=2)
    _style(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "gate_calibration.png"), bbox_inches="tight")
    plt.close(fig)
    print("  wrote gate_calibration.png")


def plot_retrieval_modes(abl: dict, k: int = 5) -> None:
    """Hit-rate@k per retrieval mode, with bootstrap intervals.

    Reads the ablation (not the calibration) run because that is where the
    per-mode intervals live, and plots hit-rate rather than recall — recall is
    capped by the document-level label style and is not comparable across chunk
    sizes. Error bars are the point: at this n they overlap.
    """
    ranking = abl.get("ranking", {})
    hit_ci = abl.get("hit_ci", {})
    modes = [
        ("BM25 only", "bm25_only", GRAY),
        ("Vector only", "vector_only", BLUE),
        ("Hybrid RRF", "hybrid_rrf", GREEN),
        ("Hybrid + rerank\n(shipped)", "full_rerank", ORANGE),
    ]
    modes = [m for m in modes if m[1] in ranking and f"hit_rate@{k}" in ranking[m[1]]]
    if not modes:
        return

    labels = [m[0] for m in modes]
    vals = [ranking[m[1]][f"hit_rate@{k}"] for m in modes]
    colors = [m[2] for m in modes]
    cis = [hit_ci.get(m[1], {}).get(f"hit_rate@{k}") for m in modes]
    lo = [v - (c[0] if c else v) for v, c in zip(vals, cis, strict=True)]
    hi = [(c[1] if c else v) - v for v, c in zip(vals, cis, strict=True)]

    fig, ax = plt.subplots(figsize=(7, 3.6), dpi=150)
    bars = ax.barh(
        labels,
        vals,
        color=colors,
        height=0.6,
        xerr=[lo, hi],
        error_kw={"ecolor": INK, "elinewidth": 1, "capsize": 4},
    )
    for r, h in zip(bars, hi, strict=True):
        ax.text(
            r.get_width() + h + 0.02,
            r.get_y() + r.get_height() / 2,
            f"{r.get_width():.0%}",
            va="center",
            fontsize=10,
            color=INK,
            fontweight="bold",
        )
    ax.set_xlim(0, min(1.0, max(vals) + max(hi)) * 1.25)
    ax.invert_yaxis()
    n = ranking[modes[0][1]].get("n_queries", "?")
    ax.set_xlabel(f"Hit-rate@{k} (higher = better) — bars show 95% CI", color=INK, fontsize=9)
    ax.set_title(
        f"Document hits by retrieval mode (n={n})",
        fontsize=11,
        color=INK,
    )
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    _style(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "retrieval_modes.png"), bbox_inches="tight")
    plt.close(fig)
    print("  wrote retrieval_modes.png")


def plot_latency(lat: dict) -> None:
    order = [
        ("bm25", "BM25 lexical"),
        ("vector", "Vector (embed+ANN)"),
        ("rrf_fusion", "RRF fusion"),
        ("cross_encoder", "Cross-encoder rerank"),
    ]
    order = [(k, n) for k, n in order if k in lat]
    if not order:
        return
    names = [n for _, n in order]
    vals = [lat[k]["avg_ms"] for k, _ in order]
    colors = [VERMILLION if k == "cross_encoder" else BLUE for k, _ in order]

    fig, ax = plt.subplots(figsize=(7, 3.2), dpi=150)
    bars = ax.barh(names, vals, color=colors, height=0.6)
    ax.set_xscale("log")
    for r in bars:
        ax.text(
            r.get_width() * 1.12,
            r.get_y() + r.get_height() / 2,
            f"{r.get_width():.1f} ms",
            va="center",
            fontsize=10,
            color=INK,
            fontweight="bold",
        )
    ax.set_xlim(right=max(vals) * 3)
    ax.invert_yaxis()
    ax.set_xlabel("avg latency per query, ms — log scale", color=INK, fontsize=9)
    total = lat.get("retrieval_total", {}).get("avg_ms")
    ce = lat.get("cross_encoder", {}).get("avg_ms")
    share = f" ({ce / total:.0%} of retrieval)" if total and ce else ""
    ax.set_title(f"Stage time and cross-encoder share{share}", fontsize=11, color=INK)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    _style(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "latency_stages.png"), bbox_inches="tight")
    plt.close(fig)
    print("  wrote latency_stages.png")


def plot_failure_modes(err: dict) -> None:
    b = err.get("in_scope_buckets", {})
    n = err.get("n_in_scope", 0)
    if not b or not n:
        return
    rows = [
        ("Document hit and gate open", b.get("success", 0), GREEN),
        ("Document hit and gate closed", b.get("false_refusal", 0), VERMILLION),
        ("Outside both", b.get("pool_miss", 0), ORANGE),
        ("Reranker demotion", b.get("rerank_demotion", 0), ORANGE),
        ("Retrieval miss", b.get("retrieval_miss", 0), GRAY),
    ]
    labels = [r[0] for r in rows]
    pct = [r[1] / n * 100 for r in rows]
    colors = [r[2] for r in rows]

    fig, ax = plt.subplots(figsize=(7, 3.0), dpi=150)
    bars = ax.barh(labels, pct, color=colors, height=0.62)
    for r, cnt in zip(bars, [x[1] for x in rows], strict=True):
        ax.text(
            r.get_width() + 1,
            r.get_y() + r.get_height() / 2,
            f"{r.get_width():.0f}%  ({cnt})",
            va="center",
            fontsize=9.5,
            color=INK,
        )
    ax.set_xlim(0, max(pct) * 1.25)
    ax.invert_yaxis()
    ax.set_xlabel("% of in-scope questions", color=INK, fontsize=9)
    ax.set_title(
        f"Where in-scope questions end up (n={n}, k={err['k']}, gate={err['threshold']})",
        fontsize=11,
        color=INK,
    )
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    _style(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "failure_modes.png"), bbox_inches="tight")
    plt.close(fig)
    print("  wrote failure_modes.png")


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    cal = _load("calibration_results.json")
    abl = _load("ablation_results.json")
    lat = _load("latency_results.json")
    err = _load("error_analysis.json")
    if cal:
        plot_gate(cal)
    if abl:
        plot_retrieval_modes(abl, k=5)
    if lat:
        plot_latency(lat)
    if err:
        plot_failure_modes(err)
    print(f"Charts written to {OUT}/")


if __name__ == "__main__":
    sys.exit(main())
