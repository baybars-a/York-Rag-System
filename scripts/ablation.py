#!/usr/bin/env python3
"""
Retrieval ablation benchmark.

Runs every query through the pipeline ONCE and derives four configurations
from the pipeline's own intermediate outputs — so the comparison is exactly
apples-to-apples (same candidate pool, same query):

    1. bm25_only    — lexical retrieval (bm25s inverted index)
    2. vector_only  — dense retrieval (all-MiniLM-L6-v2 + Chroma)
    3. hybrid_rrf   — BM25 + Vector fused with Reciprocal Rank Fusion
    4. full_rerank  — hybrid_rrf re-ordered by the cross-encoder

Reports Recall@k, MRR@k, nDCG@k averaged over the in-scope eval questions, each
with a bootstrap 95% CI, plus a gate-based refusal check over in-scope vs
out-of-scope questions with Wilson intervals.

Usage:
    python -m scripts.build_eval_set --n 50          # once, to create labels
    python -m scripts.ablation                       # run the benchmark
    python -m scripts.ablation --eval data/eval/qa_eval.json --ks 1 3 5 10
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from dotenv import load_dotenv

from src.config.settings import settings
from src.evaluation.retrieval_metrics import aggregate, hit_rate_at_k
from src.evaluation.stats_utils import bootstrap_ci, wilson_ci
from src.llm.generator import gate_decision
from src.utils.logger import get_logger

load_dotenv()

logger = get_logger("ablation")

MODES = ["bm25_only", "vector_only", "hybrid_rrf", "full_rerank"]


def _ids(results) -> list[str]:
    """Ordered chunk_ids from a list of ScoredChunk."""
    return [c.chunk_id or f"_{i}" for i, c in enumerate(results)]


def run(eval_path: str, ks: list[int], out_dir: str) -> None:
    with open(eval_path, encoding="utf-8") as f:
        eval_set = json.load(f)

    in_scope = [e for e in eval_set if e.get("in_scope", True)]
    out_scope = [e for e in eval_set if not e.get("in_scope", True)]
    logger.info(
        f"Loaded {len(in_scope)} in-scope + {len(out_scope)} out-of-scope questions"
    )

    # Import here so --help works without the heavy model load.
    from src.retrieval.pipeline import RetrievalPipeline

    pipeline = RetrievalPipeline()
    if not pipeline.bm25_index.is_ready or pipeline.vector_store.get_collection_count() == 0:
        logger.error("Index empty — run `python -m scripts.ingest` before benchmarking.")
        sys.exit(1)

    max_k = max(ks)
    deep_k = max(settings.top_k_retrieve, max_k * 4)

    # Per-mode accumulators of ranked id-lists, aligned with relevant sets.
    ranked_by_mode: dict[str, list[list[str]]] = {m: [] for m in MODES}
    relevant_sets: list[set] = []
    gate_records = []  # (in_scope, gate_open)

    all_q = in_scope + out_scope
    for i, item in enumerate(all_q, 1):
        q = item["question"]
        res = pipeline.retrieve(
            q,
            use_rewriting=False,
            top_k_retrieve=deep_k,
            top_k_rerank=max(max_k, settings.top_k_rerank),
        )
        mode_results = {
            "bm25_only": res["bm25_results"],
            "vector_only": res["vector_results"],
            "hybrid_rrf": res["fused_results"],
            "full_rerank": res["final_chunks"],
        }

        # Refusal gate: would the generator answer? Uses the same score-type-aware
        # gate the production path uses, so the benchmark can't drift from it.
        refused, _ = gate_decision(res["final_chunks"])
        gate_records.append((item.get("in_scope", True), not refused))

        if item.get("in_scope", True):
            relevant_sets.append(set(item["relevant_chunk_ids"]))
            for m in MODES:
                ranked_by_mode[m].append(_ids(mode_results[m]))

        if i % 10 == 0:
            logger.info(f"  {i}/{len(all_q)} queries processed")

    # ── Aggregate ranking metrics per mode ───────────────────────────────
    report = {m: aggregate(ranked_by_mode[m], relevant_sets, ks) for m in MODES}

    # Per-query hit-rate values so the headline metric can carry an interval.
    hit_ci: dict[str, dict[str, list[float]]] = {}
    for m in MODES:
        hit_ci[m] = {}
        for k in ks:
            per_query = [
                hit_rate_at_k(ranked, rel, k)
                for ranked, rel in zip(ranked_by_mode[m], relevant_sets, strict=True)
            ]
            lo, hi = bootstrap_ci(per_query)
            hit_ci[m][f"hit_rate@{k}"] = [round(lo, 4), round(hi, 4)]

    # ── Refusal accuracy ─────────────────────────────────────────────────
    tp = sum(1 for ins, g in gate_records if ins and g)          # in-scope answered
    fn = sum(1 for ins, g in gate_records if ins and not g)      # in-scope refused (bad)
    tn = sum(1 for ins, g in gate_records if not ins and not g)  # oos refused (good)
    fp = sum(1 for ins, g in gate_records if not ins and g)      # oos answered (bad)
    in_lo, in_hi = wilson_ci(tp, tp + fn)
    oos_lo, oos_hi = wilson_ci(tn, tn + fp)
    refusal = {
        "in_scope_answer_rate": tp / (tp + fn) if (tp + fn) else None,
        "in_scope_n": tp + fn,
        "in_scope_ci": [round(in_lo, 4), round(in_hi, 4)],
        "out_of_scope_refusal_rate": tn / (tn + fp) if (tn + fp) else None,
        "out_of_scope_n": tn + fp,
        "out_of_scope_ci": [round(oos_lo, 4), round(oos_hi, 4)],
        "threshold": settings.confidence_threshold,
        "counts": {"tp": tp, "fn": fn, "tn": tn, "fp": fp},
    }

    os.makedirs(out_dir, exist_ok=True)
    json_path = os.path.join(out_dir, "ablation_results.json")
    md_path = os.path.join(out_dir, "ablation_report.md")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(
            {"ranking": report, "hit_ci": hit_ci, "refusal": refusal, "ks": ks},
            f,
            indent=2,
        )

    _write_markdown(
        md_path, report, hit_ci, refusal, ks, len(relevant_sets),
        handwritten="handwritten" in eval_path,
    )
    logger.info(f"Wrote {json_path} and {md_path}")
    print("\n" + open(md_path, encoding="utf-8").read())


def _write_markdown(path, report, hit_ci, refusal, ks, n_queries, handwritten=True) -> None:
    lines = [
        "# Retrieval Ablation Benchmark",
        "",
        f"Known-item retrieval over **{n_queries} in-scope questions**. "
        "Higher is better throughout.",
        "",
        "**Hit-rate@k is the headline metric**: did a chunk from the correct "
        "source document surface in the top-k? Recall@k is reported alongside it "
        "but is *structurally capped* under document-level labels — a document "
        "owns many chunks, so recall@5 cannot exceed 5/|relevant| however good "
        "the retriever is. Do not compare recall@k across runs with different "
        "chunk sizes; compare hit-rate@k.",
        "",
        f"All rates carry their sample size. With n={n_queries} the intervals are "
        "wide — differences smaller than the interval width are not conclusive.",
        "",
    ]
    for k in ks:
        lines.append(f"## Cutoff k = {k}")
        lines.append("")
        lines.append("| Mode | Hit-rate@k | 95% CI | Recall@k (capped) | MRR@k | nDCG@k |")
        lines.append("|------|-----------:|:------:|------------------:|------:|-------:|")
        for m in MODES:
            r = report[m]
            lo, hi = hit_ci[m][f"hit_rate@{k}"]
            lines.append(
                f"| `{m}` | {r[f'hit_rate@{k}']:.3f} | [{lo:.3f}, {hi:.3f}] | "
                f"{r[f'recall@{k}']:.3f} | {r[f'mrr@{k}']:.3f} | {r[f'ndcg@{k}']:.3f} |"
            )
        lines.append("")

    # The auto-generated set's caveat does not apply to the hand-written set.
    caveat = (
        "_Caveat: ground truth is document-level — any chunk of an acceptable "
        "source document counts as a hit._"
        if handwritten
        else "_Caveats: single relevant chunk per question; questions are "
        "LLM-generated and thus lexically close to their source, which flatters "
        "BM25._"
    )
    lines += [
        "## Refusal gate",
        "",
        f"Threshold = cross-encoder relevance ≥ **{refusal['threshold']}**.",
        "",
        "| Metric | Value | n | 95% CI |",
        "|--------|------:|--:|:------:|",
        f"| In-scope answer rate (want high) | {_pct(refusal['in_scope_answer_rate'])} | "
        f"{refusal['in_scope_n']} | {_ci(refusal['in_scope_ci'])} |",
        f"| Out-of-scope refusal rate (want high) | {_pct(refusal['out_of_scope_refusal_rate'])} | "
        f"{refusal['out_of_scope_n']} | {_ci(refusal['out_of_scope_ci'])} |",
        "",
        f"Confusion counts: {refusal['counts']}",
        "",
        caveat,
    ]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def _pct(x) -> str:
    return "n/a" if x is None else f"{x:.1%}"


def _ci(bounds) -> str:
    lo, hi = bounds
    return f"[{lo:.0%}, {hi:.0%}]"


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Run the retrieval ablation benchmark")
    p.add_argument("--eval", default="data/eval/qa_eval.json")
    p.add_argument("--ks", type=int, nargs="+", default=[1, 3, 5, 10])
    p.add_argument("--out-dir", default="data/eval")
    args = p.parse_args()
    run(args.eval, args.ks, args.out_dir)
