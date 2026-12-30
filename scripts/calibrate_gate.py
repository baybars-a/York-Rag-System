#!/usr/bin/env python3
"""
Fit the refusal gate threshold and evaluate adaptive reranking.

Two experiments, both cross-validated so every reported number is on held-out
data (no fit-and-report-on-the-same-set leakage):

  Experiment A — Gate threshold selection.
    Baseline: answer iff cross-encoder top-1 >= 0.3 (production default).
    Compare against thresholds/rules chosen on training folds and scored on the
    held-out fold, for several signals:
      * ce_top1   (refitted threshold, same signal as baseline)
      * vec_top1  (paraphrase-robust vector similarity)
      * OR-rule   (answer if ce_top1 >= t_ce OR vec_top1 >= t_vec)
    Metric: positive openings (want high), negative closures rate (want
    high), balanced accuracy, Youden's J.

    NOTE ON TERMINOLOGY: this fits a decision *threshold*, it does not calibrate
    probabilities. Calibration would mean Platt scaling or isotonic regression
    against held-out labels, validated with a reliability diagram and ECE/Brier
    scores. The report says "fitted threshold" throughout for that reason.

  Experiment B — Adaptive reranking.
    Compare Recall@k / hit-rate@k for:
      * rrf_only     (skip the cross-encoder)
      * full_rerank  (always cross-encoder — the current pipeline)
      * adaptive     (trust cross-encoder order only when its top score clears a
                      CV-selected trust threshold; else keep RRF order)
    Also reports how often the cross-encoder could be skipped entirely on strong
    retriever agreement (a latency win).

The pipeline is run once and cached to runs/v2/calibration_cache.json, so
re-runs (and threshold experimentation) are instant.

Usage:
    python -m scripts.build_handwritten_eval
    python -m scripts.calibrate_gate --k 5 --folds 6
    python -m scripts.calibrate_gate --refresh          # ignore the cache
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from statistics import mean

from dotenv import load_dotenv

from src.config.settings import settings
from src.evaluation.retrieval_metrics import recall_at_k
from src.evaluation.stats_utils import bootstrap_ci, wilson_ci
from src.retrieval import confidence as conf
from src.utils.logger import get_logger

load_dotenv()

logger = get_logger("calibrate_gate")

CACHE_PATH = "runs/v2/calibration_cache.json"

# A fitted threshold at or below this is indistinguishable from "always answer",
# i.e. the signal carries no usable separation.
DEGENERATE_TAU = 0.01


def _ids(results) -> list[str]:
    return [c.chunk_id or f"_{i}" for i, c in enumerate(results)]


def build_cache(eval_path: str, k: int, key: str, cache_path: str) -> list[dict]:
    """Run the pipeline once per query; record signals, orders, labels, latency."""
    from src.evaluation.identity import checked_rows

    eval_set = checked_rows(eval_path)

    from src.retrieval.pipeline import RetrievalPipeline

    pipeline = RetrievalPipeline(pinned=eval_set[0]["snapshot"])
    if not pipeline.bm25_index.is_ready or pipeline.vector_store.get_collection_count() == 0:
        logger.error("Index empty — run `python -m scripts.ingest` first.")
        sys.exit(1)

    deep_k = max(settings.top_k_retrieve, k * 4)
    rows: list[dict] = []
    for i, item in enumerate(eval_set, 1):
        t0 = time.perf_counter()
        res = pipeline.retrieve(
            item["question"],
            use_rewriting=False,
            top_k_retrieve=deep_k,
            top_k_rerank=max(k, settings.top_k_rerank),
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        sig = conf.extract_signals(res)
        rows.append(
            {
                "id": item.get("id", ""),
                "family": item["family"],
                "provenance": item["provenance"],
                "in_scope": bool(item.get("in_scope", True)),
                "relevant": list(item.get("relevant_chunk_ids", [])),
                "signals": sig,
                "fused_ids": _ids(res["fused_results"]),
                "reranked_ids": _ids(res["final_chunks"]),
                "retrieve_ms": round(elapsed_ms, 1),
            }
        )
        if i % 10 == 0:
            logger.info(f"  cached {i}/{len(eval_set)} queries")

    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump({"k": k, "key": key, "rows": rows}, f, indent=2)
    logger.info(f"Cached {len(rows)} queries -> {cache_path}")
    return rows


def load_or_build(
    eval_path: str, k: int, refresh: bool, n_folds: int = 6, cache_path: str | None = None
) -> list[dict]:
    cache_path = cache_path or CACHE_PATH
    from src.evaluation.identity import checked_rows, fingerprint, grouped_folds

    data = checked_rows(eval_path)
    key = fingerprint(data, k, grouped_folds(data, n_folds))
    if not refresh and os.path.exists(cache_path):
        with open(cache_path, encoding="utf-8") as f:
            cached = json.load(f)
        if cached.get("key") == key and cached.get("k") == k:
            logger.info(f"Loaded {len(cached['rows'])} queries from cache")
            return cached["rows"]
        logger.info("Cache identity mismatch — rebuilding")
    return build_cache(eval_path, k, key, cache_path)


# ── Experiment A: gate threshold selection (cross-validated) ─────────────────
def cv_gate(rows: list[dict], folds: list[list[int]]) -> dict[str, dict]:
    labels_all = [r["in_scope"] for r in rows]
    ce_all = [r["signals"]["ce_top1"] for r in rows]
    vec_all = [r["signals"]["vec_top1"] for r in rows]

    def held_out(kind: str) -> dict:
        tprs, tnrs, bals, js, params = [], [], [], [], []
        for test in folds:
            train = [i for i in range(len(rows)) if i not in set(test)]
            tr_lab = [labels_all[i] for i in train]
            te_lab = [labels_all[i] for i in test]
            if kind == "or":
                m = conf.calibrate_or_gate(
                    [ce_all[i] for i in train], [vec_all[i] for i in train], tr_lab
                )
                te = conf.evaluate_or_gate(
                    [ce_all[i] for i in test],
                    [vec_all[i] for i in test],
                    te_lab,
                    m.t_ce,
                    m.t_vec,
                )
                params.append((round(m.t_ce, 3), round(m.t_vec, 3)))
            else:
                src = ce_all if kind == "ce_top1" else vec_all
                m = conf.calibrate_threshold([src[i] for i in train], tr_lab)
                te = conf.evaluate_gate([src[i] for i in test], te_lab, m.threshold)
                params.append(round(m.threshold, 3))
            tprs.append(te.in_scope_answer_rate)
            tnrs.append(te.out_of_scope_refusal_rate)
            bals.append(te.balanced_accuracy)
            js.append(te.youden_j)
        return {
            "in_scope_answer_rate": mean(tprs),
            "out_of_scope_refusal_rate": mean(tnrs),
            "balanced_accuracy": mean(bals),
            "youden_j": mean(js),
            "fold_params": params,
            "degenerate": _is_degenerate(params),
        }

    # Baseline: fixed production threshold, evaluated directly (no fitting).
    base = conf.evaluate_gate(ce_all, labels_all, settings.confidence_threshold)
    n_in = sum(labels_all)
    n_oos = len(labels_all) - n_in
    return {
        "n_in_scope": n_in,
        "n_out_of_scope": n_oos,
        "baseline_ce_fixed_0.3": {
            "in_scope_answer_rate": base.in_scope_answer_rate,
            "out_of_scope_refusal_rate": base.out_of_scope_refusal_rate,
            "balanced_accuracy": base.balanced_accuracy,
            "youden_j": base.youden_j,
            "in_scope_ci": list(wilson_ci(round(base.in_scope_answer_rate * n_in), n_in)),
            "out_of_scope_ci": list(
                wilson_ci(round(base.out_of_scope_refusal_rate * n_oos), n_oos)
            ),
        },
        "fitted_ce_top1": held_out("ce_top1"),
        "fitted_vec_top1": held_out("vec_top1"),
        "fitted_or_rule": held_out("or"),
    }


def _is_degenerate(params: list) -> bool:
    """True when every fold picked a threshold that answers everything."""
    flat: list[float] = []
    for p in params:
        flat.extend(p if isinstance(p, tuple) else [p])
    return bool(flat) and all(t <= DEGENERATE_TAU for t in flat)


# ── Experiment B: adaptive reranking (cross-validated trust threshold) ────────
def _hit(ids: list[str], relevant: set, k: int) -> float:
    return 1.0 if any(cid in relevant for cid in ids[:k]) else 0.0


def cv_adaptive(rows: list[dict], folds: list[list[int]], k: int) -> dict[str, dict]:
    in_rows = [r for r in rows if r["in_scope"]]  # recall only meaningful in-scope
    idx = list(range(len(in_rows)))
    indices = {r["id"]: i for i, r in enumerate(in_rows)}
    in_folds = [[indices[rows[i]["id"]] for i in fold if rows[i]["in_scope"]] for fold in folds]

    def per_query(mode: str, indices: list[int], trust: float) -> tuple[list, list]:
        rec, hit = [], []
        for i in indices:
            r = in_rows[i]
            rel = set(r["relevant"])
            if mode == "rrf_only":
                order = r["fused_ids"]
            elif mode == "full_rerank":
                order = r["reranked_ids"]
            else:  # adaptive
                order = conf.adaptive_order(
                    r["fused_ids"], r["reranked_ids"], r["signals"]["ce_top1"], trust
                )
            rec.append(recall_at_k(order, rel, k))
            hit.append(_hit(order, rel, k))
        return rec, hit

    def recall(mode: str, indices: list[int], trust: float) -> tuple[float, float]:
        rec, hit = per_query(mode, indices, trust)
        return (mean(rec) if rec else 0.0, mean(hit) if hit else 0.0)

    # Static modes: no threshold to fit → score on all in-scope rows.
    out: dict[str, dict] = {"n_in_scope": len(in_rows)}
    for mode in ("rrf_only", "full_rerank"):
        rec, hit = per_query(mode, idx, 0.0)
        lo, hi = bootstrap_ci(rec)
        out[mode] = {
            "recall@k": mean(rec) if rec else 0.0,
            "recall_ci": [round(lo, 4), round(hi, 4)],
            "hit_rate@k": mean(hit) if hit else 0.0,
        }

    # Adaptive: CV the trust threshold to maximise hit-rate on train folds.
    recs, hits, chosen = [], [], []
    for test in in_folds:
        train = [i for i in idx if i not in set(test)]
        ce_vals = sorted({in_rows[i]["signals"]["ce_top1"] for i in train})
        cand = [0.0, *[(a + b) / 2 for a, b in zip(ce_vals, ce_vals[1:], strict=False)], 1.01]
        best_t, best_h = 0.0, -1.0
        for t in cand:
            _, h = recall("adaptive", train, t)
            if h > best_h:
                best_h, best_t = h, t
        rc, ht = recall("adaptive", test, best_t)
        recs.append(rc)
        hits.append(ht)
        chosen.append(round(best_t, 3))
    lo, hi = bootstrap_ci(recs)
    out["adaptive"] = {
        "recall@k": mean(recs),
        "recall_ci": [round(lo, 4), round(hi, 4)],
        "hit_rate@k": mean(hits),
        "fold_trust_thresholds": chosen,
    }

    # Latency win: how often could the cross-encoder be skipped on agreement alone?
    skip_rrf_t = settings.skip_rrf_threshold
    skippable = sum(
        conf.should_skip_reranker(r["signals"]["agreement"], r["signals"]["rrf_top1"], skip_rrf_t)
        for r in rows
    )
    out["_reranker_skippable_on_agreement"] = {
        "count": skippable,
        "of_total": len(rows),
        "pct": round(skippable / len(rows), 3) if rows else 0.0,
        "rrf_skip_threshold": round(skip_rrf_t, 4),
    }
    return out


def _fmt_pct(x) -> str:
    return f"{x:.0%}" if isinstance(x, int | float) else str(x)


def _ci(bounds) -> str:
    lo, hi = bounds
    return f"[{lo:.0%}, {hi:.0%}]"


def _mode_row(name: str, m: dict) -> str:
    return f"| {name} | {m['recall@k']:.3f} | {_ci(m['recall_ci'])} | {_fmt_pct(m['hit_rate@k'])} |"


LABEL = {
    "baseline_ce_fixed_0.3": f"cross-encoder @ {settings.confidence_threshold} (baseline)",
    "fitted_ce_top1": "cross-encoder, fitted τ",
    "fitted_vec_top1": "vector similarity, fitted τ",
    "fitted_or_rule": "CE OR vector (fitted τ)",
}
FITTED_KEYS = ["fitted_ce_top1", "fitted_vec_top1", "fitted_or_rule"]


def write_report(
    gate: dict,
    adapt: dict,
    k: int,
    n: int,
    n_folds: int,
    out_dir: str,
    kinds: list[str],
    eval_path: str,
) -> None:
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "calibration_results.json"), "w", encoding="utf-8") as f:
        json.dump(
            {
                "k": k,
                "gate": gate,
                "adaptive": adapt,
                "provenance": kinds,
                "folds": n_folds,
                "threshold": settings.confidence_threshold,
            },
            f,
            indent=2,
        )

    base = gate["baseline_ce_fixed_0.3"]
    n_in, n_oos = gate["n_in_scope"], gate["n_out_of_scope"]
    lines = [
        "# Gate Threshold Fitting & Adaptive Reranking",
        "",
        f"Sources by row metadata — {', '.join(kinds)}. {n} development questions "
        f"({n_in} positive, {n_oos} negative).",
        f"Fitted rules use {n_folds} grouped folds. The grid is derived on training data "
        "and evaluated on the remaining fold. Fitted gate rates average folds. "
        "The fixed gate uses all rows directly.",
        "This measures ranking and gate decisions only. No generation, probability "
        "calibration or independent holdout is measured.",
        "",
        "## Experiment A — Refusal gate",
        "",
        "| Gate | Positive gate openings | Negative gate closures | Balanced acc. | Youden J |",
        "|------|---------------------:|---------------------:|--------------:|---------:|",
    ]
    for key in ["baseline_ce_fixed_0.3", *FITTED_KEYS]:
        m = gate[key]
        lines.append(
            f"| {LABEL[key]} | {_fmt_pct(m['in_scope_answer_rate'])} | "
            f"{_fmt_pct(m['out_of_scope_refusal_rate'])} | "
            f"{_fmt_pct(m['balanced_accuracy'])} | {m['youden_j']:.3f} |"
        )

    lines += [
        "",
        f"Baseline 95% CIs — positive openings {_ci(base['in_scope_ci'])} "
        f"(n={n_in}); negative closures {_ci(base['out_of_scope_ci'])} "
        f"(n={n_oos}).",
        "",
    ]

    lines += [
        "Compare both error directions. Grouping and label review are preliminary.",
        "",
        "## Experiment B — Adaptive reranking",
        "",
        f"Recall / hit-rate at k={k} over {adapt['n_in_scope']} in-scope questions. "
        "CIs are percentile bootstrap over queries.",
        "",
        "| Rerank policy | Recall@k | 95% CI | Hit-rate@k |",
        "|---------------|---------:|:------:|-----------:|",
        _mode_row("RRF only (skip cross-encoder)", adapt["rrf_only"]),
        _mode_row("Full rerank (current pipeline)", adapt["full_rerank"]),
        _mode_row("Adaptive (trust CE only when confident)", adapt["adaptive"]),
        "",
    ]
    skip = adapt["_reranker_skippable_on_agreement"]
    lines += [
        f"Agreement would allow skipping reranking on {skip['count']}/{skip['of_total']} "
        "queries. The effect on final quality and latency requires a separate measurement.",
        "",
        f"Run `python -m scripts.calibrate_gate --eval {eval_path} --k {k} "
        f"--folds {n_folds} --out-dir {out_dir}`.",
    ]
    md = "\n".join(lines)
    with open(os.path.join(out_dir, "calibration_report.md"), "w", encoding="utf-8") as f:
        f.write(md)
    print("\n" + md)
    logger.info(f"Wrote {out_dir}/calibration_report.md and calibration_results.json")


def main(eval_path: str, k: int, n_folds: int, refresh: bool, out_dir: str) -> None:
    from src.evaluation.identity import grouped_folds

    rows = load_or_build(
        eval_path, k, refresh, n_folds, os.path.join(out_dir, "calibration_cache.json")
    )
    folds = grouped_folds(rows, n_folds)
    gate = cv_gate(rows, folds)
    adapt = cv_adaptive(rows, folds, k)
    kinds = sorted({r["provenance"] for r in rows})
    write_report(gate, adapt, k, len(rows), n_folds, out_dir, kinds, eval_path)


if __name__ == "__main__":
    p = argparse.ArgumentParser(
        description="Fit the refusal gate threshold + evaluate adaptive reranking"
    )
    p.add_argument("--eval", default="runs/v2/manual.json")
    p.add_argument("--k", type=int, default=5)
    p.add_argument("--folds", type=int, default=6)
    p.add_argument("--refresh", action="store_true", help="Ignore the cached signals")
    p.add_argument("--out-dir", default="runs/v2")
    args = p.parse_args()
    main(args.eval, args.k, args.folds, args.refresh, args.out_dir)
